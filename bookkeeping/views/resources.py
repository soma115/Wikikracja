from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection
from django.db import transaction as db_transaction
from django.db.models import Count, Min, Q
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from obywatele.models import Uzytkownik
from resources.models import Entity
from resources.services import match_active_offers_for_needs, search_entities

from ..forms import ResourceEntityForm
from .base import BookkeepingListView


class ResourceListView(BookkeepingListView):
    model = Entity
    template_name = 'bookkeeping/resource_list.html'
    context_object_name = 'resource_listings'
    paginate_by = 24
    create_url_name = 'bookkeeping:resource_list'
    create_label = _('Add resource')

    def get_queryset(self):
        params = self.request.GET
        self.search_values = {
            'entity_type': params.get('entity_type', Entity.Type.RESOURCE),
            'q': (params.get('q') or '').strip(),
            'kind': params.get('kind', ''),
            'city': (params.get('city') or '').strip(),
            'voivodeship': (params.get('voivodeship') or '').strip(),
            'country': (params.get('country') or '').strip(),
            'status': params.get('status', 'active'),
            'assignment': params.get('assignment', 'all'),
        }
        if self.search_values['entity_type'] not in ('all', *Entity.Type.values):
            self.search_values['entity_type'] = Entity.Type.RESOURCE
        if self.search_values['status'] not in ('active', 'closed', 'all'):
            self.search_values['status'] = 'active'
        if self.search_values['assignment'] not in ('all', *Entity.AssignmentScope.values):
            self.search_values['assignment'] = 'all'

        queryset = search_entities(
            self.request.user,
            entity_type=self.search_values['entity_type'],
            query=self.search_values['q'],
            resource_kind=self.search_values['kind'],
            city=self.search_values['city'],
            voivodeship=self.search_values['voivodeship'],
            country=self.search_values['country'],
            status=self.search_values['status'],
            assignment=self.search_values['assignment'],
        )
        profile_id = (params.get('profile') or '').strip()
        if profile_id:
            try:
                profile_pk = int(profile_id) if profile_id.isascii() and profile_id.isdecimal() else 0
            except ValueError:
                profile_pk = 0
            max_pk = connection.ops.integer_field_range(Uzytkownik._meta.pk.get_internal_type())[1]
            queryset = queryset.filter(assigned_member_id=profile_pk) if 0 < profile_pk <= max_pk else queryset.none()
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        page_entities = context['resource_listings']
        resources = [entity for entity in page_entities if entity.entity_type == Entity.Type.RESOURCE]
        profile = self.request.user.uzytkownik
        _set_resource_management_urls(resources)
        for entity in resources:
            entity.can_manage = _can_manage_resource_entity(entity, self.request.user, profile)
        context['entity_results'] = page_entities
        context['resource_listings'] = resources
        totals = self.object_list.aggregate(
            offers=Count('pk', filter=Q(entity_type=Entity.Type.RESOURCE) & ~Q(resource_kind=Entity.ResourceKind.NEED)),
            needs=Count('pk', filter=Q(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.NEED)),
            financial_assets=Count('pk', filter=Q(entity_type=Entity.Type.FINANCIAL_ASSET)),
        )
        active_profiles = Uzytkownik.objects.filter(uid__is_active=True)
        context['offer_listings'] = [entity for entity in resources if entity.resource_kind != Entity.ResourceKind.NEED]
        context['need_listings'] = [entity for entity in resources if entity.resource_kind == Entity.ResourceKind.NEED]
        context['offer_count'] = totals['offers']
        context['need_count'] = totals['needs']
        context['financial_assets'] = [entity for entity in page_entities if entity.entity_type == Entity.Type.FINANCIAL_ASSET]
        context['financial_asset_count'] = totals['financial_assets']
        context['entity_types'] = [('all', _('All entity types')), (Entity.Type.FINANCIAL_ASSET, _('Financial asset')), (Entity.Type.RESOURCE, _('Resource'))]
        context['resource_kinds'] = Entity.ResourceKind.choices
        context['voivodeships'] = active_profiles.exclude(voivodeship__isnull=True).values_list('voivodeship__name', flat=True).distinct().order_by('voivodeship__name')
        context['status_choices'] = [('active', _('Active')), ('closed', _('Closed')), ('all', _('All statuses'))]
        context['assignment_choices'] = [
            ('all', _('All assignments')),
            (Entity.AssignmentScope.MEMBER, _('Assigned to a member')),
            (Entity.AssignmentScope.COMMUNITY, _('Shared community ownership')),
            (Entity.AssignmentScope.UNASSIGNED, _('Unassigned')),
        ]
        context['search_values'] = {**self.search_values, 'profile': self.request.GET.get('profile', '')}
        context.setdefault('resource_form', ResourceEntityForm(profile=profile))
        context.setdefault('resource_form_action', reverse('bookkeeping:resource_create'))
        context.setdefault('open_resource_modal', self.request.GET.get('add_resource') == '1')
        context['matching_needs'] = match_active_offers_for_needs(self.request.user, profile)
        context['cta_url'] = ''
        context['cta_button'] = 'resourceAddButton'
        context['cta_modal_id'] = 'resource-form'
        context['cta_label'] = self.create_label
        context['cta_icon'] = 'plus'

        query = self.search_values['q']
        kind = self.search_values['kind']
        city = self.search_values['city']
        voivodeship = self.search_values['voivodeship']
        if (
            self.search_values['entity_type'] == Entity.Type.RESOURCE
            and self.search_values['status'] == 'active'
            and self.search_values['assignment'] == 'all'
            and (city or voivodeship)
            and not query
            and kind not in Entity.ResourceKind.values
            and not self.request.GET.get('profile')
        ):
            location_profiles = active_profiles.select_related('uid', 'voivodeship')
            if city:
                location_profiles = location_profiles.filter(Q(locality__name__icontains=city) | Q(city_legacy__icontains=city))
            if voivodeship:
                location_profiles = location_profiles.filter(voivodeship__name__iexact=voivodeship)
            context['location_profiles'] = location_profiles.order_by('uid__last_name', 'uid__first_name')
        else:
            context['location_profiles'] = []
        return context


