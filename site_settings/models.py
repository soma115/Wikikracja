import os

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from site_settings.validators import validate_brand_mark_dimensions, validate_brand_mark_format, validate_branding_image_size

# Logo variants keyed by the UI theme they are shown in. A missing variant
# falls back to the other one, so a single logo still covers both themes.
BRAND_VARIANTS = ('light', 'dark')

_BRAND_MARK_VALIDATORS = [validate_branding_image_size, validate_brand_mark_dimensions, validate_brand_mark_format]
_BRAND_MARK_HELP = _('PNG with a transparent background (max 5 MB, source 64-4096 px). Resized to 1024×1024 px PNG with letterbox and converted to favicon/PWA icons on save.')


def brand_mark_field_name(variant):
    return f'brand_mark_{variant}'


class SiteParameters(models.Model):
    """Singleton holding all database-backed site configuration.

    Voteable parameter values are seeded from ``django.conf.settings`` on first
    access and can be changed through referendum. Branding is stored here as
    well because logo changes use the same referendum flow.
    """

    brand_mark_light = models.ImageField(upload_to='site_branding/', blank=True, null=True, validators=_BRAND_MARK_VALIDATORS, verbose_name=_('Brand mark for light theme'), help_text=_BRAND_MARK_HELP)
    brand_mark_dark = models.ImageField(upload_to='site_branding/', blank=True, null=True, validators=_BRAND_MARK_VALIDATORS, verbose_name=_('Brand mark for dark theme'), help_text=_BRAND_MARK_HELP)

    # Voting parameters
    wymaganych_podpisow = models.PositiveIntegerField(default=2, verbose_name=_('Required signatures'))
    czas_na_zebranie_podpisow = models.PositiveIntegerField(default=365, verbose_name=_('Time to gather signatures (days)'))
    dyskusja = models.PositiveIntegerField(default=3, verbose_name=_('Discussion period (days)'))
    czas_trwania_referendum = models.PositiveIntegerField(default=3, verbose_name=_('Referendum duration (days)'))
    # Chat settings
    archive_public_chat_room = models.PositiveIntegerField(default=9, verbose_name=_('Archive public chat room after (days)'))
    delete_public_chat_room = models.PositiveIntegerField(default=360, verbose_name=_('Delete public chat room after (days)'))
    # Citizens settings
    acceptance = models.PositiveIntegerField(default=3, verbose_name=_('Acceptance threshold'))
    delete_inactive_user_after = models.PositiveIntegerField(default=30, verbose_name=_('Delete inactive user after (days)'))
    # Group settings
    group_is_public = models.BooleanField(default=True, verbose_name=_('Group is public'))
    # Site identity
    site_name = models.CharField(max_length=255, blank=True, default='', verbose_name=_('Site name'))
    # Legacy column retained for existing databases; archive cleanup uses a fixed value.
    delete_archived_document_after = models.PositiveIntegerField(default=180, verbose_name=_('Delete archived document after (days)'))

    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        verbose_name = _('Site settings')
        verbose_name_plural = _('Site settings')

    def __str__(self):
        return 'Site Settings'

    def save(self, *args, **kwargs):
        # late import — services.py importuje PIL, niepotrzebnie ładować przy każdym ładowaniu modelu
        from site_settings.services import cleanup_brand_derivatives, normalize_brand_mark, regenerate_brand_derivatives

        # Normalizujemy do 1024×1024 px PNG PRZED super().save(), żeby na dysk trafił
        # tylko gotowy plik (unikamy kolizji nazw i podwójnego zapisu). Dotyczy to
        # wyłącznie świeżo wgranych (uncommitted) plików — znormalizowanego pliku nie
        # wolno normalizować ponownie, bo zapis pod tę samą nazwę dostałby sufiks
        # antykolizyjny i każdy save zostawiałby na dysku kolejną sierotę.
        for variant in BRAND_VARIANTS:
            field_file = getattr(self, brand_mark_field_name(variant))
            if field_file and not getattr(field_file, '_committed', True):
                old_name = field_file.name
                new_name = os.path.splitext(os.path.basename(old_name))[0] + '.png' if old_name else f'brand_mark_{variant}.png'
                setattr(self, brand_mark_field_name(variant), normalize_brand_mark(field_file, target_name=new_name))

        super().save(*args, **kwargs)

        if self.brand_mark_light or self.brand_mark_dark:
            regenerate_brand_derivatives(self)
        else:
            cleanup_brand_derivatives(self)

    def _has_variant_file(self, variant):
        field_file = getattr(self, brand_mark_field_name(variant))
        if not field_file:
            return False
        try:
            return os.path.isfile(field_file.path)
        except (ValueError, OSError) as _:
            return False

    def has_brand_mark_file(self):
        """Check that at least one brand mark variant points to a file existing on disk."""
        return any(self._has_variant_file(variant) for variant in BRAND_VARIANTS)

    def has_brand_derivatives(self):
        """Check and, when necessary, regenerate derived branding files."""
        if not (self.brand_mark_light or self.brand_mark_dark):
            return False
        favicon_path = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', 'light', 'favicon.ico')
        if os.path.isfile(favicon_path):
            return True

        from site_settings.services import regenerate_brand_derivatives

        try:
            regenerate_brand_derivatives(self)
            return os.path.isfile(favicon_path)
        except Exception:
            return False

    @classmethod
    def get(cls):
        """Return the singleton, creating it with model defaults if missing."""
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj


class QuickLink(models.Model):
    title = models.CharField(max_length=100, verbose_name=_('Title'))
    url = models.CharField(max_length=500, verbose_name=_('URL'))
    order = models.PositiveIntegerField(default=0, verbose_name=_('Order'))

    class Meta:
        ordering = ['order']
        verbose_name = _('Quick link')
        verbose_name_plural = _('Quick links')

    def __str__(self):
        return self.title
