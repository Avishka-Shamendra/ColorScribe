from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import BaseModel

Point = tuple[int, int]
Box = tuple[int, int, int, int]

# Define model classes
class Region(BaseModel):
    id: str
    area: int
    bbox: Box
    center: Point


class Text(BaseModel):
    id: str
    text: str
    confidence: float
    bbox: Box


class Label(Text):
    color: str
    hex: str
    match_type: str
    match_score: float
    source_ids: list[str]


class Arrow(BaseModel):
    id: str
    bbox: Box
    pixel_count: int
    tail: Point
    tip: Point


@dataclass
class ArrowCandidate:
    arrow: Arrow
    xs: np.ndarray
    ys: np.ndarray


class Association(BaseModel):
    label_id: str
    color: str
    hex: str
    arrow_id: str | None = None
    region_id: str | None = None
    estimated_tip: Point | None = None
    status: Literal['matched', 'no_arrow', 'ambiguous_arrow', 'no_region', 'ambiguous_region', 'conflicting_colors']


class ColorizeResponse(BaseModel):
    colored_image: str
    debug_image: str | None = None
    regions: list[Region]
    labels: list[Label]
    arrows: list[Arrow]
    associations: list[Association]
    warnings: list[str]


class RefineResponse(BaseModel):
    colored_image: str
    region_id: str
