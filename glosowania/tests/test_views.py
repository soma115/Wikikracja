"""Tests for glosowania views."""

import io
import re
from datetime import date, timedelta
from unittest.mock import AsyncMock, call, patch

import pytest
import redis
from django import forms
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import OperationalError
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import override
from PIL import Image

from chat.models import Message
from glosowania.forms import ParametersProposalForm
from glosowania.models import Argument, Decyzja, DecyzjaWersja, KtoJuzGlosowal, VoteCode, ZebranePodpisy
from glosowania.templatetags.glosowania_stepper import glosowania_stepper
from site_settings.models import SiteParameters

User = get_user_model()


def _image_upload(name, image_format):
    output = io.BytesIO()
    mode = 'RGB' if image_format == 'JPEG' else 'RGBA'
    Image.new(mode, (64, 64), (0, 0, 0) if mode == 'RGB' else (0, 0, 0, 0)).save(output, format=image_format)
    return SimpleUploadedFile(name, output.getvalue(), content_type=f'image/{image_format.lower()}')


def _parameters_proposal_data(form, reason):
    data = {}
    for name, field in form.fields.items():
        value = field.initial
        if isinstance(field, forms.BooleanField):
            if value:
                data[name] = 'on'
        elif value is not None:
            data[name] = str(value)
    data['uzasadnienie'] = reason
    return data


def _edit_parameters_post_data(decision, **overrides):
    form = ParametersProposalForm(decyzja=decision)
    data = _parameters_proposal_data(form, 'Updated reason')
    data['acceptance'] = '11'
    data.update(overrides)
    return data


def _parameter_decision_with_logo(author):
    decision = Decyzja.objects.create(title='Parameter proposal', tresc='Old parameters', uzasadnienie='Old reason', status=Decyzja.Status.PROPOSITION, author=author, proposed_parameters={'acceptance': 10})
    decision.proposed_brand_mark_light.save('old.png', _image_upload('old.png', 'PNG'), save=True)
    return decision


def _detail_meta_labels(response):
    content = response.content.decode()
    meta = content.split('<div class="tw-detail-meta">', 1)[1].split('</div>', 1)[0]
    translations = {
        'Autor': 'Author',
        'Utworzone': 'Created',
        'Utworzono': 'Created',
        'Podpisy': 'Signatures',
        'Start dyskusji': 'Discussion start',
        'Referendum': 'Referendum',
        'Zatwierdzone': 'Approved',
        'Odrzucone': 'Rejected',
        'Status': 'Status',
    }
    return [translations.get(label, label) for label in re.findall(r'tw-detail-meta-label">([^<]+)</span>', meta)]


@pytest.mark.django_db
def test_parameters_proposal_accepts_only_png_logo():
    form = ParametersProposalForm()
    assert form.fields['brand_mark_light'].widget.attrs['accept'] == 'image/png'
    with override('en'):
        assert 'transparent background' in str(form.fields['brand_mark_light'].help_text)

    jpeg = form.fields['brand_mark_light'].clean(_image_upload('logo.jpg', 'JPEG'))
    form.cleaned_data = {'brand_mark_light': jpeg}
    with pytest.raises(forms.ValidationError, match='PNG'):
        form.clean_brand_mark_light()


@pytest.mark.django_db
def test_parameters_proposal_accepts_png_logo():
    form = ParametersProposalForm()
    png = form.fields['brand_mark_light'].clean(_image_upload('logo.png', 'PNG'))
    form.cleaned_data = {'brand_mark_light': png}

    normalized = form.clean_brand_mark_light()

    assert normalized.name == 'brand_mark_light.png'


@pytest.mark.django_db
def test_archived_document_retention_is_not_voteable():
    form = ParametersProposalForm()

    assert 'delete_archived_document_after' not in form.fields


@pytest.mark.django_db
def test_parameters_highlights_stepper_info_control(sample_users):
    client = Client()
    client.force_login(sample_users[0])

    response = client.get('/glosowania/parameters/')

    assert response.status_code == 200
    assert response.context['stepper_info_active'] is True
    stepper = glosowania_stepper({'request': response.wsgi_request, 'stepper_info_active': True})
    assert stepper['info_active'] is True
    assert not any(step['active'] for step in stepper['steps'])


@pytest.mark.django_db
def test_details_highlights_stepper_for_decision_status(sample_users):
    client = Client()
    client.force_login(sample_users[0])
    decyzja = Decyzja.objects.create(title='Referendum', tresc='Text', status=Decyzja.Status.REFERENDUM, author=sample_users[0])

    response = client.get(f'/glosowania/details/{decyzja.pk}/?sort=none')

    assert response.status_code == 200
    assert response.context['stepper_status'] == Decyzja.Status.REFERENDUM
    assert str(_('This referendum was restarted after a technical failure.')) not in response.content.decode()
    stepper = glosowania_stepper({'request': response.wsgi_request, 'stepper_status': Decyzja.Status.REFERENDUM})
    assert stepper['steps'][2]['active'] is True
    assert not stepper['info_active']


@pytest.mark.django_db
def test_details_does_not_use_decision_text_as_avatar_element_id(sample_users):
    author = sample_users[0]
    profile = author.uzytkownik
    profile.avatar = 'author-avatar.png'
    profile.save(update_fields=['avatar'])
    decision = Decyzja.objects.create(title='Closed loop money', tresc='1. Zamknięty obieg pieniądza', author=author)
    client = Client()
    client.force_login(author)

    response = client.get(f'/glosowania/details/{decision.pk}/')
    content = response.content.decode()

    assert response.status_code == 200
    assert f'id="{decision}"' not in content
    assert 'class="tw-avatar tw-avatar-xs' in content


@pytest.mark.django_db
def test_details_shows_deleted_voter_initials(sample_users):
    voter = sample_users[0]
    viewer = sample_users[1]
    voter.first_name = 'Alice'
    voter.last_name = 'Example'
    voter.save(update_fields=['first_name', 'last_name'])
    decision = Decyzja.objects.create(title='Closed referendum', tresc='Text', status=Decyzja.Status.APPROVED, author=viewer)
    participation = KtoJuzGlosowal.objects.create(projekt=decision, ktory_uzytkownik_juz_zaglosowal=voter)

    voter.delete()

    participation.refresh_from_db()
    assert participation.ktory_uzytkownik_juz_zaglosowal is None
    assert participation.voter_initials == 'AE'

    client = Client()
    client.force_login(viewer)
    with override('en'):
        response = client.get(f'/glosowania/details/{decision.pk}/')

    assert response.status_code == 200
    content = response.content.decode()
    assert 'AE' in content
    assert 'Former group member' not in content


@pytest.mark.django_db
def test_details_keeps_fallback_for_voters_without_saved_initials(sample_users):
    viewer = sample_users[0]
    viewer.uzytkownik.language = 'en'
    viewer.uzytkownik.save(update_fields=['language'])
    decision = Decyzja.objects.create(title='Closed referendum', tresc='Text', status=Decyzja.Status.APPROVED, author=viewer)
    KtoJuzGlosowal.objects.create(projekt=decision, ktory_uzytkownik_juz_zaglosowal=None)
    client = Client()
    client.force_login(viewer)

    with override('en'):
        response = client.get(f'/glosowania/details/{decision.pk}/')

    assert response.status_code == 200
    assert response.context['voters'].count() == 1
    assert 'Former group member' in response.content.decode()


@pytest.mark.django_db
def test_details_shows_restart_notice_during_open_referendum(sample_users):
    client = Client()
    client.force_login(sample_users[0])
    stop_date = timezone.localdate() + timedelta(days=5)
    decyzja = Decyzja.objects.create(title='Restarted referendum', tresc='Text', status=Decyzja.Status.REFERENDUM, data_referendum_stop=stop_date, referendum_restart_count=1, author=sample_users[0])

    response = client.get(f'/glosowania/details/{decyzja.pk}/')
    content = response.content.decode()

    assert str(_('This referendum was restarted after a technical failure.')) in content
    assert (
        str(_('Votes and verification codes from before the restart are no longer valid. If you voted earlier, please vote again before %(end_date)s.')) % {'end_date': stop_date.strftime('%d.%m.%Y')} in content
    )


@pytest.mark.django_db
def test_details_shows_restart_history_after_referendum_closes(sample_users):
    client = Client()
    client.force_login(sample_users[0])
    decyzja = Decyzja.objects.create(title='Restarted referendum', tresc='Text', status=Decyzja.Status.APPROVED, referendum_restart_count=1, author=sample_users[0])

    response = client.get(f'/glosowania/details/{decyzja.pk}/')
    content = response.content.decode()

    assert str(_('Votes and verification codes from earlier rounds were discarded. The result reflects only the final round.')) in content


