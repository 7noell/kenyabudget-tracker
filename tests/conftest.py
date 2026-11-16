"""
conftest.py
Shared pytest fixtures. A throw-away SQLite database is used so tests never
touch the real instance/database.db.
"""
import os
import sys
import tempfile

import pytest

# Make the project root importable and point the app at a temporary database
# BEFORE app.py is imported (the engine is bound at import time).
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
_db_fd, _db_path = tempfile.mkstemp(suffix=".db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path}"

from app import app as flask_app, db  # noqa: E402


@pytest.fixture()
def app():
    flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    with flask_app.app_context():
        db.drop_all()
        db.create_all()
        yield flask_app
        db.session.remove()


@pytest.fixture()
def client(app):
    return app.test_client()


def register(client, username="noel", email="noel@example.com", password="secret123"):
    return client.post("/register", data={
        "username": username, "email": email,
        "password": password, "confirm_password": password, "agree": "y",
    }, follow_redirects=True)


def login(client, username="noel", password="secret123"):
    return client.post("/login", data={"username": username, "password": password},
                       follow_redirects=True)


@pytest.fixture()
def auth_client(client):
    register(client)
    login(client)
    return client
