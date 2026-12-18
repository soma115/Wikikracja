import logging
import secrets
import string
from urllib.parse import urlsplit

import phonenumbers
import pycountry
from allauth.account.forms import SignupForm
from allauth.account.models import EmailAddress
from captcha.fields import CaptchaField, CaptchaTextInput
from django import forms
from django.conf import settings
from django.contrib.auth.models import User
from django.core.validators import URLValidator
from django.db import IntegrityError
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from core.signals import citizen_proposed
from obywatele.models import Country, Locality, Region, Uzytkownik

log = logging.getLogger(__name__)


def locality_label(locality):
    """Input display for a picked locality, disambiguated by admin context."""
    context = locality.disambiguation
    return f'{locality.name} ({context})' if context else locality.name


class LocalityPickerWidget(forms.Widget):
    """Hidden id input plus a visible search input; enhanced by locality-picker.js."""

    template_name = 'obywatele/widgets/locality_picker.html'

    def format_value(self, value):
        return '' if value in (None, '') else str(value)

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        # Keys with hyphens cannot be resolved in templates; expose them plainly.
        widget_attrs = context['widget']['attrs']
        context['widget']['initial_label'] = widget_attrs.pop('data-initial-label', '')
        return context


class LocalityChoiceField(forms.ModelChoiceField):
    default_error_messages = {'invalid_choice': _('Select a locality from the list.')}

    def __init__(self, *, required=False, **kwargs):
        kwargs['required'] = required
        kwargs.setdefault('queryset', Locality.objects.filter(is_active=True))
        kwargs.setdefault('widget', LocalityPickerWidget)
        kwargs.setdefault('label', _('City / Commune'))
        super().__init__(**kwargs)


def setup_locality_widget(form, *, instance=None, legacy_text=''):
    """Pick the display text for the locality search input of a form.

    Bound forms redisplay what the user typed; unbound forms show the stored
    locality, falling back to unresolved legacy text so nothing is lost
    silently. An empty hidden id with a non-empty text forces an explicit
    catalog pick on submit.
    """
    if 'locality' not in form.fields:
        return
    if form.is_bound:
        label = (form.data.get(form.add_prefix('locality') + '_text') or '').strip()
    elif instance is not None and getattr(instance, 'locality_id', None):
        label = locality_label(instance.locality)
    else:
        label = (legacy_text or '').strip()
    form.fields['locality'].widget.attrs['data-initial-label'] = label


def validate_locality(form, cleaned_data, *, country_field='country'):
    """Shared locality validation: typed-but-unpicked text and country membership.

    The posted locality id alone is never trusted: the locality must exist, be
    active (both enforced by the field queryset) and belong to the submitted
    country.
    """
    locality = cleaned_data.get('locality')
    text = (form.data.get(form.add_prefix('locality') + '_text') or '').strip()
    if not locality and text:
        # Typed text without a catalog pick is never a value. Replace the
        # generic required/invalid-choice errors: they are either misleading
        # (the user did type something) or identical to this message.
        message = _('Select a locality from the list.')
        if 'locality' in form.errors:
            form.errors['locality'] = type(form.errors['locality'])([message])
        else:
            form.add_error('locality', message)
        return
    if not locality:
        return
    country = cleaned_data.get(country_field)
    if country is None:
        form.add_error('locality', _('Select a country before choosing a locality.'))
    elif locality.country_id != country.pk:
        form.add_error('locality', _('Select a locality from the selected country.'))


PHONE_COUNTRY_NAME_OVERRIDES = {'AC': 'Ascension Island', 'TA': 'Tristan da Cunha', 'XK': 'Kosovo'}


def phone_country_choices():
    regions = []
    for country_code, country_regions in phonenumbers.COUNTRY_CODE_TO_REGION_CODE.items():
        for region in country_regions:
            if region != '001':
                country = pycountry.countries.get(alpha_2=region)
                name = PHONE_COUNTRY_NAME_OVERRIDES.get(region) or (country.name if country else region)
                regions.append((name, region, country_code))
    regions.sort(key=lambda item: item[0])
    return [('PL', '+48 — Poland')] + [(region, f'+{country_code} — {name}') for name, region, country_code in regions if region != 'PL']


def phone_region(value):
    if not value:
        return ''
    try:
        parsed = phonenumbers.parse(value, None)
    except phonenumbers.NumberParseException:
        return ''
    return phonenumbers.region_code_for_number(parsed) if phonenumbers.is_valid_number(parsed) else ''


