import os
import shutil
import tempfile

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import DateTimeField, ImageField
from django.test import TestCase, override_settings

from site_settings.models import SiteParameters
from site_settings.tests.utils import make_branding_image, make_branding_png


class SiteParametersBrandingFieldsTest(TestCase):
    """Test 1 (TDD red): pola brandingowe istnieją na modelu + singleton działa."""

    def test_brand_mark_is_optional_image_field(self):
        for variant in ('light', 'dark'):
            field = SiteParameters._meta.get_field(f'brand_mark_{variant}')
            self.assertIsInstance(field, ImageField)
            self.assertTrue(field.blank)
            self.assertTrue(field.null)
            self.assertEqual(field.upload_to, 'site_branding/')

    def test_updated_at_is_auto_now_datetime(self):
        field = SiteParameters._meta.get_field('updated_at')
        self.assertIsInstance(field, DateTimeField)
        self.assertTrue(field.auto_now)

    def test_singleton_get_returns_settings_with_empty_branding_and_timestamp(self):
        ss = SiteParameters.get()
        # warianty brand_mark są opcjonalne, na świeżym singletonie są puste
        self.assertFalse(bool(ss.brand_mark_light))
        self.assertFalse(bool(ss.brand_mark_dark))
        # updated_at musi być ustawiony automatycznie przez auto_now przy create
        self.assertIsNotNone(ss.updated_at)


class SiteParametersBrandingSizeValidatorTest(TestCase):
    """Test 2 (TDD red): walidator rozmiaru pliku — limit 5 MB dla pól brandingowych."""

    LIMIT_BYTES = 5 * 1024 * 1024  # 5 MB

    def test_validator_rejects_file_just_over_5mb(self):
        from site_settings.validators import validate_branding_image_size

        big_file = SimpleUploadedFile('big.png', b'x' * (self.LIMIT_BYTES + 1), content_type='image/png')
        with self.assertRaises(ValidationError):
            validate_branding_image_size(big_file)

    def test_validator_accepts_file_at_exactly_5mb(self):
        from site_settings.validators import validate_branding_image_size

        ok_file = SimpleUploadedFile('ok.png', b'x' * self.LIMIT_BYTES, content_type='image/png')
        # boundary inclusive — nie powinno rzucać
        validate_branding_image_size(ok_file)

    def test_brand_mark_field_has_size_validator_attached(self):
        from site_settings.validators import validate_branding_image_size

        for variant in ('light', 'dark'):
            field = SiteParameters._meta.get_field(f'brand_mark_{variant}')
            self.assertIn(validate_branding_image_size, field.validators)


class SiteParametersBrandingDimensionsValidatorTest(TestCase):
    """Test 3 (TDD red): walidator wymiarów źródła — rozsądny zakres 64-4096 px."""

    def test_validator_accepts_minimum_source_64px(self):
        from site_settings.validators import validate_brand_mark_dimensions

        validate_brand_mark_dimensions(make_branding_png(64, 64))

    def test_validator_accepts_maximum_source_4096px(self):
        from site_settings.validators import validate_brand_mark_dimensions

        validate_brand_mark_dimensions(make_branding_png(4096, 4096))

    def test_validator_accepts_large_non_square_rectangle(self):
        from site_settings.validators import validate_brand_mark_dimensions

        # prostokąt 4096×500: longest=4096, akceptowany — zostanie przeskalowany do 1024×1024
        validate_brand_mark_dimensions(make_branding_png(4096, 500))

    def test_validator_rejects_too_small_image(self):
        from site_settings.validators import validate_brand_mark_dimensions

        with self.assertRaises(ValidationError) as ctx:
            validate_brand_mark_dimensions(make_branding_png(63, 63))
        self.assertEqual(ctx.exception.code, 'branding_too_small')

    def test_validator_rejects_too_large_image(self):
        from site_settings.validators import validate_brand_mark_dimensions

        with self.assertRaises(ValidationError) as ctx:
            validate_brand_mark_dimensions(make_branding_png(4097, 4097))
        self.assertEqual(ctx.exception.code, 'branding_too_large')

    def test_brand_mark_field_has_dimensions_validator_attached(self):
        from site_settings.validators import validate_brand_mark_dimensions

        for variant in ('light', 'dark'):
            field = SiteParameters._meta.get_field(f'brand_mark_{variant}')
            self.assertIn(validate_brand_mark_dimensions, field.validators)


