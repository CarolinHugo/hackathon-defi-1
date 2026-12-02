from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from .materials import Material


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Settings(Input):
    material: Material = Field(default_factory=Material)
    finish: Literal["natural", "blue", "clay"] = "blue"
    intention: str = Field(
        default="Une assise légère, une coque continue et des courbes douces.",
        max_length=2000,
    )
    camera: Literal["sketch", "front", "side", "top", "perspective"] = "sketch"
    scene: str = Field(
        default="Un intérieur lumineux, murs clairs, parquet en chêne, lumière naturelle.",
        max_length=1000,
    )


class CreateProject(Input):
    name: str = Field(default="Nouveau meuble", min_length=1, max_length=60)
    template: Literal["blank", "atto"] = "blank"

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Donnez un nom au projet.")
        return value


class PatchProject(Input):
    revision: int = Field(ge=0)
    name: str | None = Field(default=None, min_length=1, max_length=60)
    settings: Settings | None = None
    dimensions: dict[str, str] | None = None
    stage: Literal["sketch", "renders", "fabrication", "summary"] | None = None
    drawing_intention: str | None = Field(default=None, max_length=2000)
    geometry_draft: dict | None = None
    production_settings: dict | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Donnez un nom au projet.")
        return value.strip() if value is not None else value


class Crop(Input):
    revision: int = Field(ge=0)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class JobRequest(Input):
    revision: int = Field(ge=0)
    kind: Literal["render", "analysis", "scene", "clean", "trace", "views"] = "render"
    seed: int | None = Field(default=None, ge=0, le=4294967295)


class Validation(Input):
    revision: int = Field(ge=0)
    job_id: str


class CadRequest(Input):
    revision: int = Field(ge=0)
    confirmed_template: bool
    parameters: dict


class CadValidation(Input):
    revision: int = Field(ge=0)
    cad_id: str


class Rectify(Input):
    revision: int = Field(ge=0)
    corners: list[tuple[float, float]] = Field(min_length=4, max_length=4)


class DrawingValidation(Input):
    revision: int = Field(ge=0)
    job_id: str
    asset_id: str


class GeometryRequest(Input):
    revision: int = Field(ge=0)
    spec: dict


class GeometryValidation(Input):
    revision: int = Field(ge=0)
    geometry_id: str
