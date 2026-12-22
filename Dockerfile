# Optimized multi-stage Dockerfile with Alpine for production
# check=skip=SecretsUsedInArgOrEnv

# 1. Builder stage - dependencies first (better cache utilization)
FROM python:3.14.11-alpine3.25 AS builder
WORKDIR /app

# Build environment
ENV PYTHONDONTWRITEBYTECODE=1 \
    DEBUG=False \
    EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend \
    PATH=/root/.local/bin:$PATH

# Install build dependencies only once
RUN apk add --no-cache gettext-dev nodejs npm

# Install Python dependencies to user directory
# AUTOBAHN_USE_NVX=0 forces pure-Python autobahn (its NVX C extension has no
# musllinux wheel and would otherwise need a full C toolchain to compile)
COPY requirements.txt /app/
# Replace pip's compromised bundled CA before downloading application dependencies.
RUN python -m pip install --no-cache-dir --upgrade "pip @ https://files.pythonhosted.org/packages/3f/06/3e4420302363fbb71be3c7f35ce042f54bfca330e3e66b3a2e3c4cca579f/pip-26.2.2-py3-none-any.whl#sha256=fd7f4dfa8190e014013b9f08f3e973f4e4c26ffd179a204895533a7254813a70" \
    && AUTOBAHN_USE_NVX=0 pip install --no-cache-dir --no-compile --user -r requirements.txt

COPY package.json package-lock.json /app/
RUN npm ci

# Copy application code (after dependencies for better caching)
COPY . /app/
RUN test -f /app/BUILD_SHA || echo "unknown" > /app/BUILD_SHA

# Build-time operations
RUN npm run build:css
RUN SECRET_KEY=build-time-insecure-secret-key python manage.py collectstatic --noinput -v 2 \
    || (echo "Static collection failed, continuing..." && SECRET_KEY=build-time-insecure-secret-key python manage.py collectstatic --noinput -v 2 --clear)
RUN SECRET_KEY=build-time-insecure-secret-key python manage.py compilemessages --ignore=.git/* --ignore=static/* --ignore=.mypy_cache/* --ignore=.venv/*

# 2. Runtime stage - minimal Alpine image
FROM python:3.14.11-alpine3.25 AS runtime
WORKDIR /app

# Runtime environment
ENV PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=zzz.settings \
    SCHEDULER_ENABLED=false \
    PATH=/root/.local/bin:$PATH \
    EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend

# Install ONLY runtime dependencies
RUN apk add --no-cache sqlite \
    && mkdir -p /app/db /app/media /app/static

# The base image's global site-packages can retain older copies of app packages.
# The patched versions are installed in the builder's user site and copied below.
RUN python -m pip uninstall --yes msgpack setuptools urllib3 \
    && python -m pip uninstall --yes pip

# Copy only what's needed from builder
COPY --from=builder /root/.local /root/.local
COPY --from=builder /app/static /app/static
COPY --from=builder /app/locale /app/locale
COPY --from=builder /app/manage.py /app/
COPY --from=builder /app/requirements.txt /app/
COPY --from=builder /app/BUILD_SHA /app/

# Copy application modules (exclude development files)
COPY --from=builder /app/obywatele /app/obywatele
COPY --from=builder /app/home /app/home
COPY --from=builder /app/board /app/board
COPY --from=builder /app/meetings /app/meetings
COPY --from=builder /app/chat /app/chat
COPY --from=builder /app/events /app/events
COPY --from=builder /app/tasks /app/tasks
COPY --from=builder /app/ankiety /app/ankiety
COPY --from=builder /app/glosowania /app/glosowania
COPY --from=builder /app/bookkeeping /app/bookkeeping
COPY --from=builder /app/resources /app/resources
COPY --from=builder /app/site_settings /app/site_settings
COPY --from=builder /app/categories /app/categories
COPY --from=builder /app/core /app/core
COPY --from=builder /app/scripts /app/scripts
COPY --from=builder /app/zzz /app/zzz
COPY --from=builder /app/templates /app/templates
COPY --from=builder /app/docs /app/docs
COPY --from=builder /app/locale /app/locale
COPY --from=builder /app/pyproject.toml /app/

# Validate Django app imports in the slim runtime stage, not only in builder.
RUN SECRET_KEY=build-time-insecure-secret-key FIREBASE_CERT_PATH="" \
    python manage.py check --settings=zzz.test_settings

# Fail the image build if stale global packages or the installer remain in runtime.
RUN python -c 'import importlib.metadata as m, importlib.util, shutil; \
    import msgpack, setuptools, urllib3; \
    expected = {"msgpack": "1.2.4", "setuptools": "84.1.0", "urllib3": "2.8.0"}; \
    assert {name: m.version(name) for name in expected} == expected; \
    modules = (msgpack, setuptools, urllib3); \
    assert all(module.__file__.startswith("/root/.local/lib/python3.14/site-packages/") for module in modules); \
    assert not any(shutil.which(name) for name in ("pip", "pip3", "pip3.14")) and importlib.util.find_spec("pip") is None'

EXPOSE 8000

# Health check and startup
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import django; django.setup(); from django.http import HttpResponse; print('OK')" || exit 1

CMD ["daphne", "-b", "0.0.0.0", "-p", "8000", "zzz.routing:application"]