@pytest.mark.django_db
def test_details_links_to_abolished_decisions(sample_users):
    author = sample_users[0]
    first = Decyzja.objects.create(title='First rule', tresc='Text', author=author)
    second = Decyzja.objects.create(title='Second rule', tresc='Text', author=author)
    proposal = Decyzja.objects.create(title='Replacement rule', tresc='Text', znosi=f'{first.pk},{second.pk}', author=author)
    client = Client()
    client.force_login(author)

    with override('en'):
        response = client.get(f'/glosowania/details/{proposal.pk}/')
    content = response.content.decode()

    assert response.status_code == 200
    assert f'<a href="/glosowania/details/{first.pk}/" class="tw-text-primary-link">{first.pk}</a>' in content
    assert f'<a href="/glosowania/details/{second.pk}/" class="tw-text-primary-link">{second.pk}</a>' in content
    assert content.index('fa-ban') < content.index('fa-file-lines fa-fw')


@pytest.mark.django_db
def test_details_does_not_show_edit_action_for_orphaned_proposition(sample_users):
    client = Client()
    client.force_login(sample_users[0])
    decyzja = Decyzja.objects.create(title='Orphaned proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=None)

    response = client.get(f'/glosowania/details/{decyzja.pk}/')

    assert response.status_code == 200
    assert f'/glosowania/edit/{decyzja.pk}/' not in response.content.decode()


@pytest.mark.django_db
def test_author_sees_delete_action_for_proposition(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Deletable proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    client = Client()
    client.force_login(author)

    response = client.get(f'/glosowania/details/{decision.pk}/')

    content = response.content.decode()
    assert response.status_code == 200
    assert 'data-tw-target="#deleteProposalModal"' in content
    assert f'action="/glosowania/delete/{decision.pk}/"' in content


@pytest.mark.django_db
def test_author_can_delete_proposition(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Deletable proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/delete/{decision.pk}/')

    assert response.status_code == 302
    assert response.url == '/glosowania/proposition/'
    assert not Decyzja.objects.filter(pk=decision.pk).exists()


@pytest.mark.django_db
def test_other_user_cannot_delete_proposition(sample_users):
    author, other = sample_users[:2]
    decision = Decyzja.objects.create(title='Protected proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    client = Client()
    client.force_login(other)

    response = client.post(f'/glosowania/delete/{decision.pk}/')

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    assert Decyzja.objects.filter(pk=decision.pk).exists()


@pytest.mark.django_db
def test_edit_proposal_uses_shared_form_layout(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Editable proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    client = Client()
    client.force_login(author)

    response = client.get(f'/glosowania/edit/{decision.pk}/')
    content = response.content.decode()

    assert response.status_code == 200
    assert 'tw-section-heading tw-mb-0' in content
    assert 'tw-alert tw-alert-danger' not in content
    assert 'tw-flex tw-flex-wrap tw-gap-2' in content
    assert content.index('name="znosi"') < content.index('name="tresc"')


@pytest.mark.django_db
def test_add_proposal_places_abolished_field_before_law_text(sample_users):
    client = Client()
    client.force_login(sample_users[0])

    response = client.get('/glosowania/nowy/')
    content = response.content.decode()

    assert response.status_code == 200
    assert content.index('name="znosi"') < content.index('name="tresc"')


@pytest.mark.django_db
def test_edit_proposal_updates_fields_and_creates_version(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Editable proposal', tresc='Old text', status=Decyzja.Status.PROPOSITION, author=author)
    client = Client()
    client.force_login(author)

    with patch('glosowania.views.proposals._safe_send_vote_state_changed'):
        response = client.post(f'/glosowania/edit/{decision.pk}/', {'title': 'Updated proposal', 'tresc': 'New text', 'uzasadnienie': 'Reason', 'kara': '', 'znosi': ''})

    assert response.status_code == 302
    assert response.url == '/glosowania/proposition/'
    decision.refresh_from_db()
    assert decision.title == 'Updated proposal'
    assert decision.tresc == 'New text'
    assert DecyzjaWersja.objects.filter(decyzja=decision, version_number=1).exists()


@pytest.mark.django_db
def test_proposal_history_shows_newest_changes_first(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Current title', tresc='Text 4', status=Decyzja.Status.PROPOSITION, author=author)
    for number in range(1, 4):
        DecyzjaWersja.objects.create(decyzja=decision, modified_by=author, version_number=number, title=f'Title {number}', tresc=f'Text {number}', uzasadnienie='', kara='', znosi='')

    client = Client()
    client.force_login(author)
    response = client.get(f'/glosowania/details/{decision.pk}/historia/')

    assert [entry['version'].version_number for entry in response.context['entries']] == [3, 2, 1]
    newest_saved_version_diffs = response.context['entries'][0]['diffs']
    assert any('Text 2' in diff['html'] and 'Text 3' in diff['html'] for diff in newest_saved_version_diffs)

    content = response.content.decode()
    positions = [content.index('tw-historia-current-badge'), content.index('tw-historia-badge">v3'), content.index('tw-historia-badge">v2'), content.index('tw-historia-badge">v1')]
    assert positions == sorted(positions)


@pytest.mark.django_db
def test_edit_proposal_rolls_back_version_when_decision_save_fails(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Editable proposal', tresc='Old text', status=Decyzja.Status.PROPOSITION, author=author)
    client = Client()
    client.force_login(author)

    with patch.object(Decyzja, 'save', side_effect=RuntimeError('simulated save failure')), pytest.raises(RuntimeError, match='simulated save failure'):
        client.post(f'/glosowania/edit/{decision.pk}/', {'title': 'Updated proposal', 'tresc': 'New text', 'uzasadnienie': 'Reason', 'kara': '', 'znosi': ''})

    decision.refresh_from_db()
    assert decision.title == 'Editable proposal'
    assert decision.tresc == 'Old text'
    assert not DecyzjaWersja.objects.filter(decyzja=decision).exists()


@pytest.mark.django_db
def test_edit_proposal_invalid_post_rerenders_errors(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Editable proposal', tresc='Old text', status=Decyzja.Status.PROPOSITION, author=author)
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/edit/{decision.pk}/', {'title': '', 'tresc': '', 'uzasadnienie': '', 'kara': '', 'znosi': ''})

    assert response.status_code == 200
    assert response.context['form'].errors
    decision.refresh_from_db()
    assert decision.title == 'Editable proposal'


@pytest.mark.django_db
def test_edit_proposal_requires_author_and_login(sample_users):
    author, other = sample_users[:2]
    decision = Decyzja.objects.create(title='Protected proposal', tresc='Old text', status=Decyzja.Status.PROPOSITION, author=author)
    url = f'/glosowania/edit/{decision.pk}/'
    data = {'title': 'Unauthorized edit', 'tresc': 'Changed text', 'uzasadnienie': 'Reason', 'kara': '', 'znosi': ''}
    anonymous_client = Client()

    assert anonymous_client.get(url).status_code == 302
    assert anonymous_client.post(url, data).status_code == 302

    other_client = Client()
    other_client.force_login(other)
    response = other_client.get(url)
    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    response = other_client.post(url, data)
    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'

    decision.refresh_from_db()
    assert decision.title == 'Protected proposal'
    assert decision.tresc == 'Old text'
    assert not DecyzjaWersja.objects.filter(decyzja=decision).exists()


@pytest.mark.django_db
def test_edit_proposal_rejects_author_after_proposition(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Closed proposal', tresc='Original text', status=Decyzja.Status.DISCUSSION, author=author)
    client = Client()
    client.force_login(author)
    url = f'/glosowania/edit/{decision.pk}/'

    response = client.get(url)
    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    response = client.post(url, {'title': 'Unauthorized state change', 'tresc': 'Changed text', 'uzasadnienie': 'Reason', 'kara': '', 'znosi': ''})
    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    decision.refresh_from_db()
    assert decision.title == 'Closed proposal'
    assert decision.tresc == 'Original text'
    assert not DecyzjaWersja.objects.filter(decyzja=decision).exists()


@pytest.mark.django_db
def test_edit_parameters_updates_fields_and_creates_version(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Parameter proposal', tresc='Old parameters', uzasadnienie='Old reason', status=Decyzja.Status.PROPOSITION, author=author, proposed_parameters={'acceptance': 10})
    client = Client()
    client.force_login(author)
    response = client.post(f'/glosowania/parameters/propose/{decision.pk}/', _edit_parameters_post_data(decision))

    assert response.status_code == 302
    assert response.url == '/glosowania/proposition/'
    decision.refresh_from_db()
    assert decision.proposed_parameters['acceptance'] == 11
    assert DecyzjaWersja.objects.filter(decyzja=decision, version_number=1).exists()


@pytest.mark.django_db
def test_edit_parameters_can_change_only_abolished_decisions(sample_users):
    author = sample_users[0]
    old_decision = Decyzja.objects.create(title='Old rule', tresc='Old text', author=author)
    new_decision = Decyzja.objects.create(title='Another old rule', tresc='Other text', author=author)
    decision = Decyzja.objects.create(
        title='Parameter proposal', tresc='Old parameters', uzasadnienie='Old reason', znosi=str(old_decision.pk), status=Decyzja.Status.PROPOSITION, author=author, proposed_parameters={'acceptance': 10}
    )
    form = ParametersProposalForm(decyzja=decision)
    data = _parameters_proposal_data(form, 'Updated reason')
    data['znosi'] = str(new_decision.pk)
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/parameters/propose/{decision.pk}/', data)

    assert response.status_code == 302
    decision.refresh_from_db()
    assert decision.znosi == str(new_decision.pk)
    version = DecyzjaWersja.objects.get(decyzja=decision, version_number=1)
    assert version.znosi == str(old_decision.pk)


@pytest.mark.django_db
def test_edit_parameters_can_change_only_reasoning(sample_users):
    """Sama zmiana uzasadnienia w edycji propozycji parametrów musi się zapisać."""
    author = sample_users[0]
    old_decision = Decyzja.objects.create(title='Old rule', tresc='Old text', author=author)
    decision = Decyzja.objects.create(
        title='Parameter proposal', tresc='Old parameters', uzasadnienie='Old reason', znosi=str(old_decision.pk), status=Decyzja.Status.PROPOSITION, author=author, proposed_parameters={}
    )
    form = ParametersProposalForm(decyzja=decision)
    data = _parameters_proposal_data(form, 'Updated reason')
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/parameters/propose/{decision.pk}/', data)

    assert response.status_code == 302
    decision.refresh_from_db()
    assert decision.uzasadnienie == 'Updated reason'
    version = DecyzjaWersja.objects.get(decyzja=decision, version_number=1)
    assert version.uzasadnienie == 'Old reason'


@pytest.mark.django_db
def test_new_parameters_proposal_can_abolish_existing_decision(sample_users):
    author = sample_users[0]
    old_decision = Decyzja.objects.create(title='Old rule', tresc='Old text', author=author)
    form = ParametersProposalForm()
    data = _parameters_proposal_data(form, 'Replace an existing rule')
    data['znosi'] = str(old_decision.pk)
    client = Client()
    client.force_login(author)

    with patch('glosowania.views.parameters._safe_send_vote_state_changed') as send_notification:
        response = client.post('/glosowania/parameters/propose/', data)

    assert response.status_code == 302
    proposal = Decyzja.objects.get(author=author, proposed_parameters__isnull=False)
    assert proposal.znosi == str(old_decision.pk)
    assert 'czacie dołączonym do propozycji' in send_notification.call_args.kwargs['email_body']


@pytest.mark.django_db(transaction=True)
def test_edit_parameters_snapshots_values_and_preserves_logo_without_upload(sample_users, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    decision = _parameter_decision_with_logo(author)
    original_logo_name = decision.proposed_brand_mark_light.name
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/parameters/propose/{decision.pk}/', _edit_parameters_post_data(decision))

    assert response.status_code == 302
    decision.refresh_from_db()
    version = DecyzjaWersja.objects.get(decyzja=decision, version_number=1)
    assert version.proposed_parameters == {'acceptance': 10}
    assert version.proposed_brand_mark_light
    assert version.proposed_brand_mark_light.name != original_logo_name
    assert version.proposed_brand_mark_light.storage.exists(version.proposed_brand_mark_light.name)
    assert decision.proposed_parameters['acceptance'] == 11
    assert decision.proposed_brand_mark_light.name == original_logo_name
    assert decision.proposed_brand_mark_light.storage.exists(original_logo_name)


@pytest.mark.django_db(transaction=True)
def test_edit_parameters_replaces_logo_and_keeps_old_file_in_version(sample_users, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    decision = _parameter_decision_with_logo(author)
    original_logo_name = decision.proposed_brand_mark_light.name
    data = _edit_parameters_post_data(decision, brand_mark_light=_image_upload('replacement.png', 'PNG'))
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/parameters/propose/{decision.pk}/', data)

    assert response.status_code == 302
    decision.refresh_from_db()
    version = DecyzjaWersja.objects.get(decyzja=decision, version_number=1)
    assert version.proposed_brand_mark_light.storage.exists(version.proposed_brand_mark_light.name)
    assert version.proposed_brand_mark_light.name != original_logo_name
    assert decision.proposed_brand_mark_light
    assert decision.proposed_brand_mark_light.name != original_logo_name
    assert decision.proposed_brand_mark_light.storage.exists(decision.proposed_brand_mark_light.name)
    assert not decision.proposed_brand_mark_light.storage.exists(original_logo_name)


@pytest.mark.django_db(transaction=True)
def test_edit_parameters_removes_logo_and_keeps_old_file_in_version(sample_users, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    decision = _parameter_decision_with_logo(author)
    original_logo_name = decision.proposed_brand_mark_light.name
    client = Client()
    client.force_login(author)
    form_response = client.get(f'/glosowania/parameters/propose/{decision.pk}/')
    assert form_response.status_code == 200
    assert 'name="remove_brand_mark_light"' in form_response.content.decode()

    response = client.post(f'/glosowania/parameters/propose/{decision.pk}/', _edit_parameters_post_data(decision, remove_brand_mark_light='on'))

    assert response.status_code == 302
    decision.refresh_from_db()
    version = DecyzjaWersja.objects.get(decyzja=decision, version_number=1)
    assert not decision.proposed_brand_mark_light
    assert version.proposed_brand_mark_light.storage.exists(version.proposed_brand_mark_light.name)
    assert version.proposed_brand_mark_light.name != original_logo_name
    assert not version.proposed_brand_mark_light.storage.exists(original_logo_name)


@pytest.mark.django_db(transaction=True)
def test_edit_parameters_rejects_upload_and_remove_together(sample_users, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    decision = _parameter_decision_with_logo(author)
    original_logo_name = decision.proposed_brand_mark_light.name
    data = _edit_parameters_post_data(decision, brand_mark_light=_image_upload('replacement.png', 'PNG'), remove_brand_mark_light='on')
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/parameters/propose/{decision.pk}/', data)

    assert response.status_code == 200
    assert 'remove_brand_mark_light' in response.context['form'].errors
    assert not DecyzjaWersja.objects.filter(decyzja=decision).exists()
    decision.refresh_from_db()
    assert decision.proposed_brand_mark_light.name == original_logo_name
    assert decision.proposed_brand_mark_light.storage.exists(original_logo_name)


@pytest.mark.django_db(transaction=True)
def test_edit_parameters_rolls_back_snapshot_and_uploaded_files_on_save_failure(sample_users, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    decision = _parameter_decision_with_logo(author)
    original_logo_name = decision.proposed_brand_mark_light.name
    data = _edit_parameters_post_data(decision, brand_mark_light=_image_upload('replacement.png', 'PNG'))
    client = Client()
    client.force_login(author)
    original_save = Decyzja.save

    def save_then_fail(instance, *args, **kwargs):
        original_save(instance, *args, **kwargs)
        raise RuntimeError('simulated persistence failure')

    with patch.object(Decyzja, 'save', save_then_fail), pytest.raises(RuntimeError, match='simulated persistence failure'):
        client.post(f'/glosowania/parameters/propose/{decision.pk}/', data)

    decision.refresh_from_db()
    assert decision.proposed_parameters == {'acceptance': 10}
    assert decision.proposed_brand_mark_light.name == original_logo_name
    assert decision.proposed_brand_mark_light.storage.exists(original_logo_name)
    assert not DecyzjaWersja.objects.filter(decyzja=decision).exists()
    stored_pngs = {path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob('*.png')}
    assert stored_pngs == {original_logo_name}


@pytest.mark.django_db
def test_parameters_propose_saves_uploaded_logo(sample_users, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    form = ParametersProposalForm()
    data = _parameters_proposal_data(form, 'Upload a logo')
    data['brand_mark_light'] = _image_upload('logo.png', 'PNG')
    client = Client()
    client.force_login(author)

    with patch('glosowania.views.parameters._safe_send_vote_state_changed'):
        response = client.post('/glosowania/parameters/propose/', data)

    assert response.status_code == 302
    assert response.url == '/glosowania/proposition/'
    decision = Decyzja.objects.get(author=author)
    assert decision.proposed_brand_mark_light
    assert decision.proposed_brand_mark_light.storage.exists(decision.proposed_brand_mark_light.name)


@pytest.mark.django_db
def test_parameters_propose_saves_both_logo_variants(sample_users, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    form = ParametersProposalForm()
    data = _parameters_proposal_data(form, 'Upload both logo variants')
    data['brand_mark_light'] = _image_upload('logo-light.png', 'PNG')
    data['brand_mark_dark'] = _image_upload('logo-dark.png', 'PNG')
    client = Client()
    client.force_login(author)

    with patch('glosowania.views.parameters._safe_send_vote_state_changed'):
        response = client.post('/glosowania/parameters/propose/', data)

    assert response.status_code == 302
    decision = Decyzja.objects.get(author=author)
    assert decision.proposed_brand_mark_light and decision.proposed_brand_mark_light.storage.exists(decision.proposed_brand_mark_light.name)
    assert decision.proposed_brand_mark_dark and decision.proposed_brand_mark_dark.storage.exists(decision.proposed_brand_mark_dark.name)
    # warianty zapisywane są pod rozróżnialnymi nazwami
    assert decision.proposed_brand_mark_light.name != decision.proposed_brand_mark_dark.name


@pytest.mark.django_db
def test_parameters_propose_dark_variant_only_is_a_valid_change(sample_users, settings, tmp_path):
    """Sam upload wariantu dark (bez zmian parametrów liczbowych) wystarczy do utworzenia referendum."""
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    form = ParametersProposalForm()
    data = _parameters_proposal_data(form, 'Only a dark logo variant')
    data['brand_mark_dark'] = _image_upload('logo-dark.png', 'PNG')
    client = Client()
    client.force_login(author)

    with patch('glosowania.views.parameters._safe_send_vote_state_changed'):
        response = client.post('/glosowania/parameters/propose/', data)

    assert response.status_code == 302
    decision = Decyzja.objects.get(author=author)
    assert decision.proposed_brand_mark_dark
    assert not decision.proposed_brand_mark_light


@pytest.mark.django_db(transaction=True)
def test_edit_parameters_replaces_only_dark_variant_and_keeps_light(sample_users, settings, tmp_path):
    """Warianty są niezależne: podmiana dark nie rusza istniejącego light, migawka zachowuje oba."""
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    decision = _parameter_decision_with_logo(author)
    decision.proposed_brand_mark_dark.save('old-dark.png', _image_upload('old-dark.png', 'PNG'), save=True)
    original_light_name = decision.proposed_brand_mark_light.name
    original_dark_name = decision.proposed_brand_mark_dark.name
    data = _edit_parameters_post_data(decision, brand_mark_dark=_image_upload('replacement-dark.png', 'PNG'))
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/parameters/propose/{decision.pk}/', data)

    assert response.status_code == 302
    decision.refresh_from_db()
    version = DecyzjaWersja.objects.get(decyzja=decision, version_number=1)
    assert version.proposed_brand_mark_light and version.proposed_brand_mark_light.storage.exists(version.proposed_brand_mark_light.name)
    assert version.proposed_brand_mark_dark and version.proposed_brand_mark_dark.storage.exists(version.proposed_brand_mark_dark.name)
    assert decision.proposed_brand_mark_light.name == original_light_name
    assert decision.proposed_brand_mark_dark.name != original_dark_name
    assert decision.proposed_brand_mark_dark.storage.exists(decision.proposed_brand_mark_dark.name)
    assert not decision.proposed_brand_mark_dark.storage.exists(original_dark_name)


@pytest.mark.django_db
def test_details_page_shows_both_proposed_logo_variants(sample_users, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    decision = _parameter_decision_with_logo(author)
    decision.proposed_brand_mark_dark.save('dark.png', _image_upload('dark.png', 'PNG'), save=True)
    client = Client()
    client.force_login(author)

    response = client.get(f'/glosowania/details/{decision.pk}/')

    assert response.status_code == 200
    content = response.content.decode()
    assert 'proposedBrandMarkLightModal' in content
    assert 'proposedBrandMarkDarkModal' in content
    assert decision.proposed_brand_mark_light.url in content
    assert decision.proposed_brand_mark_dark.url in content


@pytest.mark.django_db
def test_parameters_propose_rerenders_invalid_uploaded_logo(sample_users, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    author = sample_users[0]
    form = ParametersProposalForm()
    data = _parameters_proposal_data(form, 'Upload an invalid logo')
    data['brand_mark_light'] = SimpleUploadedFile('logo.png', b'invalid image content', content_type='image/png')
    client = Client()
    client.force_login(author)

    response = client.post('/glosowania/parameters/propose/', data)

    assert response.status_code == 200
    assert 'brand_mark_light' in response.context['form'].errors
    assert not Decyzja.objects.filter(author=author).exists()


@pytest.mark.django_db
def test_edit_parameters_invalid_post_rerenders_errors(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Parameter proposal', status=Decyzja.Status.PROPOSITION, author=author, proposed_parameters={'acceptance': 10})
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/parameters/propose/{decision.pk}/', {})

    assert response.status_code == 200
    assert response.context['form'].errors
    assert not DecyzjaWersja.objects.filter(decyzja=decision).exists()


@pytest.mark.django_db
def test_edit_parameters_requires_author_and_login(sample_users):
    author, other = sample_users[:2]
    decision = Decyzja.objects.create(title='Protected parameter proposal', status=Decyzja.Status.PROPOSITION, author=author, proposed_parameters={'acceptance': 10})
    url = f'/glosowania/parameters/propose/{decision.pk}/'
    anonymous_client = Client()

    assert anonymous_client.get(url).status_code == 302
    assert anonymous_client.post(url, {}).status_code == 302

    other_client = Client()
    other_client.force_login(other)
    response = other_client.get(url)
    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    response = other_client.post(url, {})
    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'

    decision.refresh_from_db()
    assert decision.proposed_parameters == {'acceptance': 10}
    assert not DecyzjaWersja.objects.filter(decyzja=decision).exists()


@pytest.mark.django_db
def test_edit_parameters_rejects_author_after_proposition(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Closed parameters', status=Decyzja.Status.REFERENDUM, author=author, proposed_parameters={'acceptance': 10})
    client = Client()
    client.force_login(author)
    url = f'/glosowania/parameters/propose/{decision.pk}/'

    response = client.get(url)
    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    response = client.post(url, {})
    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    decision.refresh_from_db()
    assert decision.proposed_parameters == {'acceptance': 10}
    assert not DecyzjaWersja.objects.filter(decyzja=decision).exists()


@pytest.mark.django_db
def test_edit_parameters_form_uses_responsive_actions(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Parameter proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author, proposed_parameters={'acceptance': 10})
    client = Client()
    client.force_login(author)

    response = client.get(f'/glosowania/parameters/propose/{decision.pk}/')

    assert response.status_code == 200
    content = response.content.decode()
    assert 'tw-flex tw-flex-wrap tw-gap-2' in content
    form_actions = content.split('<div class="tw-flex tw-flex-wrap tw-gap-2">', 1)[1].split('</div>', 1)[0]
    assert 'tw-btn tw-btn-primary tw-btn-sm' not in form_actions
    assert 'name="znosi"' in content
    assert content.index('name="znosi"') < content.index('name="uzasadnienie"')
    assert '/glosowania/parameters/' in content


@pytest.mark.django_db
def test_edit_argument_uses_responsive_actions(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Argument proposal', tresc='Text', status=Decyzja.Status.DISCUSSION, author=author)
    argument = Argument.objects.create(decyzja=decision, author=author, argument_type='FOR', content='Argument text')
    client = Client()
    client.force_login(author)

    response = client.get(f'/glosowania/details/{decision.pk}/', follow=True)

    assert response.status_code == 200
    content = response.content.decode()
    assert f'id="editArgumentForm{argument.pk}"' in content
    assert f'data-tw-toggle="collapse" data-tw-target="#editArgumentForm{argument.pk}"' in content
    assert f'action="/glosowania/argument/{argument.pk}/edit/"' in content
    assert f'name="argument_type" value="{argument.argument_type}"' in content
    assert f'id="argumentType{argument.pk}"' not in content
    assert f'data-tw-target="#deleteArgumentModal{argument.pk}"' in content
    assert 'Argument text' in content

    card_content_start = content.index('class="tw-arg-card-content"')
    display_start = content.index('class="tw-arg-content-display"', card_content_start)
    form_start = content.index(f'id="editArgumentForm{argument.pk}"', display_start)
    footer_start = content.index('class="tw-arg-card-footer"', form_start)
    assert card_content_start < display_start < form_start < footer_start


@pytest.mark.django_db
def test_arguments_are_displayed_oldest_first(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Argument ordering', tresc='Text', status=Decyzja.Status.DISCUSSION, author=author)
    arguments = {
        'for_new': Argument.objects.create(decyzja=decision, author=author, argument_type='FOR', content='FOR newer'),
        'against_old': Argument.objects.create(decyzja=decision, author=author, argument_type='AGAINST', content='AGAINST older and longer'),
        'for_old': Argument.objects.create(decyzja=decision, author=author, argument_type='FOR', content='FOR older and longer'),
        'against_new': Argument.objects.create(decyzja=decision, author=author, argument_type='AGAINST', content='AGAINST newer'),
    }
    oldest = timezone.now()
    for name, timestamp in (('for_old', oldest), ('against_old', oldest), ('for_new', oldest + timedelta(seconds=1)), ('against_new', oldest + timedelta(seconds=1))):
        Argument.objects.filter(pk=arguments[name].pk).update(created_at=timestamp)

    client = Client()
    client.force_login(author)
    response = client.get(f'/glosowania/details/{decision.pk}/')

    assert response.status_code == 200
    content = response.content.decode()
    assert content.index('FOR older and longer') < content.index('FOR newer')
    assert content.index('AGAINST older and longer') < content.index('AGAINST newer')


@pytest.mark.django_db
def test_arguments_added_after_approval_are_separated(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Approved decision', tresc='Text', status=Decyzja.Status.APPROVED, author=author)
    approval_time = timezone.now() - timedelta(days=1)
    Decyzja.objects.filter(pk=decision.pk).update(data_ostatniej_modyfikacji=approval_time)

    for argument_type, label in (('FOR', 'FOR'), ('AGAINST', 'AGAINST')):
        older = Argument.objects.create(decyzja=decision, author=author, argument_type=argument_type, content=f'{label} before approval')
        newer = Argument.objects.create(decyzja=decision, author=author, argument_type=argument_type, content=f'{label} after approval')
        Argument.objects.filter(pk=older.pk).update(created_at=approval_time - timedelta(minutes=1))
        Argument.objects.filter(pk=newer.pk).update(created_at=approval_time + timedelta(minutes=1))

    client = Client()
    client.force_login(author)
    response = client.get(f'/glosowania/details/{decision.pk}/')

    assert response.status_code == 200
    content = response.content.decode()
    assert content.count('class="tw-arg-approval-divider"') == 2
    assert content.index('FOR before approval') < content.index('class="tw-arg-approval-divider"') < content.index('FOR after approval')
    second_divider = content.index('class="tw-arg-approval-divider"', content.index('class="tw-arg-approval-divider"') + 1)
    assert content.index('AGAINST before approval') < second_divider < content.index('AGAINST after approval')


@pytest.mark.django_db
def test_add_argument_notifies_referendum_chat_once(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Argument proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    decision.status = Decyzja.Status.DISCUSSION
    decision.save(update_fields=['status'])
    client = Client()
    client.force_login(author)

    with patch('chat.signals.chat_message_requested.send') as send_message, patch('core.signals.vote_argument_added.send') as send_vote_notification:
        response = client.post(f'/glosowania/details/{decision.pk}/add-argument/', {'argument_type': 'FOR', 'content': 'Argument text'})

    assert response.status_code == 302
    assert Argument.objects.filter(decyzja=decision, content='Argument text').exists()
    send_vote_notification.assert_called_once()
    assert send_vote_notification.call_args.kwargs['argument'].content == 'Argument text'
    send_message.assert_called_once()
    call_kwargs = send_message.call_args.kwargs
    assert call_kwargs['sender'] is Argument
    assert call_kwargs['room_id'] == decision.chat_room_id
    assert call_kwargs['from_user'] is None
    assert call_kwargs['anonymous'] is False
    assert call_kwargs['notify_members'] is False
    assert call_kwargs['message_text'].startswith(f"{_('A new argument was added to this referendum:')} <a href='")
    assert call_kwargs['message_text'].endswith('>Referendum</a>')


@pytest.mark.django_db(transaction=True)
def test_add_argument_persists_system_message_in_referendum_chat(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Argument proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    decision.status = Decyzja.Status.DISCUSSION
    decision.save(update_fields=['status'])
    initial_message_count = decision.chat_room.messages.count()
    client = Client()
    client.force_login(author)

    with patch('chat.notifications.ChatNotificationService.dispatch_message', new_callable=AsyncMock) as dispatch_message, patch('core.signals.vote_argument_added.send'):
        response = client.post(f'/glosowania/details/{decision.pk}/add-argument/', {'argument_type': 'FOR', 'content': 'Argument text'})

    assert response.status_code == 302
    assert dispatch_message.call_args.kwargs['notify_members'] is False
    assert decision.chat_room.messages.count() == initial_message_count + 1
    chat_message = Message.objects.filter(room=decision.chat_room).latest('pk')
    assert chat_message.sender is None
    assert chat_message.anonymous is False
    assert chat_message.text.startswith(f'{_("A new argument was added to this referendum:")} <a href="')
    assert f'/glosowania/details/{decision.pk}' in chat_message.text
    assert chat_message.text.endswith(f">{_('Referendum')}</a>")


@pytest.mark.django_db
def test_add_argument_is_blocked_until_discussion(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Argument proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    client = Client()
    client.force_login(author)

    with patch('core.signals.vote_argument_added.send') as send_notification:
        response = client.post(f'/glosowania/details/{decision.pk}/add-argument/', {'argument_type': 'FOR', 'content': 'Too early'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    assert not Argument.objects.filter(decyzja=decision).exists()
    send_notification.assert_not_called()

    details = client.get(f'/glosowania/details/{decision.pk}/')
    content = details.content.decode()
    assert 'form-for' not in content
    assert 'form-against' not in content
    assert 'tw-args-grid' not in content


@pytest.mark.django_db
@pytest.mark.parametrize('status', [Decyzja.Status.DISCUSSION, Decyzja.Status.REFERENDUM, Decyzja.Status.REJECTED, Decyzja.Status.APPROVED])
def test_add_argument_forms_are_available_for_non_proposition_statuses(sample_users, status):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Argument proposal', tresc='Text', status=status, author=author)
    client = Client()
    client.force_login(author)

    response = client.get(f'/glosowania/details/{decision.pk}/')

    assert response.status_code == 200
    content = response.content.decode()
    assert 'tw-args-grid' in content
    assert 'form-for' in content
    assert 'form-against' in content


@pytest.mark.django_db
@pytest.mark.parametrize('status', [Decyzja.Status.DISCUSSION, Decyzja.Status.REFERENDUM, Decyzja.Status.REJECTED, Decyzja.Status.APPROVED])
def test_add_argument_is_allowed_for_non_proposition_statuses(sample_users, status):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Completed proposal', tresc='Text', status=status, author=author)
    client = Client()
    client.force_login(author)

    with patch('core.signals.vote_argument_added.send'):
        response = client.post(f'/glosowania/details/{decision.pk}/add-argument/', {'argument_type': 'FOR', 'content': 'After voting'})

    assert response.status_code == 302
    assert Argument.objects.filter(decyzja=decision, content='After voting').exists()


@pytest.mark.django_db
def test_edit_argument_does_not_notify_referendum_chat(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Argument proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    argument = Argument.objects.create(decyzja=decision, author=author, argument_type='FOR', content='Old argument')
    client = Client()
    client.force_login(author)

    with patch('chat.signals.chat_message_requested.send') as send_message:
        response = client.post(f'/glosowania/argument/{argument.pk}/edit/', {'argument_type': 'AGAINST', 'content': 'Updated argument'})

    assert response.status_code == 302
    send_message.assert_not_called()


@pytest.mark.django_db
def test_edit_argument_updates_content(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Argument proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    argument = Argument.objects.create(decyzja=decision, author=author, argument_type='FOR', content='Old argument')
    client = Client()
    client.force_login(author)

    response = client.post(f'/glosowania/argument/{argument.pk}/edit/', {'argument_type': 'AGAINST', 'content': 'Updated argument'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    argument.refresh_from_db()
    assert argument.content == 'Updated argument'
    assert argument.argument_type == 'AGAINST'


@pytest.mark.django_db
def test_edit_argument_invalid_post_redirects_with_error_message(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Argument proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    argument = Argument.objects.create(decyzja=decision, author=author, argument_type='FOR', content='Old argument')
    client = Client()
    client.force_login(author)

    with patch('glosowania.forms.ArgumentForm.is_valid', return_value=False), patch('django.contrib.messages.error') as error_message:
        response = client.post(f'/glosowania/argument/{argument.pk}/edit/', {'argument_type': 'FOR', 'content': 'Updated argument'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    error_message.assert_called_once()
    argument.refresh_from_db()
    assert argument.content == 'Old argument'


@pytest.mark.django_db
def test_edit_argument_requires_author_and_login(sample_users):
    author, other = sample_users[:2]
    decision = Decyzja.objects.create(title='Argument proposal', tresc='Text', status=Decyzja.Status.PROPOSITION, author=author)
    argument = Argument.objects.create(decyzja=decision, author=author, argument_type='FOR', content='Original argument')
    url = f'/glosowania/argument/{argument.pk}/edit/'
    anonymous_client = Client()

    assert anonymous_client.get(url).status_code == 302
    assert anonymous_client.post(url, {'argument_type': 'AGAINST', 'content': 'Anonymous edit'}).status_code == 302

    author_client = Client()
    author_client.force_login(author)
    assert author_client.get(url).url == f'/glosowania/details/{decision.pk}/'

    other_client = Client()
    other_client.force_login(other)
    assert other_client.get(url).url == f'/glosowania/details/{decision.pk}/'
    response = other_client.post(url, {'argument_type': 'AGAINST', 'content': 'Unauthorized edit'})
    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'

    argument.refresh_from_db()
    assert argument.content == 'Original argument'
    assert argument.argument_type == 'FOR'


@pytest.mark.django_db
def test_edit_argument_is_blocked_after_voting_ends(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Closed referendum', tresc='Text', status=Decyzja.Status.APPROVED, author=author)
    argument = Argument.objects.create(decyzja=decision, author=author, argument_type='FOR', content='Original argument')
    client = Client()
    client.force_login(author)
    url = f'/glosowania/argument/{argument.pk}/edit/'

    assert client.get(url).status_code == 302
    response = client.post(url, {'argument_type': 'AGAINST', 'content': 'Changed after vote'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decision.pk}/'
    argument.refresh_from_db()
    assert argument.content == 'Original argument'
    assert argument.argument_type == 'FOR'


@pytest.mark.django_db
def test_details_view_retries_on_database_lock(sample_users):
    """Test that details view retries on database lock error."""
    from django.shortcuts import get_object_or_404 as original_get_object_or_404
    from django.test import RequestFactory

    from glosowania.views import details

    author = sample_users[0]
    decyzja = Decyzja.objects.create(title='Test Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.PROPOSITION)

    factory = RequestFactory()
    request = factory.get(f'/glosowania/details/{decyzja.pk}/')
    request.user = author

    # Mock get_object_or_404 to raise OperationalError on first call, succeed on second
    call_count = [0]

    def mock_get_object_or_404(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            raise OperationalError('database is locked')
        return original_get_object_or_404(*args, **kwargs)

    with patch('glosowania.views.details.get_object_or_404', side_effect=mock_get_object_or_404):
        response = details(request, decyzja.pk)

    # Should have retried and succeeded
    assert response.status_code == 200
    assert call_count[0] == 2  # First call failed, second succeeded


@pytest.mark.django_db
def test_voting_retries_when_database_is_locked(sample_users):
    """A transient SQLite lock must not turn a valid vote into a 500."""
    author = sample_users[0]
    voter = sample_users[1]
    decyzja = Decyzja.objects.create(title='Referendum Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.REFERENDUM)
    client = Client()
    client.force_login(voter)

    original_save = KtoJuzGlosowal.save
    save_calls = [0]

    def save_with_transient_lock(instance, *args, **kwargs):
        save_calls[0] += 1
        if save_calls[0] == 1:
            raise OperationalError('database is locked')
        return original_save(instance, *args, **kwargs)

    with patch.object(KtoJuzGlosowal, 'save', save_with_transient_lock), patch('glosowania.views.voting.push_pending_vote') as mock_push:
        response = client.post(f'/glosowania/details/{decyzja.pk}/', {'tak': '1'})

    assert response.status_code == 302
    assert save_calls[0] == 2
    assert KtoJuzGlosowal.objects.filter(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter).count() == 1
    mock_push.assert_called_once()


@pytest.mark.django_db
def test_voting_retries_with_exponential_delays(sample_users):
    author = sample_users[0]
    voter = sample_users[1]
    decyzja = Decyzja.objects.create(title='Referendum Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.REFERENDUM)
    client = Client()
    client.force_login(voter)
    original_save = KtoJuzGlosowal.save
    save_calls = [0]

    def save_with_two_locks(instance, *args, **kwargs):
        save_calls[0] += 1
        if save_calls[0] < 3:
            raise OperationalError('database is locked')
        return original_save(instance, *args, **kwargs)

    with patch.object(KtoJuzGlosowal, 'save', save_with_two_locks), patch('time.sleep') as sleep, patch('glosowania.views.voting.push_pending_vote'):
        response = client.post(f'/glosowania/details/{decyzja.pk}/', {'tak': '1'})

    assert response.status_code == 302
    assert sleep.call_args_list == [call(0.9), call(1.8)]
    assert save_calls[0] == 3


@pytest.mark.django_db
def test_voting_lock_timeout_redirects_without_marking_user(sample_users):
    author = sample_users[0]
    voter = sample_users[1]
    decyzja = Decyzja.objects.create(title='Referendum Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.REFERENDUM)
    client = Client()
    client.force_login(voter)

    with patch.object(KtoJuzGlosowal, 'save', side_effect=OperationalError('database is locked')), patch('time.sleep'), patch('glosowania.views.voting.push_pending_vote') as mock_push:
        response = client.post(f'/glosowania/details/{decyzja.pk}/', {'nie': '1'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decyzja.pk}/'
    assert not KtoJuzGlosowal.objects.filter(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter).exists()
    mock_push.assert_not_called()


@pytest.mark.django_db
def test_voting_is_rejected_after_referendum_deadline(sample_users):
    author = sample_users[0]
    voter = sample_users[1]
    decyzja = Decyzja.objects.create(
        title='Expired referendum',
        tresc='Test law text',
        kara='Test penalty',
        author=author,
        status=Decyzja.Status.REFERENDUM,
        data_referendum_start=timezone.localdate() - timedelta(days=4),
        data_referendum_stop=timezone.localdate() - timedelta(days=1),
    )
    client = Client()
    client.force_login(voter)

    with patch('glosowania.views.voting.push_pending_vote') as push_vote:
        response = client.post(f'/glosowania/details/{decyzja.pk}/', {'tak': '1'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decyzja.pk}/'
    assert not KtoJuzGlosowal.objects.filter(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter).exists()
    push_vote.assert_not_called()


@pytest.mark.django_db
def test_details_view_with_chat_room(sample_users):
    """Test that details view loads correctly with chat room."""
    from django.test import Client

    author = sample_users[0]
    client = Client()
    client.force_login(author)

    decyzja = Decyzja.objects.create(title='Test Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.PROPOSITION)

    # Add some arguments
    Argument.objects.create(decyzja=decyzja, author=author, argument_type='FOR', content='Test argument for')
    Argument.objects.create(decyzja=decyzja, author=sample_users[1], argument_type='AGAINST', content='Test argument against')

    response = client.get(f'/glosowania/details/{decyzja.pk}/')

    assert response.status_code == 200
    assert b'Test Bill' in response.content


@pytest.mark.django_db
def test_voting_does_not_write_vote_code_directly(sample_users):
    """Casting a vote must not create a VoteCode row (or bump za/przeciw) right
    away - doing so in the same request/transaction as the KtoJuzGlosowal row
    is exactly the correlation that lets anyone with DB access deanonymize
    votes. The vote content should only be queued (glosowania.vote_buffer),
    to be revealed later, shuffled, once the referendum closes."""
    author = sample_users[0]
    voter = sample_users[1]
    decyzja = Decyzja.objects.create(title='Referendum Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.REFERENDUM)

    client = Client()
    client.force_login(voter)

    with patch('glosowania.views.voting.push_pending_vote') as mock_push:
        response = client.post(f'/glosowania/details/{decyzja.pk}/', {'tak': '1'})

    assert response.status_code == 302
    assert KtoJuzGlosowal.objects.filter(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter).exists()
    assert VoteCode.objects.filter(project=decyzja).count() == 0

    mock_push.assert_called_once()
    called_decyzja_id, operation_id, called_code, called_vote = mock_push.call_args[0]
    assert called_decyzja_id == decyzja.id
    assert len(operation_id) == 32
    assert called_code
    assert called_vote is True

    decyzja.refresh_from_db()
    assert decyzja.za == 0
    assert decyzja.przeciw == 0


@pytest.mark.django_db
def test_voting_when_vote_storage_is_down_does_not_mark_user_as_voted(sample_users):
    """If vote storage (Redis) is unreachable while casting a vote, the whole
    transaction - including the KtoJuzGlosowal row - must roll back, so the
    user isn't marked as having voted for a vote that was never recorded.
    They should see a friendly error instead of a 500."""
    author = sample_users[0]
    voter = sample_users[1]
    decyzja = Decyzja.objects.create(title='Referendum Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.REFERENDUM)

    client = Client()
    client.force_login(voter)

    with patch('glosowania.views.voting.push_pending_vote', side_effect=redis.RedisError('boom')):
        response = client.post(f'/glosowania/details/{decyzja.pk}/', {'tak': '1'})

    assert response.status_code == 302
    assert not KtoJuzGlosowal.objects.filter(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter).exists()


@pytest.mark.django_db
def test_double_voting_is_still_blocked_without_writing_a_second_pending_vote(sample_users):
    """A second vote attempt must be rejected before it reaches the buffer."""
    author = sample_users[0]
    voter = sample_users[1]
    decyzja = Decyzja.objects.create(title='Referendum Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.REFERENDUM)
    KtoJuzGlosowal.objects.create(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter)

    client = Client()
    client.force_login(voter)

    with patch('glosowania.views.voting.push_pending_vote') as mock_push:
        response = client.post(f'/glosowania/details/{decyzja.pk}/', {'nie': '1'}, follow=True)

    mock_push.assert_not_called()
    assert KtoJuzGlosowal.objects.filter(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter).count() == 1
    message = next(message for message in response.context['messages'] if str(_('You have already voted in this referendum. Your second vote was not saved.')) == str(message))
    assert 'persist' in message.tags
    assert 'tw-toast-close' in response.content.decode()


@pytest.mark.django_db
def test_signing_rejected_when_not_proposition(sample_users):
    """Signing a motion must be rejected once it has left the PROPOSITION status."""
    author = sample_users[0]
    signer = sample_users[1]
    decyzja = Decyzja.objects.create(title='Ref Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.REFERENDUM)

    client = Client()
    client.force_login(signer)
    response = client.post(f'/glosowania/details/{decyzja.pk}/', {'sign': '1'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decyzja.pk}/'
    assert not ZebranePodpisy.objects.filter(projekt=decyzja, podpis_uzytkownika=signer).exists()


@pytest.mark.django_db
def test_signature_collection_date_tracks_the_required_threshold(sample_users):
    author, signer = sample_users[:2]
    parameters = SiteParameters.get()
    parameters.wymaganych_podpisow = 2
    parameters.save(update_fields=['wymaganych_podpisow'])
    decision = Decyzja.objects.create(title='Signature date', tresc='x', author=author)
    client = Client()
    collected_on = date(2026, 2, 10)

    with patch('django.utils.timezone.localdate', return_value=collected_on):
        client.force_login(author)
        client.post(f'/glosowania/details/{decision.pk}/', {'sign': '1'})
        decision.refresh_from_db()
        assert decision.ile_osob_podpisalo == 1
        assert decision.data_zebrania_wymaganej_liczby_podpisow is None

        client.force_login(signer)
        client.post(f'/glosowania/details/{decision.pk}/', {'sign': '1'})
        decision.refresh_from_db()
        assert decision.data_zebrania_wymaganej_liczby_podpisow == collected_on

        client.post(f'/glosowania/details/{decision.pk}/', {'withdraw': '1'})
        decision.refresh_from_db()
        assert decision.ile_osob_podpisalo == 1
        assert decision.data_zebrania_wymaganej_liczby_podpisow is None


@pytest.mark.django_db
def test_detail_meta_order_and_dates_match_each_status(sample_users):
    author = sample_users[0]
    client = Client()
    client.force_login(author)
    today = date(2026, 2, 10)
    cases = (
        (Decyzja.Status.PROPOSITION, ['Author', 'Created', 'Signatures', 'Discussion start', 'Status']),
        (Decyzja.Status.DISCUSSION, ['Author', 'Discussion start', 'Referendum', 'Status']),
        (Decyzja.Status.REFERENDUM, ['Author', 'Referendum', 'Status']),
        (Decyzja.Status.APPROVED, ['Author', 'Created', 'Approved', 'Status']),
        (Decyzja.Status.REJECTED, ['Author', 'Created', 'Referendum', 'Rejected', 'Status']),
    )

    for status, expected_labels in cases:
        decision = Decyzja.objects.create(
            title=f'Decision dates {status}',
            tresc='x',
            author=author,
            status=status,
            data_zebrania_wymaganej_liczby_podpisow=today,
            data_zebrania_podpisow=today + timedelta(days=1),
            data_referendum_start=today + timedelta(days=2),
            data_referendum_stop=today + timedelta(days=4),
            data_odrzucenia=today + timedelta(days=5),
        )
        ZebranePodpisy.objects.create(projekt=decision, podpis_uzytkownika=author)

        response = client.get(f'/glosowania/details/{decision.pk}/')

        assert _detail_meta_labels(response) == expected_labels
        content = response.content.decode()
        if status == Decyzja.Status.PROPOSITION:
            assert decision.earliest_discussion_date.strftime('%d.%m.%Y') in content
        elif status == Decyzja.Status.APPROVED:
            assert decision.data_referendum_stop.strftime('%d.%m.%Y') in content
        elif status == Decyzja.Status.REJECTED:
            assert decision.data_odrzucenia.strftime('%d.%m.%Y') in content


@pytest.mark.django_db
def test_proposal_freeze_period_explanation_is_not_displayed(sample_users):
    author = sample_users[0]
    decision = Decyzja.objects.create(title='Proposal freeze', tresc='x', author=author)
    client = Client()
    client.force_login(author)

    response = client.get(f'/glosowania/details/{decision.pk}/')
    content = response.content.decode()

    assert 'After the author signs a proposal' not in content
    assert 'Po podpisaniu propozycji przez autora' not in content


@pytest.mark.django_db
def test_withdrawing_rejected_when_not_proposition(sample_users):
    """Withdrawing a signature must be rejected once the motion has left the PROPOSITION status."""
    author = sample_users[0]
    signer = sample_users[1]
    decyzja = Decyzja.objects.create(title='Ref Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.PROPOSITION)
    ZebranePodpisy.objects.create(projekt=decyzja, podpis_uzytkownika=signer)
    decyzja.status = Decyzja.Status.DISCUSSION
    decyzja.save()

    client = Client()
    client.force_login(signer)
    response = client.post(f'/glosowania/details/{decyzja.pk}/', {'withdraw': '1'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decyzja.pk}/'
    assert ZebranePodpisy.objects.filter(projekt=decyzja, podpis_uzytkownika=signer).count() == 1


@pytest.mark.django_db
def test_voting_yes_rejected_when_not_referendum(sample_users):
    """Casting a Yes vote must be rejected when the motion is not in REFERENDUM status."""
    author = sample_users[0]
    voter = sample_users[1]
    decyzja = Decyzja.objects.create(title='Prop Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.PROPOSITION)

    client = Client()
    client.force_login(voter)

    with patch('glosowania.views.voting.push_pending_vote') as mock_push:
        response = client.post(f'/glosowania/details/{decyzja.pk}/', {'tak': '1'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decyzja.pk}/'
    assert not KtoJuzGlosowal.objects.filter(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter).exists()
    mock_push.assert_not_called()


@pytest.mark.django_db
def test_voting_no_rejected_when_not_referendum(sample_users):
    """Casting a No vote must be rejected when the motion is not in REFERENDUM status."""
    author = sample_users[0]
    voter = sample_users[1]
    decyzja = Decyzja.objects.create(title='Prop Bill', tresc='Test law text', kara='Test penalty', author=author, status=Decyzja.Status.DISCUSSION)

    client = Client()
    client.force_login(voter)

    with patch('glosowania.views.voting.push_pending_vote') as mock_push:
        response = client.post(f'/glosowania/details/{decyzja.pk}/', {'nie': '1'})

    assert response.status_code == 302
    assert response.url == f'/glosowania/details/{decyzja.pk}/'
    assert not KtoJuzGlosowal.objects.filter(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter).exists()
    mock_push.assert_not_called()


@pytest.mark.django_db
def test_add_proposal_creates_decyzja(sample_users):
    """Submitting the add form must create a new PROPOSITION and redirect."""
    author = sample_users[0]
    client = Client()
    client.force_login(author)

    with patch('glosowania.views.proposals._safe_send_vote_state_changed') as send_notification:
        response = client.post('/glosowania/nowy/', {'title': 'New proposal', 'tresc': 'Proposal law text', 'uzasadnienie': 'It is needed', 'kara': '', 'znosi': ''})

    assert response.status_code == 302
    assert response.url == '/glosowania/proposition/'

    decyzja = Decyzja.objects.latest('id')
    assert decyzja.title == 'New proposal'
    assert decyzja.tresc == 'Proposal law text'
    assert decyzja.status == Decyzja.Status.PROPOSITION
    assert decyzja.author == author
    assert decyzja.ile_osob_podpisalo == 0
    assert 'czacie dołączonym do propozycji' in send_notification.call_args.kwargs['email_body']


@pytest.mark.django_db
def test_add_proposal_invalid_form_shows_error_message(sample_users):
    """An invalid add form must re-render with an error message."""
    author = sample_users[0]
    client = Client()
    client.force_login(author)

    response = client.post('/glosowania/nowy/', {'title': '', 'tresc': '', 'uzasadnienie': ''})

    assert response.status_code == 200
    assert 'form' in response.context
    assert response.context['form'].errors
    assert Decyzja.objects.count() == 0

    content = response.content.decode()
    assert _('Please correct the errors below.') in content


@pytest.mark.django_db
def test_add_proposal_saves_even_when_notification_handler_fails(sample_users):
    """A failing vote_state_changed handler must not break the save/redirect."""
    author = sample_users[0]
    client = Client()
    client.force_login(author)

    with patch('core.signals.vote_state_changed.send', side_effect=RuntimeError('notification handler failed')):
        response = client.post('/glosowania/nowy/', {'title': 'Resilient proposal', 'tresc': 'Proposal law text', 'uzasadnienie': 'It is needed'})

    assert response.status_code == 302
    assert response.url == '/glosowania/proposition/'
    assert Decyzja.objects.filter(title='Resilient proposal').exists()


@pytest.mark.django_db
def test_status_lists_return_200_and_filter_by_status(sample_users):
    """Each status list returns only decyzjas with its own status."""
    author = sample_users[0]
    urls = {
        Decyzja.Status.PROPOSITION: '/glosowania/proposition/',
        Decyzja.Status.DISCUSSION: '/glosowania/discussion/',
        Decyzja.Status.REFERENDUM: '/glosowania/referendum/',
        Decyzja.Status.REJECTED: '/glosowania/rejected/',
        Decyzja.Status.APPROVED: '/glosowania/approved/',
    }
    for status in urls:
        d = Decyzja.objects.create(title=f'D{status}', tresc='x', author=author, status=status)
        ZebranePodpisy.objects.create(projekt=d, podpis_uzytkownika=author)

    client = Client()
    client.force_login(author)
    for status, url in urls.items():
        response = client.get(url)
        assert response.status_code == 200
        assert [v.status for v in response.context['votings']] == [status]


@pytest.mark.django_db
def test_status_lists_require_login():
    client = Client()
    for url in ('/glosowania/proposition/', '/glosowania/discussion/', '/glosowania/referendum/', '/glosowania/rejected/', '/glosowania/approved/'):
        assert client.get(url).status_code == 302


@pytest.mark.django_db
def test_discussion_and_referendum_require_author_signature(sample_users):
    """Discussion/referendum lists exclude proposals not signed by their author."""
    author, other = sample_users[0], sample_users[1]
    for status in (Decyzja.Status.DISCUSSION, Decyzja.Status.REFERENDUM):
        signed = Decyzja.objects.create(title=f'signed{status}', tresc='x', author=author, status=status)
        ZebranePodpisy.objects.create(projekt=signed, podpis_uzytkownika=author)
        unsigned = Decyzja.objects.create(title=f'unsigned{status}', tresc='x', author=author, status=status)
        ZebranePodpisy.objects.create(projekt=unsigned, podpis_uzytkownika=other)  # signed, but not by author

    client = Client()
    client.force_login(author)
    for url in ('/glosowania/discussion/', '/glosowania/referendum/'):
        titles = {v.title for v in client.get(url).context['votings']}
        assert len(titles) == 1
        assert next(iter(titles)).startswith('signed')


@pytest.mark.django_db
def test_rejected_and_approved_ignore_author_signature(sample_users):
    """rejected/approved lists show proposals regardless of author signature."""
    author, other = sample_users[0], sample_users[1]
    for status in (Decyzja.Status.REJECTED, Decyzja.Status.APPROVED):
        unsigned = Decyzja.objects.create(title=f'unsigned{status}', tresc='x', author=author, status=status)
        ZebranePodpisy.objects.create(projekt=unsigned, podpis_uzytkownika=other)

    client = Client()
    client.force_login(author)
    for url in ('/glosowania/rejected/', '/glosowania/approved/'):
        assert len(client.get(url).context['votings']) == 1


@pytest.mark.django_db
def test_status_lists_show_stage_countdowns_and_completion_date(sample_users):
    author = sample_users[0]
    proposition = Decyzja.objects.create(title='Proposition date', tresc='x', author=author, status=Decyzja.Status.PROPOSITION)
    discussion = Decyzja.objects.create(title='Discussion date', tresc='x', author=author, status=Decyzja.Status.DISCUSSION, data_zebrania_podpisow=date(2026, 2, 2), data_referendum_start=date(2026, 2, 3))
    referendum = Decyzja.objects.create(title='Referendum dates', tresc='x', author=author, status=Decyzja.Status.REFERENDUM, data_referendum_start=date(2026, 2, 3), data_referendum_stop=date(2026, 2, 4))
    approved = Decyzja.objects.create(title='Approved date', tresc='x', author=author, status=Decyzja.Status.APPROVED)
    for decision in (discussion, referendum):
        ZebranePodpisy.objects.create(projekt=decision, podpis_uzytkownika=author)

    client = Client()
    client.force_login(author)
    proposition_response = client.get('/glosowania/proposition/')
    discussion_response = client.get('/glosowania/discussion/')
    referendum_response = client.get('/glosowania/referendum/')
    approved_response = client.get('/glosowania/approved/')

    assert proposition_response.context['votings'][0] == proposition
    assert proposition_response.context['votings'][0].countdown_end.date() == proposition.data_powstania + timedelta(days=SiteParameters.get().czas_na_zebranie_podpisow + 1)
    assert 'data-countdown' in proposition_response.content.decode()
    assert 'data-countdown-minutes' in discussion_response.content.decode()
    assert 'Starts in' not in discussion_response.content.decode()
    assert discussion_response.context['votings'][0].countdown_end.date() == date(2026, 2, 3)
    assert 'data-countdown-minutes' in referendum_response.content.decode()
    assert 'Ends in' not in referendum_response.content.decode()
    assert referendum_response.context['votings'][0].countdown_end.date() == date(2026, 2, 5)
    approved_date = timezone.localtime(approved.data_ostatniej_modyfikacji).strftime('%d.%m.%Y')
    assert approved_date in approved_response.content.decode()
    assert 'data-countdown' not in approved_response.content.decode()


@pytest.mark.django_db
def test_detail_navigation_follows_list_order_search_and_author_signature(sample_users):
    author, other = sample_users[0], sample_users[1]
    matching_old = Decyzja.objects.create(title='navigation-target old', tresc='x', author=author, status=Decyzja.Status.DISCUSSION)
    unsigned = Decyzja.objects.create(title='navigation-target unsigned', tresc='x', author=author, status=Decyzja.Status.DISCUSSION)
    noise = Decyzja.objects.create(title='other proposal', tresc='x', author=author, status=Decyzja.Status.DISCUSSION)
    matching_new = Decyzja.objects.create(title='navigation-target new', tresc='x', author=author, status=Decyzja.Status.DISCUSSION)
    for decision in (matching_old, matching_new, noise):
        ZebranePodpisy.objects.create(projekt=decision, podpis_uzytkownika=author)
    ZebranePodpisy.objects.create(projekt=unsigned, podpis_uzytkownika=other)

    client = Client()
    client.force_login(author)
    detail_url = reverse('glosowania:details', args=[matching_old.pk])
    response = client.get(detail_url, {'q': 'navigation-target'})

    assert response.context['previous_url'] == f"{reverse('glosowania:details', args=[matching_new.pk])}?q=navigation-target"
    assert response.context['next_url'] is None


@pytest.mark.django_db
def test_detail_navigation_follows_requested_ascending_order(sample_users):
    author = sample_users[0]
    older = Decyzja.objects.create(title='ordered older', tresc='x', author=author, status=Decyzja.Status.PROPOSITION)
    newer = Decyzja.objects.create(title='ordered newer', tresc='x', author=author, status=Decyzja.Status.PROPOSITION)

    client = Client()
    client.force_login(author)
    response = client.get(reverse('glosowania:details', args=[older.pk]), {'sort': 'date', 'order': 'asc'})

    assert response.context['previous_url'] is None
    assert response.context['next_url'] == f"{reverse('glosowania:details', args=[newer.pk])}?sort=date&order=asc"
