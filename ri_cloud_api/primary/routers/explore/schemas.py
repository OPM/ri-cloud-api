from pydantic import BaseModel


class AssetInfo(BaseModel):
    name: str


class CaseInfo(BaseModel):
    # Ensemble names are fetched lazily per case, to avoid an extra query per case in the list
    id: str
    name: str
    asset: str | None = None
    field: str | None = None
    status: str | None = None
    user: str | None = None
    description: str | None = None
    timestamp: str | None = None
    model_name: str | None = None
    model_revision: str | None = None
    ensemble_names: list[str] | None = None


class UserInfo(BaseModel):
    name: str | None = None


class EnsembleInfo(BaseModel):
    # Could include realization ids once we can get them cheaply per ensemble
    name: str
