import base64
import json
import logging
import mimetypes
from os import getenv, path

import firebase_admin
from django.utils.translation import gettext_lazy
from dotenv import load_dotenv
from firebase_admin import credentials

from zzz.settings_base import BASE_DIR, DATABASES  # noqa: F401

log = logging.getLogger(__name__)

# Register additional MIME types not recognized by default
mimetypes.add_type('image/webp', '.webp')


def env_bool(name, default=False):
    value = getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "t", "yes", "y", "on")


def env_int(name, default):
    value = getenv(name)
    if value is None or value == "":
        return default
    return int(value)


def env_list(name, default=None, sep=","):
    value = getenv(name)
    if value is None:
        return default if default is not None else []
    parts = [p.strip() for p in value.split(sep)]
    return [p for p in parts if p]


STATIC_ROOT = path.join(BASE_DIR, 'static')
STATIC_URL = '/static/'
MEDIA_URL = '/media/'
MEDIA_ROOT = path.join(BASE_DIR, 'media')
_leaflet_static_dir = BASE_DIR / 'node_modules' / 'leaflet' / 'dist'
_htmx_static_dir = BASE_DIR / 'node_modules' / 'htmx.org' / 'dist'
STATICFILES_DIRS = [str(d) for d in (_leaflet_static_dir, _htmx_static_dir) if d.is_dir()]

load_dotenv(path.join(BASE_DIR, '.env'))

# LiveKit credentials are optional locally; the voice room is unavailable until
# all three values are configured.
LIVEKIT_URL = getenv('LIVEKIT_URL', '').strip()
LIVEKIT_API_URL = getenv('LIVEKIT_API_URL', '').strip()
LIVEKIT_API_KEY = getenv('LIVEKIT_API_KEY', '').strip()
LIVEKIT_API_SECRET = getenv('LIVEKIT_API_SECRET', '').strip()
# Unique logical Wikikracja instance number. All pods for one deployment share it.
LIVEKIT_INSTANCE_NUMBER = getenv('LIVEKIT_INSTANCE_NUMBER', '').strip()

# Meeting transcription (NVIDIA Riva ASR NIM, e.g. Parakeet RNNT). Optional:
# without ASR_NIM_URL/ASR_NIM_GRPC_TARGET the transcription toggle stays disabled.
# HTTP REST path (self-hosted NIM, port 9000):
ASR_NIM_URL = getenv('ASR_NIM_URL', '').strip().rstrip('/')
# gRPC path (hosted NVIDIA API, e.g. grpc.nvcf.nvidia.com:443):
ASR_NIM_GRPC_TARGET = getenv('ASR_NIM_GRPC_TARGET', '').strip()
# Function id metadata required by the hosted NVIDIA endpoint (see the model's
# "Try API" snippet on build.nvidia.com).
ASR_NIM_FUNCTION_ID = getenv('ASR_NIM_FUNCTION_ID', '').strip()
ASR_NIM_API_KEY = getenv('ASR_NIM_API_KEY', '').strip()
ASR_LANGUAGE = getenv('ASR_LANGUAGE', 'multi').strip() or 'multi'
# ElevenLabs Scribe speech-to-text (hosted REST API). When the key is set it
# takes precedence over the NVIDIA gRPC path — Scribe accepts a language hint
# (`pl` etc.), unlike the auto-detect-only NVIDIA endpoint.
ELEVENLABS_API_KEY = getenv('ELEVENLABS_API_KEY', '').strip()
ELEVENLABS_STT_MODEL = getenv('ELEVENLABS_STT_MODEL', 'scribe_v1').strip() or 'scribe_v1'
# Debug aid: keep uploaded audio segments instead of deleting them after
# transcription (files land in MEDIA_ROOT/transkrypcje/).
ASR_KEEP_SEGMENTS = env_bool('ASR_KEEP_SEGMENTS', False)

