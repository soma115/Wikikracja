from __future__ import unicode_literals

from datetime import datetime

import phonenumbers
from django.contrib.auth import get_user_model
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.timezone import make_aware
from django.utils.translation import gettext_lazy as _

User = get_user_model()

# Dashboard tiles hidden by default for newly activated citizens.
DEFAULT_HIDDEN_DASHBOARD_TILES = ['skills-resources', 'calendar']


class Country(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name=_('Country name'))
    code = models.CharField(max_length=2, unique=True, verbose_name=_('ISO code'))

    class Meta:
        verbose_name = _('Country')
        verbose_name_plural = _('Countries')
        ordering = ('name',)

    def __str__(self):
        return self.name


def default_country_id():
    return Country.objects.get(code='PL').pk


class Region(models.Model):
    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name='regions', verbose_name=_('Country'))
    name = models.CharField(max_length=100, verbose_name=_('Region name'))

    class Meta:
        verbose_name = _('Region')
        verbose_name_plural = _('Regions')
        ordering = ('country', 'name')
        unique_together = ('country', 'name')

    def __str__(self):
        return f"{self.name} ({self.country.code})"


class Locality(models.Model):
    """A populated place from the local GeoNames catalog import.

    The catalog exists to identify locations consistently; it is not used for
    geocoding. Rows are never deleted once imported: entries missing from a
    refreshed source file are deactivated so existing references stay valid.
    """

    geonameid = models.PositiveIntegerField(unique=True, verbose_name=_('GeoNames ID'))
    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name='localities', verbose_name=_('Country'))
    name = models.CharField(max_length=200, verbose_name=_('Locality name'))
    search_key = models.CharField(max_length=200, verbose_name=_('Normalized search key'))
    feature_code = models.CharField(max_length=10, verbose_name=_('Feature code'))
    population = models.PositiveIntegerField(default=0, verbose_name=_('Population'))
    admin1_code = models.CharField(max_length=20, blank=True, default='', verbose_name=_('Admin1 code'))
    admin2_code = models.CharField(max_length=20, blank=True, default='', verbose_name=_('Admin2 code'))
    admin1_name = models.CharField(max_length=200, blank=True, default='', verbose_name=_('Admin1 name'))
    admin2_name = models.CharField(max_length=200, blank=True, default='', verbose_name=_('Admin2 name'))
    is_active = models.BooleanField(default=True, verbose_name=_('Active'))

    class Meta:
        verbose_name = _('Locality')
        verbose_name_plural = _('Localities')
        ordering = ('name', 'pk')
        indexes = [models.Index(fields=('country', 'search_key'), name='locality_country_key_idx')]

    @property
    def disambiguation(self):
        """Administrative context telling apart same-named localities."""
        return ', '.join(part for part in (self.admin2_name, self.admin1_name) if part)

    def __str__(self):
        return self.name


class LocalityName(models.Model):
    """Normalized alternate name of a locality used for matching and search."""

    locality = models.ForeignKey(Locality, on_delete=models.CASCADE, related_name='alt_names', verbose_name=_('Locality'))
    key = models.CharField(max_length=200, verbose_name=_('Normalized name key'))

    class Meta:
        verbose_name = _('Locality alternate name')
        verbose_name_plural = _('Locality alternate names')
        constraints = [models.UniqueConstraint(fields=('locality', 'key'), name='locality_name_key_unique')]
        indexes = [models.Index(fields=('key',), name='locality_name_key_idx')]

    def __str__(self):
        return self.key