class SiteParametersBrandMarkFormatValidatorTest(TestCase):
    """Test: walidator akceptuje PNG/JPEG/WebP/GIF — pipeline konwertuje do PNG."""

    def test_validator_accepts_png(self):
        from site_settings.validators import validate_brand_mark_format

        validate_brand_mark_format(make_branding_image('PNG'))

    def test_validator_accepts_jpeg(self):
        from site_settings.validators import validate_brand_mark_format

        validate_brand_mark_format(make_branding_image('JPEG'))

    def test_validator_accepts_webp(self):
        from site_settings.validators import validate_brand_mark_format

        validate_brand_mark_format(make_branding_image('WEBP'))

    def test_validator_accepts_gif(self):
        from site_settings.validators import validate_brand_mark_format

        validate_brand_mark_format(make_branding_image('GIF'))

    def test_validator_rejects_unreadable_file(self):
        from site_settings.validators import validate_brand_mark_format

        with self.assertRaises(ValidationError) as ctx:
            validate_brand_mark_format(SimpleUploadedFile('test.txt', b'not an image', content_type='text/plain'))
        self.assertEqual(ctx.exception.code, 'branding_image_unreadable')

    def test_brand_mark_field_has_format_validator_attached(self):
        from site_settings.validators import validate_brand_mark_format

        for variant in ('light', 'dark'):
            field = SiteParameters._meta.get_field(f'brand_mark_{variant}')
            self.assertIn(validate_brand_mark_format, field.validators)


class SiteParametersBrandingDerivativesTest(TestCase):
    """Test 4 (TDD red): po zapisie brand_mark Pillow generuje derivatives faviconu/PWA."""

    def setUp(self):
        self.tmp_media = tempfile.mkdtemp(prefix='wikikracja_test_media_')
        self.override = override_settings(MEDIA_ROOT=self.tmp_media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.tmp_media, ignore_errors=True)

    def _save_brand_mark(self, size: int = 1024, variant: str = 'light') -> SiteParameters:
        ss = SiteParameters.get()
        setattr(ss, f'brand_mark_{variant}', make_branding_png(size, color=(255, 0, 0, 255)))
        ss.save()
        return ss

    def test_save_creates_favicon_ico(self):
        self._save_brand_mark()
        path = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', 'light', 'favicon.ico')
        self.assertTrue(os.path.exists(path), f'favicon.ico not generated at {path}')

    def test_save_creates_apple_touch_icon_180x180(self):
        from PIL import Image

        self._save_brand_mark()
        path = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', 'light', 'apple-touch-icon.png')
        self.assertTrue(os.path.exists(path))
        with Image.open(path) as img:
            self.assertEqual(img.size, (180, 180))

    def test_save_creates_pwa_icon_192x192(self):
        from PIL import Image

        self._save_brand_mark()
        path = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', 'light', 'icon-192.png')
        self.assertTrue(os.path.exists(path))
        with Image.open(path) as img:
            self.assertEqual(img.size, (192, 192))

    def test_save_creates_pwa_icon_512x512(self):
        from PIL import Image

        self._save_brand_mark()
        path = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', 'light', 'icon-512.png')
        self.assertTrue(os.path.exists(path))
        with Image.open(path) as img:
            self.assertEqual(img.size, (512, 512))

    def test_save_without_brand_mark_does_not_create_derivatives(self):
        ss = SiteParameters.get()
        ss.save()
        derived_dir = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived')
        has_files = os.path.exists(derived_dir) and bool(os.listdir(derived_dir))
        self.assertFalse(has_files, 'derived dir should be empty without brand_mark')


