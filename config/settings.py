"""Django settings for AskDB (Self-Correcting NL-to-SQL Copilot)."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env (if present)
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-insecure-change-me")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "drf_spectacular",
    # Local apps
    "store",
    "copilot",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Databases: Two connections to the SAME PostgreSQL database.
#   1. "default"  -> Normal read/write user for migrations, seeding, QueryLog.
#   2. "readonly" -> Restricted Postgres role granted SELECT ONLY on store_*
#                    tables with a 5s statement_timeout. Used exclusively by
#                    the AI agent to execute generated SQL safely.
# ---------------------------------------------------------------------------
DB_NAME = os.getenv("DB_NAME", "askdb")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "5432")

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": DB_NAME,
        "USER": os.getenv("DB_USER", "askdb_app"),
        "PASSWORD": os.getenv("DB_PASSWORD", "askdb_app_pass"),
        "HOST": DB_HOST,
        "PORT": DB_PORT,
    },
    "readonly": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": DB_NAME,
        "USER": os.getenv("DB_READONLY_USER", "askdb_readonly"),
        "PASSWORD": os.getenv("DB_READONLY_PASSWORD", "askdb_readonly_pass"),
        "HOST": DB_HOST,
        "PORT": DB_PORT,
        "OPTIONS": {
            # Defense in depth: even if the role config is altered, enforce timeout per connection.
            "options": "-c default_transaction_read_only=on -c statement_timeout=5000",
        },
        # Share the test database created for "default" during pytest / manage.py test.
        "TEST": {
            "MIRROR": "default",
        },
    },
}

# ---------------------------------------------------------------------------
# Redis Cache (used to cache repeated NL-to-SQL answers for fast responses)
# ---------------------------------------------------------------------------
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/1")

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "IGNORE_EXCEPTIONS": True,  # App still works gracefully if Redis is temporarily down
        },
        "TIMEOUT": 300,  # 5 minutes
    }
}

# ---------------------------------------------------------------------------
# Django REST Framework & Swagger UI (drf-spectacular)
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    # Basic per-IP rate limiting so nobody accidentally burns API quota
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/minute",
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "AskDB API",
    "DESCRIPTION": "Self-Correcting Natural Language-to-SQL Copilot built with Django, LangGraph, and pgvector.",
    "VERSION": "1.0.0",
}

# ---------------------------------------------------------------------------
# AI / Gemini Configuration
# ---------------------------------------------------------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
EMBEDDING_DIMENSIONS = 768
MAX_SQL_RETRIES = 3
DEFAULT_SQL_LIMIT = 100
CACHE_TTL_SECONDS = 300

# Standard Django defaults
AUTH_PASSWORD_VALIDATORS = []
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
