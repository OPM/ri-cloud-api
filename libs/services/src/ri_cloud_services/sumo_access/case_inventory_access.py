"""Access class for listing Sumo assets, cases and ensembles."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace

from ri_cloud_core_utils.timestamp_utils import timestamp_utc_ms_to_iso_str

from ._explorer import get_case_by_uuid, get_explorer
from .sumo_client_factory import create_sumo_client

LOGGER = logging.getLogger(__name__)

_CASE_STATS_PAGE_SIZE = 1000


@dataclass(frozen=True)
class CaseStats:
    """Facts about a case that are found by aggregating over all its documents."""

    latest_date: str | None = None
    ensemble_count: int | None = None


@dataclass(frozen=True)
class CaseSummary:
    id: str
    name: str
    asset: str | None
    field: str | None
    status: str | None
    user: str | None
    description: str | None = None
    # Time of the latest change to the case, i.e. the newest of all its documents. None if unknown.
    latest_date: str | None = None
    # Number of ensembles in the case. None if unknown.
    ensemble_count: int | None = None
    model_name: str | None = None
    model_revision: str | None = None


def _metadata_value(case: object, *path: str) -> str | None:
    """Read a nested value from the case metadata, None if any part of the path is missing."""
    node: object = getattr(case, "metadata", None)
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return None if node is None or isinstance(node, dict | list) else str(node)


class CaseInspector:
    """Read-only access to the case data in Sumo."""

    def get_asset_names(self, access_token: str) -> list[str]:
        return list(get_explorer(access_token).asset_names)

    def get_cases_for_asset(self, access_token: str, asset_name: str) -> list[CaseSummary]:
        cases = get_explorer(access_token).cases.filter(asset=asset_name)
        return [
            CaseSummary(
                id=c.uuid,
                name=c.name,
                asset=getattr(c, "asset", None),
                field=getattr(c, "field", None),
                status=getattr(c, "status", None),
                user=getattr(c, "user", None),
                description=_metadata_value(c, "fmu", "case", "description"),
                model_name=_metadata_value(c, "fmu", "case", "model", "name"),
                model_revision=_metadata_value(c, "fmu", "case", "model", "revision"),
            )
            for c in cases
        ]

    async def get_cases_for_asset_async(self, access_token: str, asset_name: str) -> list[CaseSummary]:
        """Cases for an asset, with the latest change date and the number of ensembles of each case."""
        cases, stats_by_case = await asyncio.gather(
            asyncio.to_thread(self.get_cases_for_asset, access_token, asset_name),
            self.get_case_stats_by_case_async(access_token, asset_name),
        )
        return [
            replace(c, latest_date=stats.latest_date, ensemble_count=stats.ensemble_count)
            for c in cases
            for stats in [stats_by_case.get(c.id, CaseStats())]
        ]

    async def get_case_stats_by_case_async(self, access_token: str, asset_name: str) -> dict[str, CaseStats]:
        """Map from case uuid to the latest change date and the ensemble count of the case.

        The latest date is the maximum _sumo.timestamp of all documents of the case, including the case
        (metadata) document, so it also reflects data added after the case was created, and is an ISO 8601 UTC
        string. The creation time is not used. The ensemble count is the number of distinct ensemble names
        (approximate, but exact for the small counts found in practice). Aggregated documents are excluded, as
        they are derived from the realization data, and hidden documents are excluded, as they are not shown
        in the explorer.

        The cases are fetched page by page with a composite aggregation, so that assets with many cases are
        neither cut off nor too heavy for a single request.
        """
        payload: dict = {  # type: ignore[type-arg]
            "size": 0,
            "query": {
                "bool": {
                    "must": [{"term": {"access.asset.name.keyword": asset_name}}],
                    "must_not": [
                        {"exists": {"field": "fmu.aggregation"}},
                        {"term": {"_sumo.hidden": True}},
                    ],
                },
            },
            "aggs": {
                "uuids": {
                    "composite": {
                        "size": _CASE_STATS_PAGE_SIZE,
                        "sources": [{"uuid": {"terms": {"field": "fmu.case.uuid.keyword"}}}],
                    },
                    "aggs": {
                        "latest_date": {"max": {"field": "_sumo.timestamp"}},
                        "ensemble_count": {"cardinality": {"field": "fmu.ensemble.name.keyword"}},
                    },
                }
            },
        }

        try:
            sumo_client = create_sumo_client(access_token)
            buckets: list[dict] = []  # type: ignore[type-arg]
            while True:
                response = await sumo_client.post_async("/search", json=payload)
                uuids = response.json().get("aggregations", {}).get("uuids", {})
                page = uuids.get("buckets", [])
                buckets.extend(page)
                after_key = uuids.get("after_key")
                if not page or after_key is None:
                    break
                payload["aggs"]["uuids"]["composite"]["after"] = after_key
        except Exception:  # The case list is still useful without the statistics
            LOGGER.warning(
                "Could not get the latest date and ensemble count of the cases in '%s'", asset_name, exc_info=True
            )
            return {}

        stats_by_case: dict[str, CaseStats] = {}
        for bucket in buckets:
            date_value = bucket.get("latest_date", {}).get("value")
            count_value = bucket.get("ensemble_count", {}).get("value")
            stats_by_case[bucket["key"]["uuid"]] = CaseStats(
                latest_date=(
                    timestamp_utc_ms_to_iso_str(int(date_value), always_include_milliseconds=False)
                    if isinstance(date_value, int | float)
                    else None
                ),
                ensemble_count=int(count_value) if isinstance(count_value, int | float) else None,
            )
        return stats_by_case

    def get_ensemble_names(self, access_token: str, case_uuid: str) -> list[str]:
        case = get_case_by_uuid(access_token, case_uuid)
        return list(case.ensembles.ensemblenames)

    async def get_ensemble_realization_ids_async(
        self, access_token: str, case_uuid: str, ensemble_name: str
    ) -> list[int]:
        case = get_case_by_uuid(access_token, case_uuid)
        ensemble = case.filter(ensemble=ensemble_name, realization=True)
        realization_ids = await ensemble.realizationids_async
        return sorted(int(r) for r in realization_ids)