# NVIDIA Chat Completions used by nightly transcript smoothing and analysis. Optional:
# without NVIDIA_API_KEY the analysis command exits without calling the API.
NVIDIA_API_KEY = getenv('NVIDIA_API_KEY', '').strip()
NVIDIA_LLM_URL = getenv('NVIDIA_LLM_URL', 'https://integrate.api.nvidia.com/v1/chat/completions').strip()
NVIDIA_LLM_MODEL = getenv('NVIDIA_LLM_MODEL', 'nvidia/nemotron-3.5-lightning-30b-a3b').strip()
NVIDIA_LLM_TIMEOUT_SECONDS = env_int('NVIDIA_LLM_TIMEOUT_SECONDS', 180)
NVIDIA_LLM_POLL_INTERVAL_SECONDS = env_int('NVIDIA_LLM_POLL_INTERVAL_SECONDS', 2)
NVIDIA_LLM_MAX_TOKENS = env_int('NVIDIA_LLM_MAX_TOKENS', 8192)

# Microphone capture defaults for the citizens voice room, sent to the browser
# with the LiveKit token (see docs/AUDIO.md for what each switch does).
CITIZENS_AUDIO_CAPTURE_OPTIONS = {
    'echoCancellation': env_bool('CITIZENS_AUDIO_ECHO_CANCELLATION', True),
    'noiseSuppression': env_bool('CITIZENS_AUDIO_NOISE_SUPPRESSION', True),
    'voiceIsolation': env_bool('CITIZENS_AUDIO_VOICE_ISOLATION', True),
    'autoGainControl': env_bool('CITIZENS_AUDIO_AUTO_GAIN_CONTROL', True),
    'channelCount': env_int('CITIZENS_AUDIO_CHANNEL_COUNT', 1),
    'googEchoCancellation': env_bool('CITIZENS_AUDIO_GOOG_ECHO_CANCELLATION', True),
    'googNoiseSuppression': env_bool('CITIZENS_AUDIO_GOOG_NOISE_SUPPRESSION', True),
    'googHighpassFilter': env_bool('CITIZENS_AUDIO_GOOG_HIGHPASS_FILTER', True),
    'googNoiseSuppression2': env_bool('CITIZENS_AUDIO_GOOG_NOISE_SUPPRESSION2', True),
    'googDAEchoCancellation': env_bool('CITIZENS_AUDIO_GOOG_DA_ECHO_CANCELLATION', True),
}

# Keep Django and sqlite_maintenance.py on the same database path in containers.
DATABASES['default']['NAME'] = getenv('SQLITE_DATABASE_PATH', str(BASE_DIR / 'db' / 'db.sqlite3'))

DEBUG = env_bool("DEBUG", False)
DEBUG_TOOLBAR = env_bool("DEBUG_TOOLBAR", False)
SITE_PROTOCOL = "http" if DEBUG else "https"

DEFAULT_MAP_TILES_URL = 'https://tiles.stadiamaps.com/tiles/alidade_smooth/{z}/{x}/{y}{r}.png' if DEBUG else 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
DEFAULT_MAP_TILES_ATTRIBUTION = (
    '&copy; <a href="https://stadiamaps.com/attribution/">Stadia Maps</a> &copy; '
    '<a href="https://openmaptiles.org/">OpenMapTiles</a> &copy; '
    '<a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
    if DEBUG
    else '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
)
MAP_TILES_URL = getenv('MAP_TILES_URL', DEFAULT_MAP_TILES_URL)
MAP_TILES_ATTRIBUTION = getenv('MAP_TILES_ATTRIBUTION', DEFAULT_MAP_TILES_ATTRIBUTION)
MAP_GEOCODER_URL = getenv('MAP_GEOCODER_URL', 'https://nominatim.openstreetmap.org/search')
MAP_GEOCODER_USER_AGENT = getenv('MAP_GEOCODER_USER_AGENT', 'Wikikracja/1.0 (community map)')
MAP_GEOCODING_ENABLED = env_bool('MAP_GEOCODING_ENABLED', False)

