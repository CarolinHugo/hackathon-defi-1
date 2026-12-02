import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

WOODS = json.loads(
    (Path(__file__).resolve().parents[2] / "shared/materials.json").read_text()
)
WOOD_BY_ID = {wood["id"]: wood for wood in WOODS}


class Material(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    wood: str = "oak"
    finish: Literal["natural", "oiled", "painted"] = "oiled"
    color: str = Field(default="#c4a06b", pattern=r"^#[0-9a-fA-F]{6}$")
    roughness: float = Field(default=0.42, ge=0.05, le=0.95)
    grain_scale: float = Field(default=1, ge=0.2, le=5)

    @field_validator("wood")
    @classmethod
    def known_wood(cls, value):
        if value not in WOOD_BY_ID:
            raise ValueError("Choisissez un bois de la bibliothèque.")
        return value


def material_prompt(material: Material):
    wood = WOOD_BY_ID[material.wood]["english"]
    finish = {
        "natural": "unfinished natural wood",
        "oiled": "oiled wood",
        "painted": f"painted wood, paint color {material.color}",
    }[material.finish]
    sheen = (
        "matte"
        if material.roughness > 0.5
        else "satin"
        if material.roughness > 0.25
        else "polished"
    )
    return f"{wood}, {finish}, visible realistic wood grain, {sheen} surface"


def shader_values(material: Material):
    wood = WOOD_BY_ID[material.wood]
    return {
        "color": material.color if material.finish == "painted" else wood["color"],
        "grain": material.grain_scale * wood["grain"],
        "roughness": material.roughness,
        "coat": 0.15 if material.finish == "oiled" else 0.03,
    }
