from pydantic import BaseModel, Field


class AssetInfo(BaseModel):
    name: str


class CaseInfo(BaseModel):
    # Ensemble names are fetched per case from the ensembles endpoint, to avoid an extra query per case in the list
    id: str
    name: str
    asset: str | None = None
    field: str | None = None
    status: str | None = None
    user: str | None = None
    description: str | None = None
    latest_date: str | None = Field(
        default=None,
        description=(
            "Date of the latest change to the case, as an ISO 8601 UTC string. This is the newest timestamp of all "
            "documents of the case (including the case metadata), not the time the case was created."
        ),
    )
    ensemble_count: int | None = Field(default=None, description="Number of ensembles in the case, None if unknown.")
    model_name: str | None = None
    model_revision: str | None = None


class UserInfo(BaseModel):
    name: str | None = None


class EnsembleInfo(BaseModel):
    # Could include realization ids once we can get them cheaply per ensemble
    name: str