SECRET_KEY = getenv("SECRET_KEY")
SECRET_KEY_FALLBACKS = env_list('SECRET_KEY_FALLBACKS', default=[])
if not SECRET_KEY:
    if DEBUG:
        # Generate a random key for development
        import secrets

        SECRET_KEY = secrets.token_urlsafe(50)
    else:
        raise RuntimeError("SECRET_KEY is required when DEBUG is False")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# Canonical domain redirect: any host in DOMAIN_ALIASES is permanently
# redirected to SITE_DOMAIN. Strict list, no regex matching.
SITE_DOMAIN = getenv("SITE_DOMAIN", "")
SITE_NAME = getenv("SITE_NAME") or SITE_DOMAIN
DOMAIN_ALIASES = env_list("DOMAIN_ALIASES", default=[])
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", default=["http://localhost", "http://127.0.0.1"])
INTERNAL_IPS = ['127.0.0.1', '192.168.1.3', '192.168.178.79', '10.1.77.31', '10.0.0.0/8']

CSRF_COOKIE_SECURE = False if DEBUG else True
CSRF_COOKIE_SAMESITE = getenv("CSRF_COOKIE_SAMESITE", "Lax")

# Session cookie settings - must match CSRF settings for WebSocket to work
SESSION_COOKIE_SECURE = False if DEBUG else True
SESSION_COOKIE_SAMESITE = getenv("SESSION_COOKIE_SAMESITE", "Lax")
# SESSION_COOKIE_HTTPONLY = True

# Reverse proxy configuration (required when behind Traefik/nginx)
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True

TIME_ZONE = getenv("TIME_ZONE", "Europe/Warsaw")
LANGUAGE_CODE = getenv("LANGUAGE_CODE", "pl")

SITE_ID = 1
USE_I18N = True
USE_L10N = True
USE_TZ = True
LOCALE_PATHS = (path.join(BASE_DIR, 'locale'),)
DATE_FORMAT = "Y-m-d"

CRISPY_ALLOWED_TEMPLATE_PACKS = "tw"
CRISPY_TEMPLATE_PACK = 'tw'
ASGI_APPLICATION = 'zzz.routing.application'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
ROOT_URLCONF = 'zzz.urls'

if DEBUG:
    ASGI_THREADS = 1


LANGUAGES = (('en', gettext_lazy('English')), ('pl', gettext_lazy('Polish')))

SESSION_EXPIRE_AT_BROWSER_CLOSE = env_bool("SESSION_EXPIRE_AT_BROWSER_CLOSE", False)
SESSION_COOKIE_AGE = env_int("SESSION_COOKIE_AGE", 60 * 60 * 24 * 90)  # default 90 days
REMEMBER_ME_DAYS = env_int("REMEMBER_ME_DAYS", 90)
REMEMBER_ME_COOKIE_AGE = env_int("REMEMBER_ME_COOKIE_AGE", 60 * 60 * 24 * REMEMBER_ME_DAYS)

PRESENCE_GREEN_MINUTES = env_int("PRESENCE_GREEN_MINUTES", 15)
PRESENCE_YELLOW_DAYS = env_int("PRESENCE_YELLOW_DAYS", 7)

REDIS_HOST = getenv("REDIS_HOST", "redis://redis:6379/1")
REDIS_CHANNEL_PREFIX = getenv("REDIS_CHANNEL_PREFIX", "wikikracja-default")
DIGEST_EMAIL_QUEUE_ENABLED = env_bool("DIGEST_EMAIL_QUEUE_ENABLED", False)
NOTIFICATION_BROADCAST_QUEUE_ENABLED = env_bool("NOTIFICATION_BROADCAST_QUEUE_ENABLED", False)
PAYMENT_REMINDER_QUEUE_ENABLED = env_bool("PAYMENT_REMINDER_QUEUE_ENABLED", False)
CHANNEL_LAYERS = {'default': {'BACKEND': 'channels_redis.core.RedisChannelLayer', 'CONFIG': {'hosts': [REDIS_HOST], 'prefix': REDIS_CHANNEL_PREFIX}}}

