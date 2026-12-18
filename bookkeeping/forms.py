from datetime import datetime

from crispy_forms.helper import FormHelper
from crispy_forms.layout import Submit
from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from obywatele.forms import LocalityChoiceField, setup_locality_widget, validate_locality
from obywatele.map_data import normalize_country
from obywatele.models import Country, Uzytkownik
from resources.models import Entity

from .models import Category, Partner, PaymentPlan, Transaction


class PartnerForm(forms.ModelForm):
    country = forms.ModelChoiceField(queryset=Country.objects.order_by('name'), to_field_name='code', required=False, label=_('Country'), empty_label=None)
    locality = LocalityChoiceField(required=False)

    class Meta:
        model = Partner
        fields = ('name', 'email', 'phone', 'web_page', 'locality', 'country', 'street', 'house_number', 'apartment_number', 'notes')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound and not self.instance.country_id:
            country_rows = Country.objects.values_list('code', 'name')
            normalized = normalize_country(self.instance.country_legacy, country_rows) or 'PL'
            self.initial['country'] = normalized
        setup_locality_widget(self, instance=self.instance, legacy_text=self.instance.city_legacy)

    def clean_country(self):
        return self.cleaned_data['country'] or Country.objects.get(code='PL')

    def clean(self):
        cleaned_data = super().clean()
        validate_locality(self, cleaned_data)
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        # A successful save means the location was deliberately resolved:
        # either picked from the catalog or explicitly cleared.
        instance.city_legacy = None
        instance.country_legacy = None
        if commit:
            instance.save()
            self.save_m2m()
        return instance


class AssetForm(forms.ModelForm):
    """Form for managing financial Entity records through legacy Asset URLs."""

    class Meta:
        model = Entity
        fields = ['code', 'name', 'symbol', 'decimal_places', 'is_currency', 'is_default']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk and not self.is_bound:
            self.initial.setdefault('is_currency', True)
        self.helper = FormHelper()
        self.helper.form_method = 'post'
        self.helper.add_input(Submit('submit', _('Save')))


class ActiveMemberChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, profile):
        return profile.uid.get_full_name() or profile.uid.get_username()


class ActiveUserChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, user):
        return user.get_full_name() or user.get_username()


class ActiveMemberMultipleChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, user):
        return user.get_full_name() or user.get_username()


class SelectAllCheckboxSelectMultiple(forms.CheckboxSelectMultiple):
    select_all_label = _('Select all')
    deselect_all_label = _('Deselect all')


def _active_member_user_queryset():
    return get_user_model().objects.filter(is_active=True, uzytkownik__uid__is_active=True).order_by('first_name', 'last_name', 'username')


