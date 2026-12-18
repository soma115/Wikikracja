import time

import redis
from django.conf import settings as s
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import OperationalError, transaction
from django.db.models import F
from django.http import HttpRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from chat.i18n import get_translations as get_chat_translations
from chat.room_repository import ChatRoomRepository
from chat.signals import chat_message_requested
from core.signals import vote_argument_added
from core.utils import build_detail_navigation, build_site_url
from glosowania.forms import ArgumentForm
from glosowania.models import Argument, Decyzja, KtoJuzGlosowal, VoteCode, ZebranePodpisy
from site_settings.models import SiteParameters

from .common import log
from .lists import _status_list_queryset
from .voting import _cast_vote, _get_and_check_decision, _handle_locked_vote, _is_database_locked


@login_required
def details(request: HttpRequest, pk: int):
    # Pokaż szczegóły przepisu

    # Handle POST requests first (sign, withdraw, vote)
    if request.POST.get('sign'):
        with transaction.atomic():
            nowy_projekt, response = _get_and_check_decision(request, pk, Decyzja.Status.PROPOSITION, _('This motion no longer accepts signatures.'))
            if response:
                return response
            osoba_podpisujaca = request.user
            __, created = ZebranePodpisy.objects.get_or_create(projekt=nowy_projekt, podpis_uzytkownika=osoba_podpisujaca)
            if created:
                Decyzja.objects.filter(pk=pk).update(ile_osob_podpisalo=F('ile_osob_podpisalo') + 1)
            nowy_projekt.refresh_from_db(fields=['ile_osob_podpisalo', 'data_zebrania_wymaganej_liczby_podpisow'])
            if nowy_projekt.ile_osob_podpisalo >= SiteParameters.get().wymaganych_podpisow and not nowy_projekt.data_zebrania_wymaganej_liczby_podpisow:
                Decyzja.objects.filter(pk=pk, data_zebrania_wymaganej_liczby_podpisow__isnull=True).update(data_zebrania_wymaganej_liczby_podpisow=timezone.localdate())
        message = _('You signed this motion for a referendum.')
        messages.success(request, (message))
        return redirect('glosowania:details', pk)

    if request.POST.get('withdraw'):
        with transaction.atomic():
            nowy_projekt, response = _get_and_check_decision(request, pk, Decyzja.Status.PROPOSITION, _('This motion no longer accepts signatures.'))
            if response:
                return response
            osoba_podpisujaca = request.user
            deleted, __ = ZebranePodpisy.objects.filter(projekt=nowy_projekt, podpis_uzytkownika=osoba_podpisujaca).delete()
            if deleted:
                Decyzja.objects.filter(pk=pk).update(ile_osob_podpisalo=F('ile_osob_podpisalo') - 1)
                nowy_projekt.refresh_from_db(fields=['ile_osob_podpisalo', 'data_zebrania_wymaganej_liczby_podpisow'])
                if nowy_projekt.ile_osob_podpisalo < SiteParameters.get().wymaganych_podpisow:
                    Decyzja.objects.filter(pk=pk).update(data_zebrania_wymaganej_liczby_podpisow=None)
        message = _('Not signed.')
        messages.success(request, (message))
        return redirect('glosowania:details', pk)

    if request.POST.get('tak'):
        try:
            code, response = _cast_vote(request, pk, True)
            if response:
                return response
        except redis.RedisError:
            # If vote storage is unreachable, the KtoJuzGlosowal row above is
            # rolled back with the rest of the transaction, so the user isn't
            # marked as having voted without their vote being recorded.
            log.error(f"Vote storage unavailable while casting a vote on decyzja {pk}", exc_info=True)
            messages.error(request, _('Voting is temporarily unavailable. Please try again in a moment.'))
            return redirect('glosowania:details', pk)
        except OperationalError as error:
            if not _is_database_locked(error):
                raise
            log.error('SQLite remained locked while casting a vote on decyzja %s', pk, exc_info=True)
            return _handle_locked_vote(request, pk)

        message1 = str(_('Your vote has been saved. You voted Yes.'))
        messages.success(request, (message1), extra_tags='persist')

        message2 = _('Your verification code is: %(code)s') % {'code': code}
        messages.error(request, (message2), extra_tags='persist')

        message3 = str(_('Write down your code or create screenshot to verify it when the referendum is over. This code will be presented just once and will be not related to you.'))
        messages.info(request, (message3), extra_tags='persist')

        return redirect('glosowania:details', pk)

    if request.POST.get('nie'):
        try:
            code, response = _cast_vote(request, pk, False)
            if response:
                return response
        except redis.RedisError:
            log.error(f"Vote storage unavailable while casting a vote on decyzja {pk}", exc_info=True)
            messages.error(request, _('Voting is temporarily unavailable. Please try again in a moment.'))
            return redirect('glosowania:details', pk)
        except OperationalError as error:
            if not _is_database_locked(error):
                raise
            log.error('SQLite remained locked while casting a vote on decyzja %s', pk, exc_info=True)
            return _handle_locked_vote(request, pk)

        message1 = str(_('Your vote has been saved. You voted No.'))
        messages.success(request, (message1), extra_tags='persist')

        message2 = _('Your verification code is: %(code)s') % {'code': code}
        messages.error(request, (message2), extra_tags='persist')

        message3 = str(_('Write down your code or create screenshot to verify it when the referendum is over. This code will be presented just once and will be not related to you.'))
        messages.info(request, (message3), extra_tags='persist')

        return redirect('glosowania:details', pk)

    # GET request - fetch details with retry logic for database lock errors
    max_retries = 3
    retry_delay = 0.5

    for attempt in range(max_retries):
        try:
            szczegoly = get_object_or_404(Decyzja.objects.select_related('chat_room'), pk=pk)
            break
        except OperationalError as e:
            if 'database is locked' in str(e) and attempt < max_retries - 1:
                time.sleep(retry_delay)
                retry_delay *= 2
                continue
            raise

    abolished_ids = [int(value) for value in (szczegoly.znosi or '').split(',') if value.strip().isdigit()]

    # check if already signed and voted in single query
    signed = ZebranePodpisy.objects.filter(projekt=pk, podpis_uzytkownika=request.user).exists()
    voted = KtoJuzGlosowal.objects.filter(projekt=pk, ktory_uzytkownik_juz_zaglosowal=request.user).exists()

    # Report
    report = VoteCode.objects.filter(project_id=pk).order_by('vote', 'code')

    # List of voters
    voters = KtoJuzGlosowal.objects.filter(projekt=pk).select_related('ktory_uzytkownik_juz_zaglosowal').order_by('ktory_uzytkownik_juz_zaglosowal__username')

    navigation_items = _status_list_queryset(request.GET, szczegoly.status, author_signed=szczegoly.status in (Decyzja.Status.DISCUSSION, Decyzja.Status.REFERENDUM))
    navigation = build_detail_navigation(request, navigation_items, pk, 'glosowania:details')

    chat_room = szczegoly.chat_room

    # Check if chat room has unseen messages
    chat_unread_counts = ChatRoomRepository(request.user).get_unread_message_counts_for_rooms_sync([chat_room.id] if chat_room else [])
    chat_unread_count = chat_unread_counts.get(chat_room.id, 0) if chat_room else 0
    chat_room_pulse_class = "tw-chat-room-pulse" if chat_unread_count else ""

    # Query arguments for this decision
    arguments = list(Argument.objects.filter(decyzja=pk).select_related('author').order_by('created_at', 'pk'))
    approval_time = szczegoly.data_ostatniej_modyfikacji if szczegoly.status == Decyzja.Status.APPROVED else None
    for argument in arguments:
        argument.is_post_approval = bool(approval_time and argument.created_at > approval_time)

    # Separate into positive and negative
    positive_arguments = [arg for arg in arguments if arg.argument_type == 'FOR']
    negative_arguments = [arg for arg in arguments if arg.argument_type == 'AGAINST']

    # Create argument form for adding new arguments
    argument_form = ArgumentForm()

    return render(
        request,
        'glosowania/szczegoly.html',
        {
            'id': szczegoly,
            'abolished_ids': abolished_ids,
            'signed': signed,
            'voted': voted,
            'report': report,
            'voters': voters,
            'current_user': request.user,
            'state': szczegoly.get_status_display(),
            'data_referendum_stop': szczegoly.data_referendum_stop,
            'previous_url': navigation['previous_url'],
            'next_url': navigation['next_url'],
            'chat_room': chat_room,
            'chat_room_pulse_class': chat_room_pulse_class,
            'chat_unread_count': chat_unread_count,
            'positive_arguments': positive_arguments,
            'negative_arguments': negative_arguments,
            'argument_form': argument_form,
            'MESSAGE_MAX_LENGTH': s.MESSAGE_MAX_LENGTH,
            'ec_translations': get_chat_translations(),
            'stepper_status': szczegoly.status,
        },
    )


