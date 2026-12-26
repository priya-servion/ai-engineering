"""Step 8: a controlled failure. Copy this file to day24-docker/tests/ on a branch and open a pull request;
the "Tests - API (day 24)" job must go red. Delete it again (Step 9) and the run goes green.

It checks something real: /v1/info must report the app version the README says. The demo sets the
wrong expected version on purpose."""
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


def test_info_reports_the_released_version():
    assert client.get("/v1/info").json()["version"] == "2.0.0"     # the app says 1.0.0 -> fails
