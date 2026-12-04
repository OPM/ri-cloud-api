import asyncio
import base64
import copy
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


def test_whoami_with_token_payload_that_is_not_an_object() -> None:
    payload = base64.urlsafe_b64encode(json.dumps(["not", "an", "object"]).encode()).decode().rstrip("=")

    response = client.get("/whoami", headers={"Authorization": f"Bearer header.{payload}.signature"})

    assert response.status_code == 200
    assert response.json() == {"name": None}


def _bucket(uuid: str, date: float | None, count: int) -> dict:  # type: ignore[type-arg]
    return {"key": {"uuid": uuid}, "latest_date": {"value": date}, "ensemble_count": {"value": count}}


def test_case_stats_are_latest_date_and_ensemble_count_of_each_case(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pages: list[dict] = [  # type: ignore[type-arg]
        {"after_key": {"uuid": "c2"}, "buckets": [_bucket("c1", 1714558800000.0, 3), _bucket("c2", None, 0)]},
        {"after_key": {"uuid": "c3"}, "buckets": [_bucket("c3", 1714558800000.0, 1)]},
        {"buckets": []},
    ]
    posted: list[dict] = []  # type: ignore[type-arg]

    class FakeResponse:
        def __init__(self, page: dict) -> None:  # type: ignore[type-arg]
            self._page = page

        def json(self) -> dict:  # type: ignore[type-arg]
            return {"aggregations": {"uuids": self._page}}

    class FakeSumoClient:
        async def post_async(self, path: str, json: dict) -> FakeResponse:  # type: ignore[type-arg]
            posted.append(copy.deepcopy(json))
            return FakeResponse(pages[len(posted) - 1])

    monkeypatch.setattr(case_inventory_access, "create_sumo_client", lambda _token: FakeSumoClient())

    result = asyncio.run(CaseInspector().get_case_stats_by_case_async("t", "drogon"))

    assert result == {
        "c1": CaseStats(latest_date="2024-05-01T10:20:00Z", ensemble_count=3),
        "c2": CaseStats(latest_date=None, ensemble_count=0),
        "c3": CaseStats(latest_date="2024-05-01T10:20:00Z", ensemble_count=1),
    }
    assert posted[0]["query"]["bool"]["must_not"] == [
        {"exists": {"field": "fmu.aggregation"}},
        {"term": {"_sumo.hidden": True}},
    ]
    assert "after" not in posted[0]["aggs"]["uuids"]["composite"]
    assert posted[1]["aggs"]["uuids"]["composite"]["after"] == {"uuid": "c2"}
    assert posted[2]["aggs"]["uuids"]["composite"]["after"] == {"uuid": "c3"}
