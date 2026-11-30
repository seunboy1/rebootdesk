import os

# set before the app is imported, so the settings pick them up
os.environ.update(DATABASE_URL="memory", TEAM_PASSCODE="team-pass", ADMIN_PASSWORD="admin-pass", JWT_SECRET="test-secret",
                  GROQ_API_KEY="", OPENROUTER_API_KEY="")

import pytest
from services import db


@pytest.fixture(autouse=True)
def clean_db():
    for rows in db._mem.values():
        rows.clear()
