"""Access class for listing Sumo assets, cases and ensembles."""

from __future__ import annotations

from dataclasses import dataclass

from ._explorer import get_case_by_uuid_async, get_explorer


@dataclass(frozen=True)
class CaseSummary:
    id: str
    name: str
    asset: str | None
    field: str | None
    status: str | None
    user: str | None


class CaseInspector:
    """Read-only access to the case data in Sumo."""

    async def get_asset_names_async(self, access_token: str) -> list[str]:
        return list(await get_explorer(access_token).asset_names_async)

    async def get_cases_for_asset_async(self, access_token: str, asset_name: str) -> list[CaseSummary]:
        cases = await get_explorer(access_token).filter(asset=asset_name).cases_async
        return [
            CaseSummary(
                id=c.uuid,
                name=c.name,
                asset=getattr(c, "asset", None),
                field=getattr(c, "field", None),
                status=getattr(c, "status", None),
                user=getattr(c, "user", None),
            )
            async for c in cases
        ]

    async def get_ensemble_names_async(self, access_token: str, case_uuid: str) -> list[str]:
        case = await get_case_by_uuid_async(access_token, case_uuid)
        return list(await case.ensembles.ensemblenames_async)

    async def get_ensemble_realization_ids_async(
        self, access_token: str, case_uuid: str, ensemble_name: str
    ) -> list[int]:
        case = await get_case_by_uuid_async(access_token, case_uuid)
        ensemble = case.filter(ensemble=ensemble_name, realization=True)
        realization_ids = await ensemble.realizationids_async
        return sorted(int(r) for r in realization_ids)
