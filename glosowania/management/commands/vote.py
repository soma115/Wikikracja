import logging
import random
import re
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from chat.models import Room
from core.signals import vote_started, vote_state_changed
from core.utils import build_site_url
from glosowania.models import Decyzja, KtoJuzGlosowal, ReferendumEffect, VoteCode
from glosowania.vote_buffer import acknowledge_claimed_votes, claim_pending_votes, clear_pending_votes
from site_settings.models import SiteParameters
from site_settings.params import apply_brand_mark, apply_parameters
from zzz.management.base_command import TranslatedCommand

log = logging.getLogger(__name__)


def apply_pending_referendum_effects():
    effect_ids = list(ReferendumEffect.objects.filter(applied_at__isnull=True).values_list('id', flat=True))
    for effect_id in effect_ids:
        effect = ReferendumEffect.objects.select_related('decision').get(pk=effect_id)
        try:
            if effect.kind == ReferendumEffect.Kind.PARAMETERS:
                apply_parameters(effect.decision.proposed_parameters)
            elif effect.kind == ReferendumEffect.Kind.BRAND_MARK:
                apply_brand_mark(effect.decision)
            elif effect.kind == ReferendumEffect.Kind.BUFFER_ACK:
                acknowledge_claimed_votes(effect.decision_id)
            else:
                raise ValueError(f'Unknown referendum effect kind: {effect.kind}')
        except Exception as error:
            ReferendumEffect.objects.filter(pk=effect_id, applied_at__isnull=True).update(attempts=F('attempts') + 1, last_error=str(error)[:2000])
            log.error('Failed referendum effect %s for decyzja %s; it will be retried.', effect.kind, effect.decision_id, exc_info=True)
        else:
            ReferendumEffect.objects.filter(pk=effect_id, applied_at__isnull=True).update(attempts=F('attempts') + 1, last_error='', applied_at=timezone.now())
            log.info('Applied referendum effect %s for decyzja %s.', effect.kind, effect.decision_id)