CACHES = {'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': REDIS_HOST}}
NOTIFICATION_THROTTLE_SECONDS = env_int("NOTIFICATION_THROTTLE_SECONDS", 90 * 60)

UPLOAD_IMAGE_MAX_SIZE_MB = env_int("UPLOAD_IMAGE_MAX_SIZE_MB", 15)
UPLOAD_ATTACHMENT_MAX_SIZE_MB = env_int("UPLOAD_ATTACHMENT_MAX_SIZE_MB", 15)

# ZMIANA 5: maksymalna długość wiadomości czatu (konfigurowalna)
MESSAGE_MAX_LENGTH = env_int("MESSAGE_MAX_LENGTH", 1500)
DATA_UPLOAD_MAX_MEMORY_SIZE = env_int("DATA_UPLOAD_MAX_MEMORY_SIZE", 10485760)

# X_FRAME_OPTIONS = 'SAMEORIGIN'
# X_FRAME_OPTIONS = 'ALLOW'
# Na produkcji jest:
X_FRAME_OPTIONS = 'DENY'
# Dlaczego?

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'obywatele.middleware.CanonicalDomainMiddleware',  # redirect aliases -> SITE_DOMAIN
    'whitenoise.middleware.WhiteNoiseMiddleware',  # above all other middleware apart from Django’s SecurityMiddleware
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'obywatele.middleware.UserLanguageMiddleware',
    'obywatele.middleware.UpdateLastSeenMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.sites.middleware.CurrentSiteMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    # 'django.middleware.clickjacking.XFrameOptionsMiddleware',  # disabled; configure X-Frame-Options in reverse proxy
    # Na produkcji w nginx dodać:
    # add_header X-Frame-Options SAMEORIGIN;
    # albo w settings.py:
    # X_FRAME_OPTIONS = 'SAMEORIGIN'
    # X_FRAME_OPTIONS = 'ALLOW'
    # XS_SHARING_ALLOWED_METHODS = ['POST','GET','OPTIONS', 'PUT', 'DELETE']
    'allauth.account.middleware.AccountMiddleware',
]

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [path.join(BASE_DIR, 'templates'), path.join(BASE_DIR, 'templates', 'allauth')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'django.template.context_processors.media',
                'zzz.context_processors.footer',
                'zzz.context_processors.site_name',
                'site_settings.context_processors.branding',
                'zzz.context_processors.group_is_public',
                'zzz.context_processors.unread_count',
                'zzz.context_processors.upload_limits',
                'zzz.context_processors.presence_thresholds',
                'home.navigation.get_navigation_context',
            ],
            'debug': False,
        },
    }
]

AUTHENTICATION_BACKENDS = ['obywatele.auth_backends.CaseInsensitiveEmailBackend', 'django.contrib.auth.backends.ModelBackend', 'allauth.account.auth_backends.AuthenticationBackend']

INSTALLED_APPS = [
    'core.apps.CoreConfig',
    'zzz.apps.SchedulerConfig',
    'daphne',
    'channels',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.sites',
    'django.contrib.messages',
    'allauth',
    'allauth.account',
    # 'allauth.socialaccount',
    'django.contrib.staticfiles',
    'crispy_forms',
    'tinymce',
    'obywatele',
    'glosowania',
    'bookkeeping',
    'resources.apps.ResourcesConfig',
    'chat',
    'home',
    'categories',
    'board',
    'meetings',
    'events',
    'tasks',
    'ankiety',
    'captcha',
    'push_notifications',
    'site_settings',
]

