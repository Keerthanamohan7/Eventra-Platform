import os
import secrets
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

_WEAK_SECRETS = {
    "",
    "dev-secret-change-me",
    "change-this-to-a-secure-random-secret",
    "secret",
    "changeme",
}
_EPHEMERAL_JWT_SECRET = secrets.token_hex(32)
_EPHEMERAL_TEST_SIM_SECRET = secrets.token_hex(24)


class Config:
    APP_ENV = os.getenv("APP_ENV", "development").lower()
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "").strip()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}
    JWT_SECRET_KEY_FROM_ENV = os.getenv("JWT_SECRET_KEY", "").strip()
    JWT_SECRET_KEY = JWT_SECRET_KEY_FROM_ENV or _EPHEMERAL_JWT_SECRET
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=int(os.getenv("JWT_EXPIRES_HOURS", "24")))
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
    LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB poster limit

    CORS_ORIGINS = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:4200,http://127.0.0.1:4200").split(",")
        if o.strip()
    ]

    # Razorpay Test / Production keys
    RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "").strip()
    RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    TEST_SIM_SECRET = os.getenv("TEST_SIM_SECRET", "").strip() or _EPHEMERAL_TEST_SIM_SECRET

    # SMTP Email settings
    SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_FROM = os.getenv("SMTP_FROM", "Eventra <noreply@eventra.local>").strip()
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

    SEAT_LOCK_MINUTES = int(os.getenv("SEAT_LOCK_MINUTES", "10"))
    WAITLIST_OFFER_MINUTES = int(os.getenv("WAITLIST_OFFER_MINUTES", "30"))
    TESTING = False


class DevConfig(Config):
    DEBUG = True


class ProdConfig(Config):
    DEBUG = False


def get_config():
    return ProdConfig if os.getenv("APP_ENV", "development").lower() == "production" else DevConfig


def validate_runtime_config(app):
    """Fail fast on missing database URI or weak production secrets."""
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("DATABASE_URL must be configured in environment variables or backend/.env.")

    if app.config.get("APP_ENV") == "production" and not app.config.get("TESTING"):
        jwt_key = (app.config.get("JWT_SECRET_KEY_FROM_ENV") or "").strip()
        if not jwt_key or jwt_key.lower() in _WEAK_SECRETS or len(jwt_key) < 32:
            raise RuntimeError(
                "A strong JWT_SECRET_KEY (32+ characters, non-placeholder) is required in production."
            )