class ResourceEntityForm(forms.Form):
    kind = forms.ChoiceField(choices=(('', _('Select type')), *Entity.ResourceKind.choices), label=_('Type'))
    name = forms.CharField(max_length=200, label=_('Name'))
    description = forms.CharField(max_length=1866, required=False, label=_('Description'), widget=forms.Textarea(attrs={'rows': 3}))
    country = forms.ModelChoiceField(queryset=Country.objects.all(), to_field_name='code', required=False, label=_('Country'))
    locality = LocalityChoiceField(required=False)
    street = forms.CharField(max_length=150, required=False, label=_('Street'))
    house_number = forms.CharField(max_length=32, required=False, label=_('House number'))
    apartment_number = forms.CharField(max_length=32, required=False, label=_('Apartment number'))

    def __init__(self, *args, profile=None, entity=None, can_assign=True, **kwargs):
        self.profile = profile
        self.entity = entity
        self.can_assign = can_assign
        super().__init__(*args, **kwargs)

        if can_assign:
            self.fields['assignment_scope'] = forms.ChoiceField(
                choices=(('', _('Select assignment')), (Entity.AssignmentScope.MEMBER, Entity.AssignmentScope.MEMBER.label), (Entity.AssignmentScope.COMMUNITY, Entity.AssignmentScope.COMMUNITY.label)),
                label=_('Owner'),
            )
            member_queryset = Uzytkownik.objects.filter(uid__is_active=True).select_related('uid')
            self.fields['assigned_member'] = ActiveMemberChoiceField(
                queryset=member_queryset.order_by('uid__first_name', 'uid__last_name', 'uid__username'), required=False, label=_('Assigned member'), empty_label=_('Select a member')
            )

        if entity:
            self.initial.setdefault('kind', entity.resource_kind)
            self.initial.setdefault('name', entity.name)
            self.initial.setdefault('description', entity.description)
            self.initial.setdefault('country', entity.country.code if entity.country_id else None)
            self.initial.setdefault('locality', entity.locality_id)
            self.initial.setdefault('street', entity.street)
            self.initial.setdefault('house_number', entity.house_number)
            self.initial.setdefault('apartment_number', entity.apartment_number)
            if can_assign:
                self.initial.setdefault('assignment_scope', entity.assignment_scope)
                self.initial.setdefault('assigned_member', entity.assigned_member_id)
        elif profile and can_assign:
            self.initial.setdefault('assignment_scope', Entity.AssignmentScope.MEMBER)
            self.initial.setdefault('assigned_member', profile.pk)

        self.show_address = any(self.data.get(field) if self.is_bound else self.initial.get(field) for field in ('country', 'locality', 'street', 'house_number', 'apartment_number'))
        if entity and entity.city_legacy:
            self.show_address = True
        if not self.is_bound and not self.initial.get('country'):
            self.initial['country'] = 'PL'
        setup_locality_widget(self, instance=entity, legacy_text=entity.city_legacy if entity else '')

    def clean_country(self):
        return self.cleaned_data['country'] or (self.entity.country if self.entity and self.entity.country_id else Country.objects.get(code='PL'))

    def clean_name(self):
        value = ' '.join((self.cleaned_data.get('name') or '').split())
        if not value:
            raise forms.ValidationError(_('Enter a name.'))
        return value

    def clean(self):
        cleaned_data = super().clean()
        validate_locality(self, cleaned_data)
        kind = cleaned_data.get('kind')
        if not kind:
            self.add_error('kind', _('Select a type.'))
            return cleaned_data

        if self.can_assign:
            assignment_scope = cleaned_data.get('assignment_scope')
            assigned_member = cleaned_data.get('assigned_member')
            if assignment_scope == Entity.AssignmentScope.MEMBER and not assigned_member:
                self.add_error('assigned_member', _('Select a member for this assignment.'))
            elif assignment_scope == Entity.AssignmentScope.COMMUNITY and assigned_member:
                self.add_error('assigned_member', _('Community ownership cannot also be assigned to an individual.'))
            elif assignment_scope not in (Entity.AssignmentScope.MEMBER, Entity.AssignmentScope.COMMUNITY):
                self.add_error('assignment_scope', _('Select assignment.'))
        elif self.entity:
            assignment_scope = self.entity.assignment_scope
            assigned_member = self.entity.assigned_member
        else:
            assignment_scope = None
            assigned_member = None

        name = cleaned_data.get('name')
        if not name or self.errors:
            return cleaned_data

        duplicates = Entity.objects.filter(entity_type=Entity.Type.RESOURCE, name__iexact=name, resource_kind=kind)
        if self.entity:
            duplicates = duplicates.exclude(pk=self.entity.pk)
        if assignment_scope == Entity.AssignmentScope.COMMUNITY:
            duplicates = duplicates.filter(is_community_owned=True)
        elif assignment_scope == Entity.AssignmentScope.MEMBER and assigned_member:
            duplicates = duplicates.filter(is_community_owned=False, assigned_member=assigned_member)
        if duplicates.exists():
            self.add_error('name', _('This item is already assigned with this type.'))
        return cleaned_data


class TransactionForm(forms.ModelForm):
    """Form for creating and updating Transaction records."""

    TYPE_CHOICES = [('I', _('Incoming')), ('O', _('Outgoing'))]

    type = forms.ChoiceField(choices=TYPE_CHOICES, label=_('Type'), widget=forms.RadioSelect(attrs={'class': 'tw-form-check-inline'}))

    entity = forms.ModelChoiceField(queryset=Entity.objects.filter(entity_type=Entity.Type.FINANCIAL_ASSET).order_by('code'), label=_('Asset'), empty_label=None)

    partner = forms.ModelChoiceField(queryset=Partner.objects.all().order_by('name'), label=_('Partner'), empty_label=_('Select partner'))

    category = forms.ModelChoiceField(queryset=Category.objects.all().order_by('name'), required=True, label=_('Category'))

    amount = forms.DecimalField(label=_('Amount'), min_value=0, decimal_places=8, widget=forms.NumberInput(attrs={'class': 'tw-form-control', 'step': 'any', 'id': 'id_amount'}))

    payment_received_date = forms.DateField(initial=datetime.now, label=_('Payment received date'), widget=forms.DateInput(attrs={'type': 'date', 'class': 'tw-form-control'}), input_formats=['%Y-%m-%d'])

    note = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3, 'class': 'tw-form-control'}), label=_('Note'))

    class Meta:
        model = Transaction
        fields = ['type', 'entity', 'partner', 'category', 'amount', 'payment_received_date', 'note']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.form_method = 'post'
        self.helper.add_input(Submit('submit', _('Save')))

        # Format today's date as YYYY-MM-DD for new instances
        if not self.instance or not self.instance.pk:
            self.initial['payment_received_date'] = datetime.now().strftime('%Y-%m-%d')

        # Format the existing date for editing instances
        elif self.instance.payment_received_date:
            self.initial['payment_received_date'] = self.instance.payment_received_date.strftime('%Y-%m-%d')


