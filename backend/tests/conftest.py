import json
import pathlib
import time

import pytest

from app.config import PROJECT_DIR, Settings
from app.database.db import Database
from app.demo_endpoints import start_demo_server
from app.services.investigation_service import InvestigationService

GT = json.loads((PROJECT_DIR / "sample_data" / "ground_truth.json").read_text())


@pytest.fixture(scope="session")
def demo():
    srv, base = start_demo_server()
    yield base
    srv.shutdown()


@pytest.fixture
def settings(tmp_path, demo):
    return Settings(db_path=tmp_path / "t.db", demo_base_url=demo, backoff_base_s=0.0, max_duration_s=60)


@pytest.fixture
def svc(settings):
    return InvestigationService(settings, Database(settings.db_path))


def wait_done(client, inv_id, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        r = client.get(f"/api/investigations/{inv_id}").json()
        if r["status"] not in ("queued", "running"):
            return r
        time.sleep(0.2)
    raise TimeoutError
