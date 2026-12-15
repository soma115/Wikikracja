from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.utils import build_site_url, user_display_name
from glosowania.forms import DecyzjaForm
from glosowania.models import Decyzja, DecyzjaWersja

from .common import _safe_send_vote_state_changed, log


@login_required
def dodaj(request: HttpRequest):
    # Dodaj nową propozycję przepisu:
    # nowy = DecyzjaForm(request.POST or None)
    if request.method == 'POST':
        form = DecyzjaForm(request.POST)
        if form.is_valid():
            form = form.save(commit=False)
            form.author = request.user
            form.data_powstania = timezone.localdate()
            # form.ile_osob_podpisalo += 1
            form.status = Decyzja.Status.PROPOSITION
            form.path = _("Proposition")
            form.save()
            # signed = ZebranePodpisy.objects.create(projekt=form, podpis_uzytkownika = request.user)

            log.info(f"New proposal {form.id} added by {form.author}")
            message = _("New proposal has been saved.")
            messages.success(request, (message))

            log.info(
                f'EMAIL_DIAG trigger=new_law_proposal source=glosowania.views.dodaj actor_user_id={request.user.id} actor_username={request.user.username} decision_id={form.id} subject={_("New law proposal")}'
            )
            click_action = build_site_url(f'/glosowania/details/{form.id}')
            _safe_send_vote_state_changed(
                request,
                sender='glosowania.views.dodaj',
                decyzja=form,
                transition='proposed',
                title=_('New law proposal'),
                body=f'{user_display_name(request.user)}: {form.title}',
                click_action=click_action,
                tag=f'vote-{form.id}',
                email_subject=_('New law proposal'),
                email_body=_('{user} added new law proposal: "{title}"\nYou can read it here: {url}\nYou can discuss it in the chat attached to the proposal.').format(
                    user=user_display_name(request.user), title=form.title, url=click_action
                ),
                notification_type='glosowania',
                ws_type='vote.notification',
                log_prefix='glosowania: ',
                in_thread=True,
                daemon=True,
                vote_id=form.id,
            )

            return redirect('glosowania:proposition')
        else:
            messages.error(request, _('Please correct the errors below.'))
            return render(request, 'glosowania/dodaj.html', {'form': form})
    else:
        form = DecyzjaForm()
    return render(request, 'glosowania/dodaj.html', {'form': form})


@login_required
def edit(request: HttpRequest, pk: int):
    try:
        decision = Decyzja.objects.get(pk=pk)
    except Decyzja.DoesNotExist:
        return redirect('glosowania:index')

    if decision.author != request.user:
        return redirect('glosowania:details', pk)

    if decision.status != Decyzja.Status.PROPOSITION:
        return redirect('glosowania:details', pk)

    # Parameter referenda use a dedicated form pre-filled with proposed values.
    if decision.proposed_parameters is not None or decision.proposed_brand_mark:
        return redirect('glosowania:parameters_edit', pk)

    if request.method == 'POST':
        form = DecyzjaForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                next_version = decision.wersje.count() + 1
                DecyzjaWersja.objects.create(
                    decyzja=decision,
                    modified_by=request.user,
                    version_number=next_version,
                    title=decision.title,
                    tresc=decision.tresc,
                    kara=decision.kara,
                    uzasadnienie=decision.uzasadnienie,
                    znosi=decision.znosi,
                )
                decision.title = form.cleaned_data['title']
                decision.tresc = form.cleaned_data['tresc']
                decision.kara = form.cleaned_data['kara']
                decision.uzasadnienie = form.cleaned_data['uzasadnienie']
                decision.znosi = form.cleaned_data['znosi']
                decision.save()
            message = _("Saved.")
            messages.success(request, (message))

            click_action = build_site_url(f'/glosowania/details/{decision.id}')
            _safe_send_vote_state_changed(
                request,
                sender='glosowania.views.edit',
                decyzja=decision,
                transition='modified',
                title=_("Proposal no. {} has been modified").format(decision.id),
                body=_('{user} modified proposal: "{title}"').format(user=user_display_name(request.user), title=decision.title),
                click_action=click_action,
                tag=f'vote-{decision.id}',
                email_subject=_("Proposal no. {} has been modified").format(decision.id),
                email_body=_('{user} modified proposal: "{title}"\nYou can read new version here: {url}').format(user=user_display_name(request.user), title=decision.title, url=click_action),
                notification_type='glosowania',
                ws_type='vote.notification',
                in_thread=True,
                daemon=True,
                log_prefix='glosowania: ',
                vote_id=decision.id,
            )
            return redirect('glosowania:proposition')
    else:  # request.method != 'POST':
        form = DecyzjaForm(initial={'author': decision.author, 'title': decision.title, 'tresc': decision.tresc, 'kara': decision.kara, 'uzasadnienie': decision.uzasadnienie, 'znosi': decision.znosi})

    # log.info(f"Proposal {decision.id} modified by {request.user}") # Can't log that because it kicks in on form open (not on save)
    return render(request, 'glosowania/edit.html', {'form': form})


@login_required
def delete_proposal(request: HttpRequest, pk: int):
    decision = get_object_or_404(Decyzja, pk=pk)
    if decision.author != request.user or decision.status != Decyzja.Status.PROPOSITION:
        return redirect('glosowania:details', pk)

    if request.method == 'POST':
        decision.delete()
        messages.success(request, _('Your proposal has been deleted.'))
        return redirect('glosowania:proposition')

    return redirect('glosowania:details', pk)
