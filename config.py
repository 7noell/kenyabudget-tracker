"""
config.py
Configuration settings for KenyaBudget Tracker.
"""

import os

basedir = os.path.abspath(os.path.dirname(__file__))

# Make sure the instance/ folder exists (it holds the SQLite file).
os.makedirs(os.path.join(basedir, "instance"), exist_ok=True)


DEV_SECRET_KEY = "kenyabudget-dev-secret-change-me"


class Config:
    # True when running on the live server. Render sets the RENDER variable
    # automatically; elsewhere set PRODUCTION=true.
    IS_PRODUCTION = bool(os.environ.get("RENDER")) or os.environ.get("PRODUCTION", "").lower() == "true"

    # Secret key used for session signing / CSRF protection / reset links.
    # In production, set this via an environment variable instead of hardcoding it.
    # (The app refuses to start in production with the development key.)
    SECRET_KEY = os.environ.get("SECRET_KEY", DEV_SECRET_KEY)

    # Cookie safety. "Secure" cookies only travel over HTTPS, so they are
    # switched on in production only (local development uses plain HTTP).
    SESSION_COOKIE_SECURE = IS_PRODUCTION
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = IS_PRODUCTION
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    PREFERRED_URL_SCHEME = "https" if IS_PRODUCTION else "http"

    # Shown on the Privacy Notice page.
    DEVELOPER_NAME = os.environ.get("DEVELOPER_NAME", "the KenyaBudget Tracker developer")
    CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "contact@example.com")

    # SQLite database stored in the instance/ folder.
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{os.path.join(basedir, 'instance', 'database.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Password recovery: how long a reset link stays valid (seconds).
    PASSWORD_RESET_MAX_AGE = 1800  # 30 minutes

    # Email settings for sending reset links. Leave MAIL_SERVER unset while
    # developing and the reset link is printed in the terminal instead.
    # For Gmail: server smtp.gmail.com, port 587, TLS on, and an "App password".
    MAIL_SERVER = os.environ.get("MAIL_SERVER")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() == "true"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_SENDER = os.environ.get("MAIL_SENDER") or os.environ.get("MAIL_USERNAME") or "no-reply@kenyabudget.local"

    # Timezone used across the app (East Africa Time - Nairobi/Nakuru).
    TIMEZONE = "Africa/Nairobi"

    # Currency settings
    CURRENCY_SYMBOL = "KES"

    # Budget alert thresholds (as a fraction of the monthly budget)
    BUDGET_WARNING_THRESHOLD = 0.8   # 80% - "nearing budget" warning
    BUDGET_EXCEEDED_THRESHOLD = 1.0  # 100% - "exceeded budget" alert
