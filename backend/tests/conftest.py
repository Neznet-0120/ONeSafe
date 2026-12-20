import os
import sys
import tempfile
from pathlib import Path

# Configure BEFORE the app is imported: isolated DB, no real LLM, known secrets.
_tmp = tempfile.mkdtemp(prefix="onesafe-test-")
os.environ.update(
    {
        "DB_PATH": str(Path(_tmp) / "test.db"),
        "LLM_DISABLED": "1",
        "GEMINI_API_KEY": "",
        "TAVILY_API_KEY": "",  # never reach real services from tests, whatever .env holds
        "SAFE_BROWSING_KEY": "",
        "ADMIN_PASSWORD": "test-pass",
        "HASH_SALT": "test-salt",
        "FRONTEND_DIR": str(Path(_tmp) / "no-frontend"),
        "RATE_LIMIT_PER_MIN": "20",
        "REPORTS_PER_IP_DAY": "1000",  # all tests share one client IP; the cap has its own test
        "COMPLAINTS_HIGH": "3",
        "PARTNER_KEYS": "testbank:partner-key-0123456789",
        "LOOKUPS_ALERT": "3",
    }
)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    import asyncio

    from app.main import app
    from scripts import load_legal

    asyncio.run(load_legal.main(embed=False))
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_state():
    from app.deps import limiter
    from app.services import analyzer

    limiter.reset()
    analyzer.clear_cache()
    yield