def local_phone_value(value, region):
    if not value:
        return ''
    try:
        parsed = phonenumbers.parse(value, None)
    except phonenumbers.NumberParseException:
        return value
    if not phonenumbers.is_valid_number(parsed):
        return value
    if phonenumbers.region_code_for_number(parsed) == region:
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.NATIONAL)
    national_number = phonenumbers.national_significant_number(parsed)
    try:
        candidate = phonenumbers.parse(national_number, region)
    except phonenumbers.NumberParseException:
        return national_number
    return phonenumbers.format_number(candidate, phonenumbers.PhoneNumberFormat.NATIONAL) if phonenumbers.is_valid_number(candidate) else national_number


class UserForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, label=_('First name'), required=True)
    last_name = forms.CharField(max_length=150, label=_('Last name'), required=True)
    email = forms.EmailField(label=_('Email'), required=True)

    class Meta:
        model = User
        fields = ('username', 'email', 'first_name', 'last_name')

    def __init__(self, *args, **kwargs):
        super(UserForm, self).__init__(*args, **kwargs)
        self.fields['first_name'].error_messages['required'] = _('First name is required.')
        self.fields['last_name'].error_messages['required'] = _('Last name is required.')
        self.fields['email'].error_messages['required'] = _('Email is required.')


class UsernameChangeForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('username',)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super(UsernameChangeForm, self).__init__(*args, instance=user, **kwargs)

    def save(self, commit=True):
        username = self.cleaned_data["username"]
        self.user.username = username
        if commit:
            self.user.save()
        return self.user