if DEBUG:
    INSTALLED_APPS = [*INSTALLED_APPS, 'django_extensions', 'django_browser_reload', "django_watchfiles"]
    MIDDLEWARE = [*MIDDLEWARE, 'django_browser_reload.middleware.BrowserReloadMiddleware']

    if DEBUG_TOOLBAR:
        INSTALLED_APPS = [*INSTALLED_APPS, 'debug_toolbar']
        MIDDLEWARE = ['debug_toolbar.middleware.DebugToolbarMiddleware', *MIDDLEWARE]

# LOGGING_DESTINATION: 'console' (default) or 'file'
# When 'file', logs are written to LOG_FILE (default: /var/log/wiki.log)
LOGGING_DESTINATION = getenv("LOGGING_DESTINATION", "console")
LOG_FILE = getenv("LOG_FILE", "/var/log/wiki.log")
LOG_LEVEL = getenv("LOG_LEVEL", "DEBUG" if DEBUG else "INFO").strip().upper()
if LOG_LEVEL not in {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"}:
    raise RuntimeError("LOG_LEVEL must be one of: CRITICAL, ERROR, WARNING, INFO, DEBUG, NOTSET")
_log_to_file = LOGGING_DESTINATION == "file"
_active_handler = "file" if _log_to_file else "console"

# Just for suppressing "Using selector: EpollSelector"
logging.getLogger('urllib3.connectionpool').setLevel(logging.ERROR)


class CancelledErrorFilter(logging.Filter):
    """Filter to suppress asyncio CancelledError logs from normal client disconnects."""

    def filter(self, record):
        # Suppress only the specific CancelledError message from asyncio
        if record.name == 'asyncio' and 'CancelledError' in record.getMessage():
            return False
        return True


LOGGING_HANDLERS = {'console': {'level': LOG_LEVEL, 'class': 'logging.StreamHandler', 'formatter': 'verbose', 'stream': 'ext://sys.stdout', 'filters': ['cancelled_error_filter']}}
if _log_to_file:
    LOGGING_HANDLERS['file'] = {'level': LOG_LEVEL, 'class': 'logging.FileHandler', 'filename': LOG_FILE, 'formatter': 'verbose', 'filters': ['cancelled_error_filter']}

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'verbose': {'format': '%(asctime)s %(levelname)s %(name)s %(message)s', 'datefmt': '%D %H:%M:%S'}},
    'filters': {'cancelled_error_filter': {'()': CancelledErrorFilter}},
    'handlers': LOGGING_HANDLERS,
    'loggers': {
        '': {'handlers': [_active_handler], 'level': LOG_LEVEL},
        # Urls:
        'django.channels.server': {'handlers': [_active_handler], 'level': 'ERROR'},
        'apscheduler.executors.default': {'handlers': [_active_handler], 'level': 'WARNING', 'propagate': False},
        'watchfiles.main': {'handlers': [_active_handler], 'level': 'WARNING', 'propagate': False},
    },
}

# Allow complete LOGGING override via JSON environment variable
LOGGING_JSON = getenv("LOGGING_JSON")
if LOGGING_JSON:
    try:
        LOGGING = json.loads(LOGGING_JSON)
    except json.JSONDecodeError as e:
        err = "LOGGING_JSON contains invalid JSON: " + LOGGING_JSON + " Stack: " + e.args[0]
        log.error(err)
        raise RuntimeError(err) from None

EMAIL_BACKEND = getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = getenv("EMAIL_HOST", "")
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
EMAIL_HOST_USER = getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = getenv("EMAIL_HOST_PASSWORD", "")
SERVER_EMAIL = getenv("SERVER_EMAIL", "")
DEFAULT_FROM_EMAIL = getenv("DEFAULT_FROM_EMAIL", SERVER_EMAIL)
EMAIL_SEND_DELAY_SECONDS = env_int("EMAIL_SEND_DELAY_SECONDS", 2)

if not DEBUG and EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend":
    missing = []
    if not EMAIL_HOST:
        missing.append("EMAIL_HOST")
    if not EMAIL_HOST_USER:
        missing.append("EMAIL_HOST_USER")
    if not EMAIL_HOST_PASSWORD:
        missing.append("EMAIL_HOST_PASSWORD")
    if missing:
        raise RuntimeError("SMTP email is enabled but required settings are missing: " + ", ".join(missing))