@login_required
def add_argument(request: HttpRequest, pk: int):
    """Add a new argument to decision pk"""
    decyzja = get_object_or_404(Decyzja, pk=pk)

    if not decyzja.can_add_arguments:
        messages.error(request, _("Arguments can be added only after the proposition stage."))
        return redirect('glosowania:details', pk)

    if request.method == 'POST':
        form = ArgumentForm(request.POST)
        if form.is_valid():
            argument = form.save(commit=False)
            argument.decyzja = decyzja
            argument.author = request.user
            argument.save()

            try:
                vote_argument_added.send(sender=Argument, argument=argument)
            except Exception:
                log.exception("Failed to notify about voting argument #%s", argument.pk)

            if decyzja.chat_room_id:
                try:
                    referendum_url = build_site_url(f'/glosowania/details/{pk}')
                    message_text = _("A new argument was added to this referendum:")
                    message_text += " <a href='%s'>%s</a>" % (referendum_url, _("Referendum"))
                    chat_message_requested.send(sender=Argument, room_id=decyzja.chat_room_id, message_text=message_text, from_user=None, anonymous=False, notify_members=False)
                except Exception:
                    log.exception("Failed to notify referendum chat about argument #%s", argument.pk)

            arg_type = argument.get_argument_type_display()
            message = _("Your {type} argument has been added.").format(type=arg_type.lower())
            messages.success(request, message)

            log.info(f"User {request.user} added {argument.argument_type} argument to decision #{pk}")
        else:
            messages.error(request, _("There was an error with your argument. Please try again."))

    return redirect('glosowania:details', pk)


