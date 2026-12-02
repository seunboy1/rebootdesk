import os

# set before the app is imported, so the settings pick them up
os.environ.update(DATABASE_URL="memory", TEAM_PASSCODE="team-pass", ADMIN_PASSWORD="admin-pass", JWT_SECRET="test-secret-test-secret-test-secret-test-secret-test-secret-0000",
                  GROQ_API_KEY="", OPENROUTER_API_KEY="")

import pytest
from fastapi.testclient import TestClient
import auth
from main import app
from services import db, ezra


@pytest.fixture(autouse=True)
def clean_db():
    for rows in db._mem.values():
        rows.clear()
    auth.WRONG_PASSCODES.clear()
    auth.CHAT_ASKS.clear()
    ezra.reset()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def team():
    return {"Authorization": f"Bearer {auth.create_token('team')}"}


@pytest.fixture
def admin():
    return {"Authorization": f"Bearer {auth.create_token('admin')}"}