class Command(TranslatedCommand):
    help = 'Send chat messages through email'

    def run(self, *args, **options):
        pending_signals = []

        def _queue_vote_signal(signal, decyzja, transition, title, body, email_subject, email_body, details_url):
            """Queue a domain signal to be emitted after all database commits."""
            pending_signals.append(
                (
                    signal,
                    {
                        'sender': 'glosowania.management.commands.vote',
                        'decyzja': decyzja,
                        'transition': transition,
                        'title': title,
                        'body': body,
                        'click_action': details_url,
                        'tag': f'vote-{decyzja.id}',
                        'email_subject': email_subject,
                        'email_body': email_body,
                        'notification_type': 'glosowania',
                        'ws_type': 'vote.notification',
                        'send_push': True,
                        'send_websocket': True,
                        'log_prefix': 'glosowania: ',
                        'raise_on_error': False,
                        'vote_id': decyzja.id,
                    },
                )
            )

        def zliczaj_wszystko():

            log.info('zliczaj_wszystko() run ok')

            proposition = Decyzja.Status.PROPOSITION
            discussion = Decyzja.Status.DISCUSSION
            referendum = Decyzja.Status.REFERENDUM
            rejected = Decyzja.Status.REJECTED
            approved = Decyzja.Status.APPROVED

            dzisiaj = timezone.localdate()
            sp = SiteParameters.get()

            approved_for = _("is approved for referendum")
            became = _('became abiding law today')
            click = _('Click here to read it')
            ends_at = _('Referendum ends at')
            feel_free = _('Feel free to improve it and send it again')
            gathered = _("gathered required amount of signatures and will be voted from")
            in_effect = _('is in efect from today')
            last_day = _('Last day to vote on proposal no.')
            last_day_reminder = _('This is the last day to vote!')
            not_gathered = _('did not gathered required amount of signatures')
            prop_number = _('Proposal no.')
            ref_num = _('Referendum on proposal no.')
            was_rejected = _('was rejected')
            rejected_in = _('was rejected in referendum.')
            starting_now = _('is starting now')
            time_to_vote = _('It is time to vote on proposal no.')
            to = _('to')
            _was = _('was approved')
            was_removed = _('and was removed from queue')
            buffer_lost_subject = _('technical failure - restarting')
            buffer_lost_reason = _('votes cast so far were lost due to a technical problem with vote storage')
            buffer_lost_no_leak = _('no results were ever shown and no one could see how anyone voted')
            buffer_lost_codes_void = _('all verification codes issued so far are void')
            buffer_lost_restart = _('voting restarts today for a full new period')
            buffer_lost_please_vote = _('please vote again')

            def process(i):
                # FROM PROPOSITION TO DISCUSSION
                if i.status == proposition:
                    if not i.is_author_signed:
                        log.info(f"Proposition {i.id} is still a draft because the author has not signed it yet.")
                    elif i.ile_osob_podpisalo >= sp.wymaganych_podpisow:
                        # Wait for the shared edit-freeze period before discussion.
                        if i.data_ostatniej_modyfikacji:
                            days_since_modification = (dzisiaj - i.data_ostatniej_modyfikacji.date()).days
                            if days_since_modification < Decyzja.DISCUSSION_FREEZE_PERIOD_DAYS:
                                log.info(f"Proposition {i.id} has enough signatures but is still in its {Decyzja.DISCUSSION_FREEZE_PERIOD_DAYS}-day freeze period (modified {days_since_modification} days ago).")
                                return

                        i.status = discussion
                        i.path = str(i.path) + " -> " + _("Signed") + " -> " + _("Discussion")
                        i.data_zebrania_podpisow = dzisiaj
                        i.data_referendum_start = i.data_zebrania_podpisow + timedelta(days=sp.dyskusja)
                        i.data_referendum_stop = i.data_referendum_start + timedelta(days=sp.czas_trwania_referendum)
                        i.save()
                        details_url = build_site_url(f'/glosowania/details/{i.id}')
                        subject = f"{prop_number} {i.id} {approved_for}"
                        body = f"{prop_number} {i.id} '{i.title}' {gathered} {i.data_referendum_start} {to} {i.data_referendum_stop}\n{click}: {details_url}"
                        email_body = _('{title} has entered the discussion stage.\nYou can now add arguments for and against it.\nYou can read it here: {url}').format(title=i.title, url=details_url)
                        _queue_vote_signal(vote_state_changed, i, 'discussion_started', subject, i.title, subject, email_body, details_url)
                        log.info(f"Proposition {i.id} changed status from PROPOSITION to DISCUSSION.")
                        return
                    # FROM PROPOSITION TO REJECTED
                    # NOTE: This block is a sibling of the if/elif above (both nested
                    # inside "if i.status == proposition").
                    # Reached when: (a) author has NOT signed (if not is_author_signed), OR
                    # (b) author signed but not enough signatures gathered (elif was False).
                    # When elif was True and proposal moved to discussion - the return above skips this block.
                    if i.data_powstania + timedelta(days=sp.czas_na_zebranie_podpisow) <= dzisiaj:
                        i.status = rejected
                        i.data_odrzucenia = dzisiaj
                        i.path = str(i.path) + " -> " + _("Not enough signatures")
                        i.save()
                        details_url = build_site_url(f'/glosowania/details/{i.id}')
                        subject = f"{prop_number} {i.id} {not_gathered}"
                        body = f"{prop_number} {i.id} '{i.title}' {not_gathered} {was_removed}. {feel_free}\n{click}: {details_url}"
                        _queue_vote_signal(vote_state_changed, i, 'rejected_no_signatures', subject, i.title, subject, body, details_url)
                        log.info(f"Proposition {i.id} changed status from PROPOSITION to NOT_INTRESTED.")
                    return

                if i.status == discussion and i.data_referendum_start <= dzisiaj:
                    i.status = referendum
                    i.path = i.path + " -> " + _("Referendum")
                    i.save()
                    details_url = build_site_url(f'/glosowania/details/{i.id}')
                    subject = f"{ref_num} {i.id} {starting_now}"
                    body = f"{time_to_vote} {i.id} '{i.title}'\n{ends_at} {i.data_referendum_stop}\n{click}: {details_url}"
                    _queue_vote_signal(vote_started, i, 'started', subject, i.title, subject, body, details_url)
                    log.info(f"Proposition {i.id} changed status from DISCUSSION to REFERENDUM.")
                    return

                # LAST DAY OF REFERENDUM REMINDER
                if i.status == referendum and i.data_referendum_stop == dzisiaj:
                    details_url = build_site_url(f'/glosowania/details/{i.id}')
                    subject = f"{last_day} {i.id}"
                    body = f"{last_day_reminder}\n{ref_num} {i.id} '{i.title}' {ends_at} {i.data_referendum_stop}\n{click}: {details_url}"
                    _queue_vote_signal(vote_state_changed, i, 'last_day', subject, i.title, subject, body, details_url)
                    log.info(f"Last day reminder sent for referendum {i.id}.")
                    return

                # FROM REFERENDUM TO APPROVED OR REJECTED
                if i.status == referendum and i.data_referendum_stop < dzisiaj:
                    # Reveal the votes now: claim everything buffered outside the
                    # database for this referendum, shuffle it so on-disk order
                    # says nothing about voting order, and only now write the
                    # verification codes and tally them. Until this point za/przeciw
                    # stay at 0, i.e. no one (not even someone with DB access) could
                    # see a running tally while the referendum was open.
                    pending_votes = claim_pending_votes(i.id)
                    expected_voters = KtoJuzGlosowal.objects.filter(projekt=i).count()

                    if expected_voters != len(pending_votes):
                        # Votes were lost from the buffer (e.g. the vote storage
                        # service restarted) before the referendum closed. Do NOT
                        # tally a partial/wrong result - wipe the who-voted list
                        # and restart the voting window from scratch instead.
                        log.error(
                            f"Referendum {i.id}: vote buffer had {len(pending_votes)} entries "
                            f"but {expected_voters} users are recorded as having voted. "
                            "Votes were lost (e.g. vote storage restart) - restarting the referendum from scratch."
                        )
                        clear_pending_votes(i.id)
                        KtoJuzGlosowal.objects.filter(projekt=i).delete()
                        i.data_referendum_start = dzisiaj
                        i.data_referendum_stop = dzisiaj + timedelta(days=sp.czas_trwania_referendum)
                        i.referendum_restart_count += 1
                        i.save()
                        details_url = build_site_url(f'/glosowania/details/{i.id}')
                        subject = f"{ref_num} {i.id}: {buffer_lost_subject}"
                        body = (
                            f"{ref_num} {i.id} '{i.title}': {buffer_lost_subject}.\n"
                            f"{buffer_lost_reason}. {buffer_lost_no_leak}. {buffer_lost_codes_void}. "
                            f"{buffer_lost_restart}. {buffer_lost_please_vote}.\n"
                            f"{ends_at} {i.data_referendum_stop}\n{click}: {details_url}"
                        )
                        _queue_vote_signal(vote_state_changed, i, 'buffer_restart', subject, body, subject, body, details_url)
                        return

                    random.SystemRandom().shuffle(pending_votes)
                    VoteCode.objects.bulk_create([VoteCode(project=i, code=v['code'], vote=v['vote']) for v in pending_votes])
                    i.za = sum(1 for v in pending_votes if v['vote'])
                    i.przeciw = sum(1 for v in pending_votes if not v['vote'])

                    if i.za > i.przeciw:
                        i.status = approved
                        i.path = i.path + " -> " + _("Approved")
                        if i.proposed_parameters:
                            ReferendumEffect.objects.get_or_create(decision=i, kind=ReferendumEffect.Kind.PARAMETERS)
                        if i.proposed_brand_mark_light or i.proposed_brand_mark_dark:
                            ReferendumEffect.objects.get_or_create(decision=i, kind=ReferendumEffect.Kind.BRAND_MARK)
                        # Reject bills
                        if i.znosi:
                            separated = re.split(r'\W+', i.znosi)
                            for z in separated:
                                abolish = Decyzja.objects.select_for_update().get(pk=str(z))
                                abolish.status = rejected
                                abolish.data_odrzucenia = dzisiaj
                                abolish.save()
                                log.info(f"Proposition {z} was rejected in {i.id}")
                        i.save()
                        details_url = build_site_url(f'/glosowania/details/{i.id}')
                        subject = f"{prop_number} {i.id} {in_effect}"
                        body = f"{prop_number} {i.id} '{i.title}' {became}\n{click}: {details_url}"
                        _queue_vote_signal(vote_state_changed, i, 'approved', subject, i.title, subject, body, details_url)
                        log.info("Proposition {i.id} changed status from REFERENDUM to VALID.")
                    else:
                        i.status = rejected
                        i.data_odrzucenia = dzisiaj
                        i.path = i.path + " -> " + _("Rejected")
                        i.save()
                        details_url = build_site_url(f'/glosowania/details/{i.id}')
                        subject = f"{prop_number} {i.id} {was_rejected}"
                        body = f"{prop_number} {i.id} '{i.title}' {rejected_in}\n{feel_free}\n{click}: {details_url}"
                        _queue_vote_signal(vote_state_changed, i, 'rejected', subject, i.title, subject, body, details_url)
                        log.info("Proposition {i.id} changed status from REFERENDUM to REJECTED.")

                    ReferendumEffect.objects.get_or_create(decision=i, kind=ReferendumEffect.Kind.BUFFER_ACK)

            # Each decision is processed in its own transaction so that a
            # failure handling one of them (e.g. the vote storage being
            # unreachable) cannot roll back unrelated status changes made to
            # other decisions earlier in the same run.
            decyzja_ids = list(Decyzja.objects.filter(status__in=[proposition, discussion, referendum]).values_list('id', flat=True))

            for decyzja_id in decyzja_ids:
                try:
                    with transaction.atomic():
                        i = Decyzja.objects.select_for_update().get(pk=decyzja_id)
                        process(i)
                except Exception:
                    log.error(f"Failed to process decyzja {decyzja_id} this run; it will be retried next time.", exc_info=True)

        zliczaj_wszystko()
        apply_pending_referendum_effects()

        for signal, kwargs in pending_signals:
            signal.send(**kwargs)
            log.warning(f"subject: {kwargs.get('email_subject')} \n message: {kwargs.get('email_body')}")

        # Create all 1to1 rooms
        Room.create_all_one2one_rooms()

        log.info('vote.py counted all votes')