#########################
# AllAuth Configuration #
#########################
# CRITICAL: Custom signup form and adapter for Wikikracja onboarding flow
ACCOUNT_FORMS = {
    'signup': 'obywatele.forms.CustomSignupForm'  # Custom form: email + captcha only
}
ACCOUNT_ADAPTER = 'obywatele.adapter.CustomAccountAdapter'  # Handles session and redirects
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/login/'

# CRITICAL: Redirect to onboarding form immediately after signup
# Without this, users get stuck or redirected to wrong pages
ACCOUNT_SIGNUP_REDIRECT_URL = '/obywatele/onboarding/'
ACCOUNT_RATE_LIMITS = {'login_failed': '5/m', 'confirm_email': '5/m'}
ACCOUNT_INACTIVE_REDIRECT_URL = '/obywatele/onboarding/'
ACCOUNT_LOGIN_METHODS = set(env_list("ACCOUNT_LOGIN_METHODS", default=["email"]))
ACCOUNT_LOGIN_BY_CODE_ENABLED = True
ACCOUNT_LOGIN_BY_CODE_FORMAT = {"length": 6}
ACCOUNT_SIGNUP_FIELDS = ['email*', 'password1*']  # , 'password2*'*/]
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_CHANGE_EMAIL = True
# CRITICAL: Email verification settings for onboarding flow
ACCOUNT_EMAIL_VERIFICATION = 'mandatory'  # Must verify email to continue
ACCOUNT_CONFIRM_EMAIL_ON_GET = True  # Allow GET requests for email confirmation
ACCOUNT_EMAIL_CONFIRMATION_ANONYMOUS_REDIRECT_URL = '/obywatele/onboarding/'  # After email confirmation
ACCOUNT_EMAIL_CONFIRMATION_AUTHENTICATED_REDIRECT_URL = '/obywatele/onboarding/'  # Same for logged in
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 7  # IMPORTANT: Links valid for 7 days (prevents "expired" errors)
ACCOUNT_PASSWORD_MIN_LENGTH = 8
# ACCOUNT_RATE_LIMITS = True  # doesn't work despite documentation
RATE_LIMITS = 5  # at least doesn't break signup
ACCOUNT_SESSION_REMEMBER = True  # Controls the life time of the session. Set to None to ask the user ("Remember me?"), False to not remember, and True to always remember.
ACCOUNT_SIGNUP_PASSWORD_VERIFICATION = False
ACCOUNT_SIGNUP_PASSWORD_GENERATION = True  # Auto-generate passwords for signup

# Captcha https://django-simple-captcha.readthedocs.io/en/latest/advanced.html
CAPTCHA_FONT_SIZE = 40
CAPTCHA_IMAGE_SIZE = (170, 50)
CAPTCHA_CHALLENGE_FUNCT = 'captcha.helpers.random_char_challenge'
# CAPTCHA_CHALLENGE_FUNCT = 'captcha.helpers.math_challenge'
CAPTCHA_LENGTH = 3
CAPTCHA_TIMEOUT = 2
CAPTCHA_ANIMATED = True

#########################
# WhiteNoise Configuration
#########################
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        # In development: serve source files directly via finders (no hashing, no collectstatic needed)
        # In production: compress + hash for optimal caching
        "BACKEND": ("django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG else "whitenoise.storage.CompressedStaticFilesStorage")
    },
}
WHITENOISE_AUTOREFRESH = DEBUG
WHITENOISE_USE_FINDERS = DEBUG
WHITENOISE_MAX_AGE = 28800  # 8 hours
# Don't let WhiteNoise handle /media/ URLs - Django will serve them
WHITENOISE_STATIC_PREFIX = '/static/'
WHITENOISE_KEEP_ONLY_HASHED_FILES = False
WHITENOISE_MANIFEST_STRICT = False  # Allow missing manifest in dev mode

