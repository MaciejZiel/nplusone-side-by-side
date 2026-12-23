import os

SECRET_KEY = "demo"
INSTALLED_APPS = ["shop"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME", "demo"),
        "USER": os.environ.get("DB_USER", "postgres"),
        "PASSWORD": os.environ.get("DB_PASSWORD", "postgres"),
        "HOST": os.environ.get("ROWTRAP_HOST") or os.environ.get("DB_HOST", "127.0.0.1"),
        # Rowtrap starts a tap in front of the database and passes its port here.
        "PORT": os.environ.get("ROWTRAP_PORT") or os.environ.get("DB_PORT", "5432"),
    }
}