class Uzytkownik(models.Model):
    class OnboardingStatus(models.TextChoices):
        EMAIL_ENTERED = 'email_entered', _('Email entered')
        EMAIL_CONFIRMED = 'email_confirmed', _('Email confirmed')
        FORM_COMPLETED = 'form_completed', _('Form completed')

    class EmailFrequency(models.TextChoices):
        DAILY = 'daily', _('Daily')
        WEEKLY = 'weekly', _('Weekly')
        MONTHLY = 'monthly', _('Monthly')
        NEVER = 'never', _('Never')

    class Theme(models.TextChoices):
        AUTO = 'auto', _('Auto')
        LIGHT = 'light', _('Bright')
        DARK = 'dark', _('Dark')

    class ContactMethod(models.TextChoices):
        PHONE = 'phone', _('Telephone')
        SMS = 'sms', _('SMS')
        WHATSAPP = 'whatsapp', _('WhatsApp')
        FACEBOOK = 'facebook', _('Facebook')
        DISCORD = 'discord', _('Discord')
        TELEGRAM = 'telegram', _('Telegram')
        SIGNAL = 'signal', _('Signal')

    PHONE_CONTACT_METHODS = frozenset({ContactMethod.PHONE, ContactMethod.SMS, ContactMethod.WHATSAPP})
    LINK_CONTACT_METHODS = frozenset({ContactMethod.FACEBOOK, ContactMethod.DISCORD, ContactMethod.TELEGRAM, ContactMethod.SIGNAL})

    uid = models.OneToOneField(User, on_delete=models.CASCADE, editable=False, null=True, verbose_name=_('Username'))

    reputation = models.SmallIntegerField(null=True, default=0)
    reputation_blocked_at = models.DateTimeField(null=True, blank=True, editable=False)
    onboarding_status = models.CharField(max_length=32, choices=OnboardingStatus.choices, default=OnboardingStatus.EMAIL_ENTERED)
    polecajacy = models.CharField(editable=False, null=True, max_length=64)
    data_przyjecia = models.DateField(null=True, editable=False)

    phone = models.CharField(null=True, blank=True, max_length=32, help_text=_('Enter a local or international phone number'), verbose_name=_('Phone number'))
    phone_country = models.CharField(max_length=2, blank=True, default='PL', verbose_name=_('Phone country'))
    preferred_contact_method = models.CharField(max_length=16, choices=ContactMethod.choices, blank=True, default='', verbose_name=_('Preferred contact method'))
    contact_link = models.URLField(max_length=500, blank=True, default='', verbose_name=_('Contact profile link'))
    country = models.ForeignKey(Country, on_delete=models.PROTECT, default=default_country_id, related_name='citizens', verbose_name=_('Country'))
    locality = models.ForeignKey(Locality, on_delete=models.PROTECT, null=True, blank=True, related_name='citizens', verbose_name=_('City / Commune'))
    # Legacy free-text city kept only until the value is resolved into the locality catalog.
    city_legacy = models.CharField(null=True, blank=True, max_length=72, help_text=_('Where one spend most of their time'), verbose_name=_('City'))
    street = models.CharField(max_length=150, blank=True, default='', verbose_name=_('Street'))
    house_number = models.CharField(max_length=32, blank=True, default='', verbose_name=_('House number'))
    apartment_number = models.CharField(max_length=32, blank=True, default='', verbose_name=_('Apartment number'))
    voivodeship = models.ForeignKey(Region, on_delete=models.SET_NULL, null=True, blank=True, related_name='citizens', verbose_name=_('Voivodeship'))
    skills_knowledge_hobby = models.CharField(null=True, blank=True, max_length=1866, help_text=_('Skills, knowledge, and hobbies'), verbose_name=_('Skills / Knowledge / Hobby'))
    want_to_learn = models.CharField(null=True, blank=True, max_length=622, help_text=_('Things one would like to learn'), verbose_name=_('I want to learn'))
    business_active = models.BooleanField(default=False, verbose_name=_('I run my own business'))
    business_website = models.URLField(max_length=500, blank=True, default='', verbose_name=_('Business website'))
    business_description = models.TextField(max_length=1866, blank=True, default='', verbose_name=_('What does your business do?'))
    job = models.CharField(null=True, blank=True, max_length=622, help_text=_('Profession'), verbose_name=_('Job'))
    why = models.CharField(null=True, blank=True, max_length=662, help_text=_("In your own words please explain why do you want join our group"), verbose_name=_("Why do you want to join?"))

    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True, verbose_name=_('Avatar'))

    language = models.CharField(max_length=10, blank=True, default='', verbose_name=_('Language'))

    # Last broadcast time
    last_broadcast = models.DateTimeField(default=make_aware(datetime(1900, 1, 1)))

    # Latest presence signal from the application or push delivery confirmation.
    last_presence_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name=_('Last activity'))
    last_presence_source = models.CharField(max_length=16, blank=True, default='', verbose_name=_('Activity source'))

    # Email digest frequency
    email_frequency = models.CharField(max_length=10, choices=EmailFrequency.choices, default=EmailFrequency.DAILY, help_text=_('How often to receive email activity digests'), verbose_name=_('Email frequency'))
    last_email_digest_at = models.DateTimeField(default=timezone.now, verbose_name=_('Last email digest sent at'))
    notifications_unsubscribed_at = models.DateTimeField(null=True, blank=True, verbose_name=_('All notifications unsubscribed at'))
    notifications_unsubscribe_source = models.CharField(max_length=32, blank=True, default='', verbose_name=_('Unsubscribe source'))

    # UI theme
    theme = models.CharField(max_length=10, choices=Theme.choices, default=Theme.AUTO, help_text=_('Preferred UI theme for web and emails'), verbose_name=_('Theme'))

    # Hidden dashboard tile ids; None means the user never customized the desktop.
    dashboard_hidden_tiles = models.JSONField(null=True, blank=True, editable=False, verbose_name=_('Hidden dashboard tiles'))

    # None means no explicit voice preference; clients default to muted.
    citizens_audio_muted = models.BooleanField(null=True, blank=True, default=None)
    citizens_audio_joined = models.BooleanField(default=False)
    citizens_audio_disconnect_generation = models.PositiveBigIntegerField(default=0)

    # Push notification preferences
    muted_push_users = models.ManyToManyField(User, blank=True, related_name='push_muted_by', verbose_name=_('Muted people'))
    push_notifications_obywatele = models.BooleanField(default=False, help_text=_('Receive push notifications about new citizens and membership requests'), verbose_name=_('Push citizenship notifications'))
    push_notifications_glosowania = models.BooleanField(default=False, help_text=_('Receive push notifications about law proposals and voting'), verbose_name=_('Push voting notifications'))
    push_notifications_chat = models.BooleanField(default=True, help_text=_('Receive push notifications about new chat messages'), verbose_name=_('Push chat notifications'))
    push_notifications_events = models.BooleanField(default=True, help_text=_('Receive push notifications about events'), verbose_name=_('Push event notifications'))
    push_notifications_post = models.BooleanField(default=False, help_text=_('Receive push notifications about new and updated documents'), verbose_name=_('Push document notifications'))
    push_notifications_task = models.BooleanField(default=False, help_text=_('Receive push notifications about new activities'), verbose_name=_('Push activity notifications'))
    push_notifications_survey = models.BooleanField(default=False, help_text=_('Receive push notifications about new surveys'), verbose_name=_('Push survey notifications'))
    push_notifications_bookkeeping = models.BooleanField(default=False, help_text=_('Receive push notifications about new financial transactions'), verbose_name=_('Push finance notifications'))

    # Per-device-type push toggles (phone = mobile/tablet, computer = desktop browsers/PWAs)
    push_phone_enabled = models.BooleanField(default=True, help_text=_('Receive push notifications on phones and tablets'), verbose_name=_('Push on phone'))
    push_computer_enabled = models.BooleanField(default=True, help_text=_('Receive push notifications on desktop computers and laptops'), verbose_name=_('Push on computer'))

    LOCATION_FIELDS = ('country', 'street', 'house_number', 'apartment_number')
    ONBOARDING_FORM_FIELDS = ('phone', 'locality', 'voivodeship', 'skills_knowledge_hobby', 'want_to_learn', 'business_active', 'job', 'why')

    @property
    def city_display(self):
        """Canonical locality name, falling back to the unresolved legacy text."""
        if self.locality_id:
            return self.locality.name
        return (self.city_legacy or '').strip()

    @property
    def form_completion_percent(self) -> int:
        profile_fields = [bool(getattr(self, f)) for f in self.ONBOARDING_FORM_FIELDS]
        try:
            user_fields = [bool(self.uid.first_name), bool(self.uid.last_name)]
        except Exception:
            user_fields = [False, False]
        all_fields = profile_fields + user_fields
        filled = sum(all_fields)
        return round(filled / len(all_fields) * 100)

    class Meta:
        verbose_name = _("Citizen")
        verbose_name_plural = _("Citizens")

    @property
    def effective_contact_method(self):
        if self.preferred_contact_method:
            return self.preferred_contact_method
        return self.ContactMethod.PHONE if self.phone else ''

    @property
    def contact_icon(self):
        return {
            self.ContactMethod.PHONE: 'fas fa-phone',
            self.ContactMethod.SMS: 'fas fa-comment-sms',
            self.ContactMethod.WHATSAPP: 'fab fa-whatsapp',
            self.ContactMethod.FACEBOOK: 'fab fa-facebook',
            self.ContactMethod.DISCORD: 'fab fa-discord',
            self.ContactMethod.TELEGRAM: 'fab fa-telegram',
            self.ContactMethod.SIGNAL: 'fab fa-signal-messenger',
        }.get(self.effective_contact_method, 'fas fa-phone')

    @property
    def contact_url(self):
        method = self.effective_contact_method
        if method == self.ContactMethod.PHONE and self.phone:
            return f'tel:{self.phone}'
        if method == self.ContactMethod.SMS and self.phone:
            return f'sms:{self.phone}'
        if method == self.ContactMethod.WHATSAPP and self.phone:
            return f'https://wa.me/{str(self.phone).lstrip("+")}'
        if method in self.LINK_CONTACT_METHODS:
            if self.contact_link:
                return self.contact_link
            if method == self.ContactMethod.SIGNAL and self.phone:
                return f'https://signal.me/#p/{self.phone}'
        return ''

    @property
    def formatted_phone(self):
        if not self.phone:
            return ''
        try:
            parsed = phonenumbers.parse(self.phone, None)
        except phonenumbers.NumberParseException:
            return self.phone
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)

    @property
    def contact_value(self):
        return self.phone if self.effective_contact_method in self.PHONE_CONTACT_METHODS else self.contact_link

    def get_effective_contact_method_display(self):
        method = self.effective_contact_method
        return dict(self.ContactMethod.choices).get(method, _('Contact'))

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse('obywatele:obywatele_szczegoly', args=[self.uid.pk])

    # https://simpleisbetterthancomplex.com/tutorial/2016/07/22/how-to-extend-django-user-model.html#onetoone
    @receiver(post_save, sender=User)
    def create_user_profile(sender, instance, created, **kwargs):
        if created:
            # no, there should be no 'self':
            Uzytkownik.objects.create(uid=instance)


