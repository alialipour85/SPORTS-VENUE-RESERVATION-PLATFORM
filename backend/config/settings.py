import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")

DEBUG = os.getenv("DJANGO_DEBUG") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY or (not DEBUG and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith("local-development"))):
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY to a random secret before startup.")

ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
CSRF_TRUSTED_ORIGINS = os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS") else []
CSRF_FAILURE_VIEW = "apps.accounts.views.csrf_failure"
INSTALLED_APPS = [
    "config.admin.PlatformAdminConfig", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "django.contrib.postgres", "django.contrib.humanize", "rest_framework", "rest_framework.authtoken",
    "apps.accounts", "apps.venues", "apps.schedules", "apps.bookings",
    "apps.payments", "apps.reviews", "apps.core",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.roles.session_role_middleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "catalog": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"},
}
if os.getenv("DJANGO_CONTAINER_STATIC") == "1":
    CACHES["catalog"] = {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": "/tmp/varzeshyar-public-catalog",
    }
    MIDDLEWARE[1:1] = [
        "apps.core.health.container_health",
        "whitenoise.middleware.WhiteNoiseMiddleware",
    ]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "apps.accounts.navigation.account_navigation",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
FORM_RENDERER = "apps.core.form_renderer.SiteFormRenderer"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.getenv("POSTGRES_DB", "varzeshyar"),
    "USER": os.getenv("POSTGRES_USER", "varzeshyar"),
    "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
    "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
    "PORT": os.getenv("POSTGRES_PORT", "55432"),
    "CONN_MAX_AGE": int(os.getenv("POSTGRES_CONN_MAX_AGE", "0")),
    "CONN_HEALTH_CHECKS": True,
    "OPTIONS": {
        option: os.environ[setting]
        for option, setting in {
            "sslmode": "POSTGRES_SSLMODE",
            "sslrootcert": "POSTGRES_SSLROOTCERT",
            "channel_binding": "POSTGRES_CHANNEL_BINDING",
        }.items()
        if os.getenv(setting)
    },
}}
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "apps.accounts.validators.PersianMinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "fa"
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "directory"
LOGOUT_REDIRECT_URL = "home"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
if os.getenv("DJANGO_TRUST_PROXY_HTTPS") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
MOBILE_AUTH_ALLOW_HTTP = os.getenv("MOBILE_AUTH_ALLOW_HTTP") == "1"
BOOKING_HOLD_SECONDS = max(1, int(os.getenv("BOOKING_HOLD_SECONDS", "600")))
BOOKING_DEMO_ENABLED = os.getenv("BOOKING_DEMO_ENABLED", "1") == "1"
LIVE_DEMO_PAYMENTS_ENABLED = os.getenv("LIVE_DEMO_PAYMENTS_ENABLED") == "1"
ACCOUNT_RATE_LIMITS = {"login": (12, 300), "register": (5, 300)}
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 12,
    "EXCEPTION_HANDLER": "apps.core.api.exception_handler",
}
