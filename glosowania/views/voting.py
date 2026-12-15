import random
import time
import uuid

import redis
from django.contrib import messages
from django.db import IntegrityError, OperationalError, transaction
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from glosowania.models import Decyzja, KtoJuzGlosowal
from glosowania.vote_buffer import discard_pending_vote, push_pending_vote

from .common import log


def generate_code():
    return ''.join([random.SystemRandom().choice('abcdefghjkmnoprstuvwxyz23456789') for i in range(5)])


def _get_and_check_decision(request, pk, allowed_status, error_message):
    """Fetch a decision with select_for_update and verify it has the expected status.

    Returns a tuple ``(decision, response)``. ``response`` is an early redirect
    that should be returned by the caller when it is not ``None``.
    """
    try:
        decision = Decyzja.objects.select_for_update().get(pk=pk)
    except Decyzja.DoesNotExist:
        return None, redirect('glosowania:index')
    if decision.status != allowed_status:
        messages.error(request, error_message)
        return None, redirect('glosowania:details', pk)
    return decision, None


def _is_database_locked(error):
    return 'database is locked' in str(error).lower()


def _handle_locked_vote(request, pk):
    """Return a safe response when a vote transaction remains locked."""
    try:
        voted = KtoJuzGlosowal.objects.filter(projekt=pk, ktory_uzytkownik_juz_zaglosowal=request.user).exists()
    except OperationalError:
        voted = False

    if voted:
        _add_already_voted_message(request)
    else:
        messages.error(request, _('Voting is temporarily unavailable. Please try again in a moment.'))
    return redirect('glosowania:details', pk)


def _add_already_voted_message(request):
    messages.warning(request, _('You have already voted in this referendum. Your second vote was not saved.'), extra_tags='persist')


def _cast_vote(request, pk, vote):
    """Record a vote and queue its anonymous verification code.

    SQLite can fail while upgrading the read lock from ``select_for_update`` to
    the insert below. The Redis operation id is generated once for the whole
    request, so retrying the transaction cannot enqueue the same vote twice.
    """
    max_retries = 3
    retry_delay = 0.9
    operation_id = uuid.uuid4().hex
    code = generate_code()

    for attempt in range(max_retries):
        try:
            with transaction.atomic():
                decision, response = _get_and_check_decision(request, pk, Decyzja.Status.REFERENDUM, _('This motion is not currently open for voting.'))
                if response:
                    return None, response
                if decision.data_referendum_stop and decision.data_referendum_stop < timezone.localdate():
                    messages.error(request, _('This motion is not currently open for voting.'))
                    return None, redirect('glosowania:details', pk)

                voter = request.user
                already_voted = KtoJuzGlosowal.objects.filter(projekt=decision, ktory_uzytkownik_juz_zaglosowal=voter).exists()
                if already_voted:
                    _add_already_voted_message(request)
                    return None, redirect('glosowania:details', pk)

                glos = KtoJuzGlosowal(projekt=decision, ktory_uzytkownik_juz_zaglosowal=voter)
                glos.save()
                # The vote's content is queued outside the SQL database (see
                # glosowania.vote_buffer) instead of being written to VoteCode
                # here, so it isn't created in the same instant/order as the
                # KtoJuzGlosowal row above. It is shuffled into VoteCode - and
                # counted into za/przeciw - only once the referendum closes
                # (glosowania.management.commands.vote). The operation id is
                # not stored in SQLite and is only used for Redis deduplication.
                push_pending_vote(decision.id, operation_id, code, vote)
            return code, None
        except IntegrityError:
            # A concurrent request may have won the unique constraint after
            # both requests passed the existence check. Its vote is the one
            # that counts; remove this request's known Redis reservation.
            try:
                discard_pending_vote(pk, operation_id)
            except redis.RedisError:
                log.error('Could not discard an uncommitted vote buffer entry for decyzja %s', pk, exc_info=True)
                raise
            _add_already_voted_message(request)
            return None, redirect('glosowania:details', pk)
        except OperationalError as error:
            if not _is_database_locked(error) or attempt == max_retries - 1:
                raise
            time.sleep(retry_delay)
            retry_delay *= 2