class SiteParametersBrandingNormalizationTest(TestCase):
    """Test: po zapisie brand_mark jest zawsze normalizowany do 1024×1024 PNG."""

    def setUp(self):
        self.tmp_media = tempfile.mkdtemp(prefix='wikikracja_test_media_')
        self.override = override_settings(MEDIA_ROOT=self.tmp_media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.tmp_media, ignore_errors=True)

    def test_save_normalizes_small_image_to_1024(self):
        from PIL import Image

        ss = SiteParameters.get()
        ss.brand_mark_light = make_branding_png(300, 200, color=(255, 0, 0, 255))
        ss.save()
        with Image.open(ss.brand_mark_light.path) as img:
            self.assertEqual(img.size, (1024, 1024))
            self.assertEqual(img.format, 'PNG')

    def test_save_normalizes_jpeg_to_png(self):
        from PIL import Image

        ss = SiteParameters.get()
        ss.brand_mark_light = make_branding_image('JPEG', 3000, 2000)
        ss.save()
        with Image.open(ss.brand_mark_light.path) as img:
            self.assertEqual(img.size, (1024, 1024))
            self.assertEqual(img.format, 'PNG')

    def test_save_letterboxes_wide_brand_mark_to_square(self):
        from PIL import Image

        ss = SiteParameters.get()
        ss.brand_mark_light = make_branding_png(1024, 500, color=(255, 0, 0, 255))
        ss.save()
        with Image.open(ss.brand_mark_light.path) as img:
            self.assertEqual(img.size, (1024, 1024))

    def test_save_letterboxes_tall_brand_mark_to_square(self):
        from PIL import Image

        ss = SiteParameters.get()
        ss.brand_mark_light = make_branding_png(600, 1024, color=(255, 0, 0, 255))
        ss.save()
        with Image.open(ss.brand_mark_light.path) as img:
            self.assertEqual(img.size, (1024, 1024))


class SiteParametersDualVariantDerivativesTest(TestCase):
    """Warianty light/dark generują niezależne derivatives; brakujący wariant dziedziczy po drugim (fallback)."""

    def setUp(self):
        self.tmp_media = tempfile.mkdtemp(prefix='wikikracja_test_media_')
        self.override = override_settings(MEDIA_ROOT=self.tmp_media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.tmp_media, ignore_errors=True)

    def _derived_pixel(self, variant, filename='icon-192.png', xy=(96, 96)):
        from PIL import Image

        path = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', variant, filename)
        with Image.open(path) as img:
            return img.convert('RGBA').getpixel(xy)

    def test_light_only_variant_generates_dark_derivatives_as_fallback(self):
        ss = SiteParameters.get()
        ss.brand_mark_light = make_branding_png(1024, color=(255, 0, 0, 255))
        ss.save()

        dark_dir = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', 'dark')
        self.assertTrue(os.path.isfile(os.path.join(dark_dir, 'favicon.ico')))
        # fallback: dark derivatives pochodzą z jasnego wariantu (czerwony)
        self.assertEqual(self._derived_pixel('dark'), (255, 0, 0, 255))

    def test_dark_only_variant_generates_light_derivatives_as_fallback(self):
        ss = SiteParameters.get()
        ss.brand_mark_dark = make_branding_png(1024, color=(0, 0, 255, 255))
        ss.save()

        light_dir = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', 'light')
        self.assertTrue(os.path.isfile(os.path.join(light_dir, 'favicon.ico')))
        self.assertEqual(self._derived_pixel('light'), (0, 0, 255, 255))

    def test_both_variants_generate_independent_derivatives(self):
        ss = SiteParameters.get()
        ss.brand_mark_light = make_branding_png(1024, color=(255, 0, 0, 255))
        ss.brand_mark_dark = make_branding_png(1024, color=(0, 0, 255, 255))
        ss.save()

        self.assertEqual(self._derived_pixel('light'), (255, 0, 0, 255))
        self.assertEqual(self._derived_pixel('dark'), (0, 0, 255, 255))

    def test_replacing_one_variant_keeps_the_other(self):
        ss = SiteParameters.get()
        ss.brand_mark_light = make_branding_png(1024, color=(255, 0, 0, 255))
        ss.save()

        ss.refresh_from_db()
        ss.brand_mark_dark = make_branding_png(1024, color=(0, 0, 255, 255))
        ss.save()

        ss.refresh_from_db()
        self.assertTrue(bool(ss.brand_mark_light))
        self.assertTrue(bool(ss.brand_mark_dark))
        self.assertEqual(self._derived_pixel('light'), (255, 0, 0, 255))
        self.assertEqual(self._derived_pixel('dark'), (0, 0, 255, 255))

    def test_cleanup_removes_legacy_flat_and_variant_derivatives(self):
        from site_settings.services import cleanup_brand_derivatives

        ss = SiteParameters.get()
        ss.brand_mark_light = make_branding_png(1024, color=(255, 0, 0, 255))
        ss.save()
        legacy = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', 'favicon.ico')
        with open(legacy, 'wb') as f:
            f.write(b'legacy')

        cleanup_brand_derivatives(ss)

        self.assertFalse(os.path.exists(legacy))
        for variant in ('light', 'dark'):
            self.assertFalse(os.path.exists(os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', variant, 'favicon.ico')))