def _can_manage_resource_entity(entity, user, profile):
    return entity.author_id == user.pk or entity.assigned_member_id == profile.pk or (entity.is_community_owned and user.is_active)


def _managed_resource_entity(request, pk):
    profile = request.user.uzytkownik
    entity = get_object_or_404(Entity, pk=pk, entity_type=Entity.Type.RESOURCE)
    if not _can_manage_resource_entity(entity, request.user, profile):
        raise Http404
    return entity, profile


def _can_assign_resource_entity(entity, user, profile):
    return entity.author_id == user.pk or (entity.author_id is None and entity.assigned_member_id == profile.pk) or (entity.is_community_owned and user.is_active)


def _set_resource_management_urls(entities):
    route_names = ('bookkeeping:resource_entity_update', 'bookkeeping:resource_entity_delete', 'bookkeeping:resource_entity_toggle_closed')
    for entity in entities:
        entity.edit_url, entity.delete_url, entity.toggle_closed_url = (reverse(route_name, kwargs={'pk': entity.pk}) for route_name in route_names)


def _render_resource_list(request, **context):
    view = ResourceListView(extra_context=context)
    view.setup(request)
    view.object_list = view.get_queryset()
    return render(request, view.template_name, view.get_context_data())


def _save_resource_entity(entity, form, user, *, create=False):
    entity.entity_type = Entity.Type.RESOURCE
    entity.name = form.cleaned_data['name']
    entity.description = form.cleaned_data['description']
    entity.resource_kind = form.cleaned_data['kind']
    entity.country = form.cleaned_data['country']
    entity.locality = form.cleaned_data['locality']
    # A successful save means the location was deliberately resolved.
    entity.city_legacy = ''
    entity.street = form.cleaned_data['street']
    entity.house_number = form.cleaned_data['house_number']
    entity.apartment_number = form.cleaned_data['apartment_number']
    if create:
        entity.author = user
    if form.can_assign:
        if form.cleaned_data['assignment_scope'] == Entity.AssignmentScope.COMMUNITY:
            entity.is_community_owned = True
            entity.assigned_member = None
        else:
            entity.is_community_owned = False
            entity.assigned_member = form.cleaned_data['assigned_member']
    if create:
        entity.full_clean()
    entity.save()
    return entity