DEBUG_SKIP_AUTH = env_bool("DEBUG_SKIP_AUTH", False)

(BASE_DIR / "media" / "uploads").mkdir(parents=True, exist_ok=True)

#########################
# Push Notifications Configuration
#########################


def _clean_env_value(value: str) -> str:
    if not value:
        return value
    return value.strip().strip('"').strip("'")


def _normalize_service_account_key(data: dict) -> dict:
    """Ensure private_key has real newlines, not escaped \\n strings."""
    if "private_key" in data and isinstance(data["private_key"], str):
        # First convert literal \\n (two chars) to real newlines, then normalize line endings.
        key = data["private_key"].replace("\\n", "\n").replace("\r\n", "\n")
        data["private_key"] = key
    return data


def _load_firebase_credentials():
    """Load Firebase service account credentials from various formats:
    - FIREBASE_CERT_PATH / GOOGLE_APPLICATION_CREDENTIALS: path to JSON file
    - FIREBASE_CERT_JSON: raw JSON string (e.g. pasted into .env or secret)
    - FIREBASE_CERT_BASE64: base64-encoded JSON string
    """
    cert_path = getenv('FIREBASE_CERT_PATH', '')
    google_app_creds = getenv('GOOGLE_APPLICATION_CREDENTIALS', '')
    cert_json = getenv('FIREBASE_CERT_JSON', '')
    cert_b64 = getenv('FIREBASE_CERT_BASE64', '')

    # 1) base64-encoded JSON
    if cert_b64:
        try:
            raw = base64.b64decode(cert_b64).decode('utf-8')
            data = json.loads(raw)
            logging.info("Firebase credentials loaded from FIREBASE_CERT_BASE64")
            return credentials.Certificate(_normalize_service_account_key(data))
        except Exception as e:
            logging.warning(f"FIREBASE_CERT_BASE64 decoding failed: {e}")

    # 2) raw JSON string
    if cert_json:
        try:
            data = json.loads(cert_json)
            logging.info("Firebase credentials loaded from FIREBASE_CERT_JSON")
            return credentials.Certificate(_normalize_service_account_key(data))
        except Exception as e:
            logging.warning(f"FIREBASE_CERT_JSON parsing failed: {e}")

    # 3) paths - may also be JSON strings if someone pasted the JSON into the env var
    for name, value in (('FIREBASE_CERT_PATH', cert_path), ('GOOGLE_APPLICATION_CREDENTIALS', google_app_creds)):
        if not value:
            continue

        # It looks like a JSON string (someone pasted the whole file content)
        if value.strip().startswith('{'):
            try:
                data = json.loads(value)
                logging.info(f"Firebase credentials loaded from {name} as JSON string")
                return credentials.Certificate(_normalize_service_account_key(data))
            except Exception as e:
                logging.warning(f"{name} looked like JSON but failed to parse: {e}")

        # Treat as file path
        if path.exists(value):
            try:
                with open(value, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                logging.info(f"Firebase credentials loaded from {name} file: {value}")
                return credentials.Certificate(_normalize_service_account_key(data))
            except Exception as e:
                logging.warning(f"Failed to load Firebase credentials from {name}={value}: {e}")

    return None


# Check if already initialized
try:
    firebase_admin.get_app()
except ValueError:
    # Not initialized yet
    firebase_creds = _load_firebase_credentials()
    if firebase_creds:
        firebase_admin.initialize_app(credential=firebase_creds)
        logging.info("Firebase Admin SDK initialized for FCM")
    else:
        logging.warning("Firebase not initialized: No valid credentials found. Set FIREBASE_CERT_PATH (file path or JSON), GOOGLE_APPLICATION_CREDENTIALS, FIREBASE_CERT_JSON or FIREBASE_CERT_BASE64.")

PUSH_EVENTS = {
    'task.created': {'module': 'task', 'fcm': True, 'websocket': True},
    'task.helper_joined': {'module': 'task', 'fcm': True, 'websocket': True},
    'task.status_changed': {'module': 'task', 'fcm': True, 'websocket': True},
    'citizen.proposed': {'module': 'obywatele', 'fcm': True, 'websocket': True},
    'citizen.accepted': {'module': 'obywatele', 'fcm': False, 'websocket': False},
    'citizen.blocked': {'module': 'obywatele', 'fcm': False, 'websocket': False},
    'document.created': {'module': 'post', 'fcm': True, 'websocket': True},
    'document.important_updated': {'module': 'post', 'fcm': False, 'websocket': False},
    'event.created': {'module': 'events', 'fcm': True, 'websocket': True},
    'event.updated': {'module': 'events', 'fcm': False, 'websocket': False},
    'event.starting': {'module': 'events', 'fcm': True, 'websocket': True},
    'vote.proposed': {'module': 'glosowania', 'fcm': True, 'websocket': True},
    'vote.modified': {'module': 'glosowania', 'fcm': False, 'websocket': False},
    'vote.argument_added': {'module': 'glosowania', 'fcm': True, 'websocket': True},
    'vote.discussion_started': {'module': 'glosowania', 'fcm': True, 'websocket': True},
    'vote.started': {'module': 'glosowania', 'fcm': True, 'websocket': True},
    'vote.approved': {'module': 'glosowania', 'fcm': True, 'websocket': True},
    'vote.rejected': {'module': 'glosowania', 'fcm': True, 'websocket': True},
    'vote.rejected_no_signatures': {'module': 'glosowania', 'fcm': True, 'websocket': True},
    'vote.last_day': {'module': 'glosowania', 'fcm': True, 'websocket': True},
    'vote.buffer_restarted': {'module': 'glosowania', 'fcm': True, 'websocket': True},
    'transaction.created': {'module': 'bookkeeping', 'fcm': True, 'websocket': True},
    'transaction.updated': {'module': 'bookkeeping', 'fcm': False, 'websocket': False},
    'bookkeeping.payment_due': {'module': 'bookkeeping', 'fcm': True, 'websocket': True},
    'survey.created': {'module': 'survey', 'fcm': True, 'websocket': True},
    'survey.updated': {'module': 'survey', 'fcm': False, 'websocket': False},
    'chat.message': {'module': 'chat', 'fcm': True, 'websocket': True},
    'chat.mention': {'module': 'chat', 'fcm': True, 'websocket': True},
}

PUSH_NOTIFICATIONS_SETTINGS = {"CONFIG": "core.notifications.WikikracjaPushConfig", "FIREBASE_APP": firebase_admin.get_app() if firebase_admin._apps else None, "FCM_MAX_RECIPIENTS": 1000}

# Firebase Client Configuration (for Web/Android FCM)
FIREBASE_CONFIG = {
    'apiKey': _clean_env_value(getenv('FIREBASE_API_KEY', '')),
    'authDomain': _clean_env_value(getenv('FIREBASE_AUTH_DOMAIN', '')),
    'projectId': _clean_env_value(getenv('FIREBASE_PROJECT_ID', '')),
    'storageBucket': _clean_env_value(getenv('FIREBASE_STORAGE_BUCKET', '')),
    'messagingSenderId': _clean_env_value(getenv('FIREBASE_MESSAGING_SENDER_ID', '')),
    'appId': _clean_env_value(getenv('FIREBASE_APP_ID', '')),
}

# FCM Web Push certificate (key pair) from Firebase Console > Cloud Messaging.
# Required by messaging.getToken({ vapidKey }) for browsers (incl. Android Chrome).
FIREBASE_VAPID_KEY = _clean_env_value(getenv('FIREBASE_VAPID_KEY', ''))

# Onboarding: pk of the Board post 'Zasady wspólnoty'
ONBOARDING_RULES_POST_ID = None  # set to the pk after creating the post
