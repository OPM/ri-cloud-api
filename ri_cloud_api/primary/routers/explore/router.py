"""Explore router.

Exposes asset/case/ensemble discovery endpoints. All Sumo Explorer
interactions are delegated to ``CaseInventoryAccess`` in the service layer.
"""

from __future__ import annotations

from fastapi import APIRouter, Header, Path, Query
from ri_cloud_services.sumo_access.case_inventory_access import CaseInspector

from ...utils.router_headers import extract_required_token
from .schemas import AssetInfo, CaseInfo, EnsembleInfo

router = APIRouter(tags=["explore"])


@router.get("/assets")
async def get_assets(
    authorization: str | None = Header(None, description="Authorization bearer token for Sumo API"),
) -> list[AssetInfo]:
    """List available Sumo assets."""
    access_token = extract_required_token(authorization)
    case_inspector = CaseInspector()

    return [AssetInfo(name=n) for n in await case_inspector.get_asset_names_async(access_token)]


@router.get("/cases")
async def get_cases(
    authorization: str | None = Header(None, description="Authorization bearer token for Sumo API"),
    asset_name: str = Query(min_length=1, description="Asset name"),
) -> list[CaseInfo]:
    """List Sumo cases for a given asset."""
    access_token = extract_required_token(authorization)
    case_inspector = CaseInspector()
    cases = await case_inspector.get_cases_for_asset_async(access_token, asset_name)
    return [
        CaseInfo(
            id=c.id,
            name=c.name,
            asset=c.asset,
            field=c.field,
            status=c.status,
            user=c.user,
        )
        for c in cases
    ]


@router.get("/cases/{case_uuid}/ensembles")
async def get_ensembles(
    authorization: str | None = Header(None, description="Authorization bearer token for Sumo API"),
    case_uuid: str = Path(description="Sumo case uuid"),
) -> list[EnsembleInfo]:
    """List ensembles for a case."""

    access_token = extract_required_token(authorization)
    case_inspector = CaseInspector()
    names = await case_inspector.get_ensemble_names_async(access_token, case_uuid)

    return [EnsembleInfo(name=n) for n in names]


@router.get("/cases/{case_uuid}/ensembles/{ensemble_name}/realizations")
async def get_ensemble_realizations(
    authorization: str | None = Header(None, description="Authorization bearer token for Sumo API"),
    case_uuid: str = Path(description="Sumo case uuid"),
    ensemble_name: str = Path(description="Ensemble name"),
) -> list[int]:
    """List realization ids for a case + ensemble."""
    access_token = extract_required_token(authorization)
    case_inspector = CaseInspector()
    return await case_inspector.get_ensemble_realization_ids_async(access_token, case_uuid, ensemble_name)