class EmailChangeForm(forms.Form):
    """
    A form that lets a user change set their email while checking for a change in the
    e-mail.
    """

    error_messages = {
        'email_mismatch': _("The two email addresses fields didn't match."),
        'not_changed': _("The email address is the same as the one already defined."),
        'already_exists': _("An account with this email address already exists."),
    }

    new_email1 = forms.EmailField(label=_("New email address"), widget=forms.EmailInput)

    new_email2 = forms.EmailField(label=_("New email address confirmation"), widget=forms.EmailInput)
    password = forms.CharField(label=_('Current password'), widget=forms.PasswordInput, strip=False)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super(EmailChangeForm, self).__init__(*args, **kwargs)

    def clean_new_email1(self):
        old_email = self.user.email
        new_email1 = self.cleaned_data.get('new_email1')
        if new_email1 and old_email:
            if new_email1.casefold() == old_email.casefold():
                raise forms.ValidationError(self.error_messages['not_changed'], code='not_changed')
        if new_email1 and (
            User.objects.filter(email__iexact=new_email1).exclude(pk=self.user.pk).exists() or EmailAddress.objects.filter(email__iexact=new_email1, verified=True).exclude(user=self.user).exists()
        ):
            raise forms.ValidationError(self.error_messages['already_exists'], code='already_exists')
        return new_email1

    def clean_new_email2(self):
        new_email1 = self.cleaned_data.get('new_email1')
        new_email2 = self.cleaned_data.get('new_email2')
        if new_email1 and new_email2:
            if new_email1.casefold() != new_email2.casefold():
                raise forms.ValidationError(self.error_messages['email_mismatch'], code='email_mismatch')
        return new_email2

    def clean_password(self):
        password = self.cleaned_data['password']
        if not self.user.check_password(password):
            raise forms.ValidationError(_('Enter your current password.'), code='incorrect_password')
        return password

    def save(self, request):
        return EmailAddress.objects.add_new_email(request, self.user, self.cleaned_data['new_email1'])


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, label=_('First name'), required=True)
    last_name = forms.CharField(max_length=150, label=_('Last name'), required=True)
    phone_country = forms.ChoiceField(choices=phone_country_choices, label=_('Phone country'), required=False)
    country = forms.ModelChoiceField(queryset=Country.objects.all(), to_field_name='code', label=_('Country'), empty_label=None)
    locality = LocalityChoiceField(required=True)
    business_website = forms.CharField(max_length=500, label=_('Business website'), required=False, widget=forms.TextInput)

    class Meta:
        model = Uzytkownik
        fields = (
            'phone_country',
            'phone',
            'preferred_contact_method',
            'contact_link',
            'country',
            'locality',
            'street',
            'house_number',
            'apartment_number',
            'voivodeship',
            'skills_knowledge_hobby',
            'want_to_learn',
            'business_active',
            'business_website',
            'business_description',
            'job',
            'why',
        )

    def __init__(self, *args, **kwargs):
        super(ProfileForm, self).__init__(*args, **kwargs)
        self.fields['phone'].label = _('Phone number (optional)')
        self.fields['phone'].required = False
        self.fields['phone'].widget.attrs['data-phone-input'] = 'true'
        stored_country = self.instance.phone_country or 'PL'
        actual_country = phone_region(self.instance.phone)
        self.fields['phone_country'].initial = actual_country or stored_country
        self.initial['phone_country'] = actual_country or stored_country
        self.fields['phone_country'].widget.attrs['data-phone-country'] = 'true'
        if not self.is_bound and self.instance.phone:
            self.initial['phone'] = local_phone_value(self.instance.phone, self.fields['phone_country'].initial)
        self.fields['preferred_contact_method'].label = _('Preferred contact method (optional)')
        self.fields['preferred_contact_method'].widget.attrs['data-contact-method'] = 'true'
        self.fields['contact_link'].label = _('Profile link')
        self.fields['contact_link'].help_text = _('Use the public profile link from the selected service.')
        self.fields['contact_link'].required = False
        self.fields['business_active'].widget.attrs['data-business-toggle'] = 'true'
        self.fields['business_website'].widget.attrs['data-business-field'] = 'true'
        self.fields['business_description'].widget = forms.Textarea(attrs={'rows': 3, 'data-business-field': 'true'})

        selected_country = self.data.get('country') if self.is_bound else (self.instance.country.code if self.instance.country_id else 'PL')
        if not self.is_bound:
            self.initial['country'] = selected_country
        self.fields['voivodeship'].queryset = Region.objects.filter(country__code=selected_country).order_by('name') if selected_country else Region.objects.none()
        self.fields['voivodeship'].label = _('Voivodeship')
        self.fields['voivodeship'].required = False

        self.fields['first_name'].error_messages['required'] = _('First name is required.')
        self.fields['last_name'].error_messages['required'] = _('Last name is required.')
        self.fields['locality'].error_messages['required'] = _('City / Commune is required.')
        setup_locality_widget(self, instance=self.instance, legacy_text=self.instance.city_legacy)

    def clean_business_website(self):
        value = (self.cleaned_data.get('business_website') or '').strip()
        if not value:
            return ''
        if not urlsplit(value).scheme:
            value = f'https://{value}'
        try:
            URLValidator(schemes=('http', 'https'))(value)
        except forms.ValidationError as exc:
            raise forms.ValidationError(_('Enter a valid business website URL.')) from exc
        return value

    def clean_phone(self):
        value = (self.cleaned_data.get('phone') or '').strip()
        if not value:
            return ''
        region = self.cleaned_data.get('phone_country') or 'PL'
        try:
            parsed = phonenumbers.parse(value, region)
        except phonenumbers.NumberParseException as exc:
            raise forms.ValidationError(_('Enter a valid phone number for the selected country.')) from exc
        if not phonenumbers.is_valid_number(parsed):
            raise forms.ValidationError(_('Enter a valid phone number for the selected country.'))
        normalized = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        self.cleaned_data['phone_country'] = phone_region(normalized) or region
        return normalized

    def clean(self):
        cleaned_data = super().clean()
        country = cleaned_data.get('country')
        region = cleaned_data.get('voivodeship')
        if country and region and region.country_id != country.pk:
            self.add_error('voivodeship', _('Select a region from the selected country.'))
        validate_locality(self, cleaned_data)

        method = cleaned_data.get('preferred_contact_method')
        phone = cleaned_data.get('phone')
        link = cleaned_data.get('contact_link')
        if method in Uzytkownik.PHONE_CONTACT_METHODS and not phone:
            self.add_error('phone', _('This contact method requires a phone number.'))
        elif method in Uzytkownik.LINK_CONTACT_METHODS:
            if method == Uzytkownik.ContactMethod.SIGNAL and not phone and not link:
                self.add_error('contact_link', _('Signal requires a phone number or a profile link.'))
            elif method != Uzytkownik.ContactMethod.SIGNAL and not link:
                self.add_error('contact_link', _('This contact method requires a profile link.'))
            if link:
                allowed_hosts = {
                    Uzytkownik.ContactMethod.FACEBOOK: {'facebook.com', 'www.facebook.com', 'm.facebook.com'},
                    Uzytkownik.ContactMethod.DISCORD: {'discord.com', 'www.discord.com', 'discordapp.com', 'www.discordapp.com'},
                    Uzytkownik.ContactMethod.TELEGRAM: {'t.me', 'telegram.me', 'www.telegram.me'},
                    Uzytkownik.ContactMethod.SIGNAL: {'signal.me', 'www.signal.me'},
                }[method]
                parsed = urlsplit(link)
                if parsed.scheme != 'https' or parsed.hostname not in allowed_hosts:
                    self.add_error('contact_link', _('Use a secure profile link from the selected service.'))
        if not cleaned_data.get('business_active'):
            cleaned_data['business_website'] = ''
            cleaned_data['business_description'] = ''
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        # A successful save means the location was deliberately resolved:
        # either picked from the catalog or explicitly cleared.
        instance.city_legacy = None
        if commit:
            instance.save()
            self.save_m2m()
        return instance