@login_required
def edit_argument(request: HttpRequest, argument_id: int):
    """Edit an existing argument (only by its author)"""
    argument = get_object_or_404(Argument, pk=argument_id)

    # Check if user is the author
    if argument.author != request.user:
        messages.error(request, _("You can only edit your own arguments."))
        return redirect('glosowania:details', argument.decyzja.pk)

    # Block editing after voting has ended
    if argument.decyzja.voting_has_ended:
        messages.error(request, _("Arguments cannot be edited after voting has ended."))
        return redirect('glosowania:details', argument.decyzja.pk)

    if request.method == 'POST':
        form = ArgumentForm(request.POST, instance=argument)
        if form.is_valid():
            form.save()
            messages.success(request, _("Your argument has been updated."))
            log.info(f"User {request.user} edited argument #{argument_id}")
        else:
            messages.error(request, _("There was an error with your argument. Please try again."))

    return redirect('glosowania:details', argument.decyzja.pk)


@login_required
def delete_argument(request: HttpRequest, argument_id: int):
    """Delete an argument (only by its author)"""
    argument = get_object_or_404(Argument, pk=argument_id)
    decyzja_pk = argument.decyzja.pk

    # Check if user is the author
    if argument.author != request.user:
        messages.error(request, _("You can only delete your own arguments."))
        return redirect('glosowania:details', decyzja_pk)

    # Block deletion after voting has ended
    if argument.decyzja.voting_has_ended:
        messages.error(request, _("Arguments cannot be deleted after voting has ended."))
        return redirect('glosowania:details', decyzja_pk)

    if request.method == 'POST':
        log.info(f"User {request.user} deleted argument #{argument_id} from decision #{decyzja_pk}")
        argument.delete()
        messages.success(request, _("Your argument has been deleted."))
        return redirect('glosowania:details', decyzja_pk)

    return redirect('glosowania:details', decyzja_pk)
