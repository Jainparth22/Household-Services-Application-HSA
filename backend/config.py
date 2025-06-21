# backend/config.py
import os
import secrets
from datetime import timedelta
from celery.schedules import crontab

basedir = os.path.abspath(os.path.dirname(__file__))

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(basedir), ".env"))
except ImportError:
    pass

DEFAULT_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
DEFAULT_CELERY_BROKER = os.environ.get("CELERY_BROKER_URL", DEFAULT_REDIS_URL)
DEFAULT_CELERY_RESULT = os.environ.get("CELERY_RESULT_BACKEND", DEFAULT_CELERY_BROKER)


def _secret(name):
    """A secret written in public code is not a secret: generate one if unset."""
    value = os.environ.get(name)
    if value:
        return value
    print(f"[config] {name} is not set; using a random value (sessions end on restart)")
    return secrets.token_hex(32)


class Config:
    # Flask
    SECRET_KEY = _secret("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{os.path.join(basedir, 'hsa.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Redis / Celery
    REDIS_URL = DEFAULT_REDIS_URL
    CELERY_BROKER_URL = DEFAULT_CELERY_BROKER
    CELERY_RESULT_BACKEND = DEFAULT_CELERY_RESULT

    # JWT
    JWT_SECRET_KEY = _secret("JWT_SECRET_KEY")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(
        seconds=int(os.environ.get("JWT_EXPIRES_SECONDS", 3600))
    )

    # Flask-Caching (Redis)
    CACHE_TYPE = "RedisCache"
    CACHE_REDIS_URL = DEFAULT_REDIS_URL
    CACHE_DEFAULT_TIMEOUT = 60

    # Admin defaults (seeded on first run)
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@hsa.com")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")  # only used to create the admin

    # Email is sent only when MAIL_SERVER is set; otherwise reports are just files.
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() == "true"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "")

    # Celery Beat Schedule (all times in IST: timezone="Asia/Kolkata")
    CELERY_BEAT_SCHEDULE = {
        # 8:00 PM IST — daily reminder to professionals with pending requests
        "daily-reminder-professionals": {
            "task": "backend.tasks.daily_reminder",
            "schedule": crontab(hour=20, minute=0),
        },
        # 1st of every month at 4:00 AM IST — monthly HTML report to customers
        "monthly-activity-report": {
            "task": "backend.tasks.monthly_report",
            "schedule": crontab(day_of_month=1, hour=4, minute=0),
        },
    }
