import html

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files import File
from django.db import transaction
from django.http import HttpRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.utils import build_site_url, user_display_name
from glosowania.dashboard import get_vote_storage_reliability_context
from glosowania.forms import ParametersProposalForm
from glosowania.models import Decyzja, DecyzjaWersja
from site_settings.models import SiteParameters
from site_settings.params import describe_changes, specs_by_category

from .common import _delete_stored_file, _safe_send_vote_state_changed, log

# proposition = 1
# discussion = 2
# referendum = 3
# rejected = 4
# approved = 5


@login_required
def parameters(request: HttpRequest):
    sp = SiteParameters.get()

    # Grouped current values for display (category label -> [(spec, value), ...]).
    groups = []
    for _key, label, specs in specs_by_category():
        groups.append((label, [(spec, getattr(sp, spec.name)) for spec in specs]))

    context = {
        'signatures': sp.wymaganych_podpisow,
        'signatures_span': sp.czas_na_zebranie_podpisow,
        'queue_span': sp.dyskusja,
        'referendum_span': sp.czas_trwania_referendum,
        'parameter_groups': groups,
        'stepper_info_active': True,
    }
    context.update(get_vote_storage_reliability_context())
    return render(request, 'glosowania/parameters.html', context)


@login_required
def parameters_propose(request: HttpRequest, pk: int = None):
    """Show a pre-filled form of all system parameters and create (or edit) a
    referendum (Decyzja) from the changed values.

    When ``pk`` is given, an existing parameter referendum is edited in place
    (a DecyzjaWersja snapshot is stored), instead of creating a new one.
    """
    decyzja = None
    if pk is not None:
        decyzja = get_object_or_404(Decyzja, pk=pk)
        # Only the author may edit, and only while it is still a proposition.
        if decyzja.author != request.user or decyzja.status != Decyzja.Status.PROPOSITION:
            return redirect('glosowania:details', pk)

    if request.method == 'POST':
        form = ParametersProposalForm(request.POST, request.FILES, decyzja=decyzja)
        if form.is_valid():
            changes = form.changed_parameters()
            new_logo = form.cleaned_data.get('brand_mark')
            removes_logo = bool(form.cleaned_data.get('remove_brand_mark'))
            old_logo = decyzja.proposed_brand_mark if decyzja and decyzja.proposed_brand_mark else None
            old_logo_name = old_logo.name if old_logo else None
            stored_files = []

            # Build a human readable change list used as the referendum body.
            # NOTE: the |richtext filter only keeps b/i/u/br/a tags, so we use <br>/<b>.
            rows = describe_changes(changes)
            lines = [f'{html.escape(str(label))}: <b>{html.escape(str(old))}</b> → <b>{html.escape(str(new))}</b>' for label, old, new in rows]
            if removes_logo and old_logo:
                lines.append(html.escape(str(_('Proposed logo removed from this referendum'))))
            elif new_logo or old_logo:
                lines.append(f'{html.escape(str(_("Logo")))}: <b>{html.escape(str(_("new logo")))}</b>')
            tresc = str(_('Proposed change of system parameters:')) + '<br>' + '<br>'.join(lines)

            try:
                with transaction.atomic():
                    if decyzja is None:
                        decyzja = Decyzja(author=request.user, title=str(_('System parameters change')), data_powstania=timezone.localdate(), status=Decyzja.Status.PROPOSITION, path=str(_('Proposition')))
                    else:
                        # Snapshot the current version before overwriting.
                        version = DecyzjaWersja.objects.create(
                            decyzja=decyzja,
                            modified_by=request.user,
                            version_number=decyzja.wersje.count() + 1,
                            title=decyzja.title,
                            tresc=decyzja.tresc,
                            kara=decyzja.kara,
                            uzasadnienie=decyzja.uzasadnienie,
                            znosi=decyzja.znosi,
                            proposed_parameters=decyzja.proposed_parameters,
                        )
                        if old_logo:
                            with old_logo.open('rb') as source:
                                version.proposed_brand_mark.save(old_logo_name.rsplit('/', 1)[-1], File(source), save=False)
                            stored_files.append((version.proposed_brand_mark.storage, version.proposed_brand_mark.name))
                            version.save(update_fields=['proposed_brand_mark'])

                    decyzja.tresc = tresc
                    decyzja.uzasadnienie = form.cleaned_data['uzasadnienie']
                    decyzja.znosi = form.cleaned_data['znosi']
                    decyzja.proposed_parameters = changes
                    if new_logo:
                        decyzja.proposed_brand_mark.save(new_logo.name.rsplit('/', 1)[-1], new_logo, save=False)
                        stored_files.append((decyzja.proposed_brand_mark.storage, decyzja.proposed_brand_mark.name))
                    elif removes_logo:
                        decyzja.proposed_brand_mark = None
                    decyzja.save()
            except Exception:
                for storage, name in stored_files:
                    _delete_stored_file(storage, name)
                raise

            new_logo_name = decyzja.proposed_brand_mark.name if decyzja.proposed_brand_mark else None
            if old_logo and old_logo_name != new_logo_name:
                transaction.on_commit(lambda: _delete_stored_file(old_logo.storage, old_logo_name))

            if pk is None:
                log.info(f'New parameters referendum {decyzja.id} added by {request.user} changes={changes}')
                messages.success(request, _('New proposal has been saved.'))
                click_action = build_site_url(f'/glosowania/details/{decyzja.id}')
                _safe_send_vote_state_changed(
                    request,
                    sender='glosowania.views.parameters_propose',
                    decyzja=decyzja,
                    transition='proposed',
                    title=str(_('New law proposal')),
                    body=f'{user_display_name(request.user)}: {decyzja.title}',
                    click_action=click_action,
                    tag=f'vote-{decyzja.id}',
                    email_subject=str(_('New law proposal')),
                    email_body=str(_('{user} added new law proposal: "{title}"\nYou can read it here: {url}\nYou can discuss it in the chat attached to the proposal.')).format(
                        user=user_display_name(request.user), title=decyzja.title, url=click_action
                    ),
                    notification_type='glosowania',
                    ws_type='vote.notification',
                    log_prefix='glosowania: ',
                    in_thread=True,
                    daemon=True,
                    vote_id=decyzja.id,
                )
            else:
                log.info(f'Parameters referendum {decyzja.id} edited by {request.user} changes={changes}')
                messages.success(request, _('Saved.'))
            return redirect('glosowania:proposition')
    else:
        form = ParametersProposalForm(decyzja=decyzja)

    return render(request, 'glosowania/parameters_propose.html', {'form': form, 'decyzja': decyzja})