def _render_resource_update(request, entity, profile, *, form_action):
    can_assign = _can_assign_resource_entity(entity, request.user, profile)
    form = ResourceEntityForm(request.POST if request.method == 'POST' else None, profile=profile, entity=entity, can_assign=can_assign)
    if request.method == 'POST' and form.is_valid():
        try:
            with db_transaction.atomic():
                _save_resource_entity(entity, form, request.user)
        except (IntegrityError, ValidationError) as error:
            if isinstance(error, IntegrityError):
                form.add_error('name', _('This item is already assigned with this type.'))
            else:
                form.add_error(None, error)
        else:
            return redirect('bookkeeping:resource_list')

    return render(request, 'bookkeeping/resource_form.html', {'resource_form': form, 'resource_form_action': form_action, 'edit_listing': entity})


@login_required
@require_POST
def resource_create(request):
    profile = request.user.uzytkownik
    form = ResourceEntityForm(request.POST, profile=profile)
    if not form.is_valid():
        return _render_resource_list(request, resource_form=form, open_resource_modal=True)

    try:
        with db_transaction.atomic():
            _save_resource_entity(Entity(entity_type=Entity.Type.RESOURCE), form, request.user, create=True)
    except IntegrityError:
        form.add_error('name', _('This item is already assigned with this type.'))
    except ValidationError as error:
        form.add_error(None, error)
    if form.errors:
        return _render_resource_list(request, resource_form=form, open_resource_modal=True)
    return redirect('bookkeeping:resource_list')


@login_required
def resource_entity_update(request, pk):
    entity, profile = _managed_resource_entity(request, pk)
    form_action = reverse('bookkeeping:resource_entity_update', kwargs={'pk': entity.pk})
    return _render_resource_update(request, entity, profile, form_action=form_action)


def _delete_resource_entity(entity):
    with db_transaction.atomic():
        entity.delete()


@login_required
@require_POST
def resource_entity_delete(request, pk):
    entity, _profile = _managed_resource_entity(request, pk)
    _delete_resource_entity(entity)
    return redirect('bookkeeping:resource_list')


def _set_resource_closed(entity, closed_value):
    with db_transaction.atomic():
        entity.is_closed = closed_value
        entity.save(update_fields=['is_closed', 'updated_at'])


@login_required
@require_POST
def resource_entity_toggle_closed(request, pk):
    entity, _profile = _managed_resource_entity(request, pk)
    closed_value = request.POST.get('closed')
    if closed_value not in ('0', '1'):
        return HttpResponseBadRequest()
    _set_resource_closed(entity, closed_value == '1')
    return redirect('bookkeeping:resource_list')


@login_required
def resource_search(request):
    query = (request.GET.get('q') or '').strip()
    kind = request.GET.get('kind')
    entity_type = request.GET.get('entity_type')
    if entity_type and entity_type not in ('all', Entity.Type.RESOURCE):
        return JsonResponse({'items': []})
    listings = Entity.objects.filter(entity_type=Entity.Type.RESOURCE, is_closed=False).filter(Q(is_community_owned=True) | Q(assigned_member__uid__is_active=True))
    if kind in Entity.ResourceKind.values:
        listings = listings.filter(resource_kind=kind)
    if query:
        listings = listings.filter(Q(name__icontains=query) | Q(description__icontains=query))
    items = listings.values('name').annotate(id=Min('pk')).order_by('name')[:20]
    return JsonResponse({'items': [{'id': item['id'], 'name': item['name']} for item in items]})