class PaymentPlanForm(forms.ModelForm):
    debtors = ActiveMemberMultipleChoiceField(
        queryset=_active_member_user_queryset(),
        required=False,
        label=_('Members who pay'),
        help_text=_('Select members and/or partners; each selected payer gets a separate payment due and transaction. Hold Shift and click another option to select a range.'),
        widget=SelectAllCheckboxSelectMultiple(attrs={'data-shift-range-select': 'true'}),
    )
    debtor_partners = forms.ModelMultipleChoiceField(
        queryset=Partner.objects.order_by('name'),
        required=False,
        label=_('Partners who pay'),
        help_text=_('Hold Shift and click another option to select a range.'),
        widget=SelectAllCheckboxSelectMultiple(attrs={'data-shift-range-select': 'true'}),
    )
    treasurer = ActiveUserChoiceField(
        queryset=_active_member_user_queryset(),
        required=False,
        label=_('Treasurer'),
        help_text=_('This person receives reminders for payments made by the group. Member dues are sent through the Daily Digest.'),
        widget=forms.Select(attrs={'class': 'tw-form-control'}),
    )

    class Meta:
        model = PaymentPlan
        fields = ('name', 'description', 'direction', 'amount', 'entity', 'category', 'partner', 'debtors', 'debtor_partners', 'recurrence', 'first_due_date', 'treasurer')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3, 'class': 'tw-form-control'}),
            'direction': forms.RadioSelect(attrs={'class': 'tw-form-check-inline'}),
            'amount': forms.NumberInput(attrs={'class': 'tw-form-control', 'step': 'any'}),
            'first_due_date': forms.DateInput(attrs={'type': 'date', 'class': 'tw-form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['entity'].queryset = Entity.objects.filter(entity_type=Entity.Type.FINANCIAL_ASSET).order_by('code')
        self.fields['entity'].label = _('Currency')
        self.fields['category'].queryset = Category.objects.order_by('order', 'name', 'pk')
        partners = Partner.objects.order_by('name')
        self.fields['partner'].queryset = partners
        self.fields['debtor_partners'].queryset = partners
        self.fields['entity'].empty_label = None
        self.fields['recurrence'].choices = [choice for choice in self.fields['recurrence'].choices if choice[0] != PaymentPlan.Recurrence.ONCE]
        if not self.is_bound and not self.instance.pk:
            self.initial.setdefault('entity', Entity.get_default_financial_asset())
            self.initial.setdefault('first_due_date', timezone.localdate())
        if self.instance.pk:
            self.fields['debtors'].queryset = (self.fields['debtors'].queryset | self.instance.debtors.all()).order_by('first_name', 'last_name', 'username')
            self.initial['debtors'] = self.instance.debtors.all()
            self.initial['debtor_partners'] = self.instance.debtor_partners.all()
            if self.instance.direction == PaymentPlan.Direction.INCOMING and not self.instance.debtors.exists() and not self.instance.debtor_partners.exists():
                self.initial['debtors'] = self.fields['debtors'].queryset
            for field_name in ('direction', 'recurrence', 'first_due_date'):
                self.fields[field_name].disabled = True
            if self.instance.recurrence == PaymentPlan.Recurrence.ONCE:
                self.fields['recurrence'].choices = [(PaymentPlan.Recurrence.ONCE, PaymentPlan.Recurrence.ONCE.label), *self.fields['recurrence'].choices]

    def clean_first_due_date(self):
        due_date = self.cleaned_data['first_due_date']
        if not self.instance.pk and due_date < timezone.localdate():
            raise forms.ValidationError(_('The first due date cannot be in the past.'))
        return due_date

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('direction') == PaymentPlan.Direction.OUTGOING:
            if not cleaned_data.get('treasurer'):
                self.add_error('treasurer', _('Select a treasurer for an outgoing payment.'))
            cleaned_data['debtors'] = []
            cleaned_data['debtor_partners'] = []
        else:
            if not cleaned_data.get('debtors') and not cleaned_data.get('debtor_partners'):
                self.add_error('debtors', _('Select at least one member or partner who will pay.'))
        return cleaned_data