class AvatarForm(forms.ModelForm):
    class Meta:
        model = Uzytkownik
        fields = ('avatar',)

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        uploaded_avatar = self.files.get('avatar')
        if uploaded_avatar and uploaded_avatar.size > settings.UPLOAD_IMAGE_MAX_SIZE_MB * 1_000_000:
            raise forms.ValidationError(_('Image is too large (max %(max_size)s MB).'), code='file_too_large', params={'max_size': settings.UPLOAD_IMAGE_MAX_SIZE_MB})
        return avatar

    def save(self, commit=True):
        instance = super().save(commit=False)
        # Delete old avatar file if being replaced
        if commit:
            try:
                old = Uzytkownik.objects.get(pk=instance.pk)
                if old.avatar and old.avatar != instance.avatar:
                    old.avatar.delete(save=False)
            except Uzytkownik.DoesNotExist:
                pass
            instance.save()
        return instance


class OnboardingDetailsForm(ProfileForm):
    """Onboarding subset of ProfileForm — same field setup, fewer fields."""

    class Meta(ProfileForm.Meta):
        fields = (
            'why',
            'phone_country',
            'phone',
            'preferred_contact_method',
            'contact_link',
            'country',
            'locality',
            'street',
            'house_number',
            'apartment_number',
            'voivodeship',
            'job',
            'skills_knowledge_hobby',
            'business_active',
            'business_website',
            'business_description',
        )


class CustomSignupForm(SignupForm):
    """
    Custom signup form for Wikikracja onboarding process.

    KEY DESIGN NOTES:
    - Only email and captcha are shown to user (simplified signup)
    - Password is auto-generated (12 chars, alphanumeric)
    - User never sees password - login via email only
    - Email confirmation is manually triggered (allauth auto-send disabled)
    - After signup: user redirected to onboarding form
    - After email confirmation: second email with onboarding link sent
    """

    email = forms.CharField(max_length=100, label='Email', required=True)
    captcha = CaptchaField(widget=CaptchaTextInput(attrs={'class': 'tw-form-control'}))

    def __init__(self, *args, **kwargs):
        super(CustomSignupForm, self).__init__(*args, **kwargs)
        # CRITICAL: allauth requires password1 field, but we hide it and auto-generate
        # This prevents "field required" validation errors while keeping UI simple
        self.fields['password1'].widget = forms.HiddenInput()
        self.fields['password1'].required = False

        password = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(12))
        self.fields['password1'].initial = password

    def clean_email(self):
        email = self.cleaned_data['email']
        existing_user = User.objects.filter(email__iexact=email).first()

        if existing_user:
            if not existing_user.is_active:
                raise forms.ValidationError(_('Your candidacy is still in the queue. Please wait for verification.'))
            else:
                raise forms.ValidationError(_('An account with this email address already exists.'))

        return email

    def clean_password1(self):
        """
        Auto-generate password for hidden password1 field.

        DESIGN NOTE: allauth requires password validation but we want email-only signup.
        This method satisfies allauth's requirements while keeping UI simple.
        Password is secure (12 chars, alphanumeric) but user never sees it.
        """
        password = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(12))
        return password

    def clean(self):
        return super().clean()

    def save(self, request: HttpRequest):
        user = super(CustomSignupForm, self).save(request)
        user.email = self.cleaned_data['email']
        # Pozwolmy allauth zarzadac haslem - nie ustawiamy set_unusable_password()

        try:
            user.save()
        except IntegrityError:
            # Handle unique constraint violation
            # Delete this user if a duplicate with the same email already exists
            existing = User.objects.filter(email__iexact=user.email).exclude(id=user.id).first()
            if existing:
                user.delete()
                user = existing
            else:
                raise

        profile = user.uzytkownik
        profile.onboarding_status = Uzytkownik.OnboardingStatus.EMAIL_ENTERED
        profile.save()

        # CRITICAL: Manual email confirmation sending
        # DESIGN NOTE: allauth auto-send is disabled due to custom form structure
        # We must manually trigger email confirmation with proper HMAC signing
        try:
            from allauth.account.adapter import get_adapter
            from allauth.account.models import EmailAddress, EmailConfirmationHMAC

            # Ensure EmailAddress exists (allauth requirement for email confirmation)
            email_address, created = EmailAddress.objects.get_or_create(user=user, email=user.email, defaults={'verified': False, 'primary': True})

            if created or not email_address.verified:
                # IMPORTANT: Use EmailConfirmationHMAC (not EmailConfirmation)
                # HMAC provides secure signed links that don't expire quickly
                # Old EmailConfirmation.create() was causing "link expired" errors
                confirmation = EmailConfirmationHMAC.create(email_address)
                adapter = get_adapter()
                adapter.send_confirmation_mail(request, confirmation, signup=True)

        except Exception as e:
            log.error(f'Failed to send confirmation email: {e}', exc_info=True)

        citizen_proposed.send(sender='obywatele.forms.CustomSignupForm', candidate=user, proposed_by=None)
        return user
