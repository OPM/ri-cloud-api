import asyncio
import base64
import json

from fastapi.testclient import TestClient
from ri_cloud_services.sumo_access import case_inventory_access
from ri_cloud_services.sumo_access.case_inventory_access import CaseInspector, CaseStats, CaseSummary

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
        latest_date="2024-05-01T10:00:00Z",
        ensemble_count=3,
        model_name="drogon",
        model_revision="2",
    )

    async def get_cases_for_asset_async(*_: object) -> list[CaseSummary]:
        return [summary]

    monkeypatch.setattr(explore_router.CaseInspector, "get_cases_for_asset_async", get_cases_for_asset_async)

    response = client.get("/cases", params={"asset_name": "drogon"}, headers={"Authorization": "Bearer t"})

    assert response.status_code == 200
    case = response.json()[0]
    assert case["description"] == "a case"
    assert case["latest_date"] == "2024-05-01T10:00:00Z"
    assert case["ensemble_count"] == 3
    assert case["model_name"] == "drogon"
    assert case["model_revision"] == "2"


def test_cases_with_missing_metadata(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    summary = CaseSummary(id="c1", name="case1", asset=None, field=None, status=None, user=None)

    async def get_cases_for_asset_async(*_: object) -> list[CaseSummary]:
        return [summary]

    monkeypatch.setattr(explore_router.CaseInspector, "get_cases_for_asset_async", get_cases_for_asset_async)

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


def test_case_stats_are_latest_date_and_ensemble_count_of_each_case(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    class FakeResponse:
        def json(self) -> dict:  # type: ignore[type-arg]
            return {
                "aggregations": {
                    "uuids": {
                        "buckets": [
                            {"key": "c1", "latest_date": {"value": 1714558800000.0}, "ensemble_count": {"value": 3}},
                            {"key": "c2", "latest_date": {"value": None}, "ensemble_count": {"value": 0}},
                        ]
                    }
                }
            }

    posted: list[dict] = []  # type: ignore[type-arg]

    class FakeSumoClient:
        async def post_async(self, path: str, json: dict) -> FakeResponse:  # type: ignore[type-arg]
            posted.append(json)
            return FakeResponse()

    monkeypatch.setattr(case_inventory_access, "create_sumo_client", lambda _token: FakeSumoClient())

    result = asyncio.run(CaseInspector().get_case_stats_by_case_async("t", "drogon"))

    assert result == {
        "c1": CaseStats(latest_date="2024-05-01T10:20:00Z", ensemble_count=3),
        "c2": CaseStats(latest_date=None, ensemble_count=0),
    }
    assert posted[0]["query"]["bool"]["must_not"] == [{"exists": {"field": "fmu.aggregation"}}]
