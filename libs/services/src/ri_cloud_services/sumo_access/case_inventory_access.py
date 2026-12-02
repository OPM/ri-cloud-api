"""Access class for listing Sumo assets, cases and ensembles."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace

from ri_cloud_core_utils.timestamp_utils import timestamp_utc_ms_to_iso_str

from ._explorer import get_case_by_uuid, get_explorer
from .sumo_client_factory import create_sumo_client

LOGGER = logging.getLogger(__name__)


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
    timestamp: str | None = None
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
        """Cases for an asset, with the time of the latest change to each case."""
        cases, latest_change_by_case = await asyncio.gather(
            asyncio.to_thread(self.get_cases_for_asset, access_token, asset_name),
            self.get_latest_change_by_case_async(access_token, asset_name),
        )
        return [replace(c, timestamp=latest_change_by_case.get(c.id)) for c in cases]

    async def get_latest_change_by_case_async(self, access_token: str, asset_name: str) -> dict[str, str]:
        """Map from case uuid to the time of its latest change, as an ISO 8601 UTC string.

        The latest change is the maximum _sumo.timestamp of all documents of the case, including the case
        (metadata) document, so it also reflects data added after the case was created. Aggregated documents
        are excluded, as they are derived from the realization data. The creation time is not used.
        """
        payload = {
            "size": 0,
            "query": {
                "bool": {
                    "must": [{"term": {"access.asset.name.keyword": asset_name}}],
                    "must_not": [{"exists": {"field": "fmu.aggregation"}}],
                },
            },
            "aggs": {
                "uuids": {
                    "terms": {"field": "fmu.case.uuid.keyword", "size": 65535},
                    "aggs": {"timestamp_max": {"max": {"field": "_sumo.timestamp"}}},
                }
            },
        }

        try:
            response = await create_sumo_client(access_token).post_async("/search", json=payload)
            buckets = response.json().get("aggregations", {}).get("uuids", {}).get("buckets", [])
        except Exception:  # The case list is still useful without the change times
            LOGGER.warning("Could not get the latest change time of the cases in '%s'", asset_name, exc_info=True)
            return {}

        latest_change_by_case: dict[str, str] = {}
        for bucket in buckets:
            value = bucket.get("timestamp_max", {}).get("value")
            if isinstance(value, int | float):
                latest_change_by_case[bucket["key"]] = timestamp_utc_ms_to_iso_str(
                    int(value), always_include_milliseconds=False
                )
        return latest_change_by_case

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
