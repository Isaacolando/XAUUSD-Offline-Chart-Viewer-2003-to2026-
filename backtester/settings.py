import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "dev-only-secret-key-change-me"
DEBUG = True
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "charts",
]

MIDDLEWARE = [
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "backtester.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
            ],
        },
    },
]

WSGI_APPLICATION = "backtester.wsgi.application"

DATABASES = {}  # No DB needed — data is served straight from CSV/parquet cache

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "charts" / "static"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---- App-specific settings ----------------------------------------------

# Path to your XAUUSD 1-minute CSV (TICKER,DTYYYYMMDD,TIME,OPEN,HIGH,LOW,CLOSE,VOL)
XAUUSD_CSV_PATH = os.environ.get(
    "XAUUSD_CSV_PATH", str(BASE_DIR / "data" / "XAUUSD.csv")
)

# Where resampled timeframe caches (parquet) are written after first build
CACHE_DIR = BASE_DIR / "data" / "cache"
