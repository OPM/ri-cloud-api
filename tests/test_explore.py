import base64
import json

from fastapi.testclient import TestClient
from ri_cloud_services.sumo_access.case_inventory_access import CaseSummary

from ri_cloud_api.primary.main import app
from ri_cloud_api.primary.routers.explore import router as explore_router

client = TestClient(app)


def _token(claims: dict[str, str]) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


def test_cases_returns_extended_metadata(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    summary = CaseSummary(
        id="c1",
        name="case1",
        asset="drogon",
        field="drogon",
        status="keep",
        user="jdoe",
        description="a case",
        timestamp="2024-05-01T10:00:00Z",
        model_name="drogon",
        model_revision="2",
    )
    monkeypatch.setattr(explore_router.CaseInspector, "get_cases_for_asset", lambda *_: [summary])

    response = client.get("/cases", params={"asset_name": "drogon"}, headers={"Authorization": "Bearer t"})

    assert response.status_code == 200
    case = response.json()[0]
    assert case["description"] == "a case"
    assert case["timestamp"] == "2024-05-01T10:00:00Z"
    assert case["model_name"] == "drogon"
    assert case["model_revision"] == "2"
    assert case["ensemble_names"] is None


def test_cases_with_missing_metadata(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    summary = CaseSummary(id="c1", name="case1", asset=None, field=None, status=None, user=None)
    monkeypatch.setattr(explore_router.CaseInspector, "get_cases_for_asset", lambda *_: [summary])

    response = client.get("/cases", params={"asset_name": "drogon"}, headers={"Authorization": "Bearer t"})

    assert response.status_code == 200
    assert response.json()[0]["description"] is None


def test_whoami_reads_user_from_token() -> None:
    response = client.get("/whoami", headers={"Authorization": f"Bearer {_token({'upn': 'jdoe@example.com'})}"})

    assert response.status_code == 200
    assert response.json() == {"name": "jdoe@example.com"}


def test_whoami_with_unreadable_token() -> None:
    response = client.get("/whoami", headers={"Authorization": "Bearer not-a-jwt"})

    assert response.status_code == 200
    assert response.json() == {"name": None}
