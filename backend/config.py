from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field

# Define config classes
Kernel = Annotated[int, Field(ge=0, le=51)]

class Section(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)


class RegionConfig(Section):
    ink_threshold: int = Field(ge=0, le=255)
    min_area_ratio: float = Field(gt=0, lt=1)
    min_width_px: int = Field(gt=0)
    min_height_px: int = Field(gt=0)
    gap_size_px: Kernel


class OCRConfig(Section):
    model: str = Field(min_length=1)
    gpu: bool
    width_ths: float = Field(gt=0)
    add_margin: float = Field(ge=0, le=1)
    fuzzy_cutoff: float = Field(ge=0, le=100)


class ArrowConfig(Section):
    join_gap_px: Kernel


class AssociationConfig(Section):
    tip_search_radius_px: int = Field(ge=0, le=100)


class Settings(Section):
    regions: RegionConfig
    ocr: OCRConfig
    arrows: ArrowConfig
    association: AssociationConfig


settings = Settings.model_validate(yaml.safe_load(Path(__file__).with_name('config.yaml').read_text()))