class PrivateNote(models.Model):
    author = models.ForeignKey(Uzytkownik, on_delete=models.CASCADE, related_name='private_notes_authored', verbose_name=_('Author'))
    subject = models.ForeignKey(Uzytkownik, on_delete=models.CASCADE, related_name='private_notes_received', verbose_name=_('Person'))
    content = models.TextField(max_length=500, verbose_name=_('Note visible only to you'))

    class Meta:
        verbose_name = _('Note visible only to you')
        verbose_name_plural = _('Notes visible only to you')
        constraints = [models.UniqueConstraint(fields=('author', 'subject'), name='unique_private_note_author_subject')]


class CitizenActivity(models.Model):
    """Track activities related to citizens"""

    class ActivityType(models.TextChoices):
        NEW_CANDIDATE = 'new_candidate', _('New Candidate')
        USER_ACTIVATED = 'user_activated', _('User Activated')
        USER_BLOCKED = 'user_blocked', _('User Blocked')
        DELETION_REQUESTED = 'deletion_requested', _('Account deletion requested')

    uzytkownik = models.ForeignKey(Uzytkownik, on_delete=models.CASCADE, related_name='activities')
    activity_type = models.CharField(max_length=20, choices=ActivityType.choices)
    timestamp = models.DateTimeField(auto_now_add=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['-timestamp']
        indexes = [models.Index(fields=['timestamp'], name='citizen_activity_timestamp_idx'), models.Index(fields=['activity_type'], name='citizen_activity_type_idx')]

    def __str__(self):
        return f"{self.uzytkownik.uid.username}: {self.get_activity_type_display()}"


class DeletionRequest(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='deletion_request', verbose_name=_('User'))
    requested_at = models.DateTimeField(auto_now_add=True, verbose_name=_('Requested at'))
    scheduled_for = models.DateTimeField(verbose_name=_('Scheduled for'))
    reason = models.TextField(blank=True, null=True, verbose_name=_('Reason for deletion'))
    publish_after_deletion = models.BooleanField(default=False, verbose_name=_('Publish feedback after deletion'))
    publish_anonymously = models.BooleanField(default=True, verbose_name=_('Publish feedback anonymously'))

    class Meta:
        verbose_name = _('Deletion request')
        verbose_name_plural = _('Deletion requests')
        indexes = [models.Index(fields=['scheduled_for'], name='deletion_request_scheduled_idx')]

    def __str__(self):
        return f"{self.user.username} (scheduled: {self.scheduled_for.date()})"


class Rate(models.Model):
    kandydat = models.ForeignKey(Uzytkownik, on_delete=models.CASCADE, related_name='kandydat')
    obywatel = models.ForeignKey(Uzytkownik, on_delete=models.CASCADE, related_name='obywatel')
    rate = models.SmallIntegerField(null=True, default=0)

    class Meta:
        unique_together = ('kandydat', 'obywatel')
