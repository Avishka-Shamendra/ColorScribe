from typing import Literal
from pydantic import BaseModel, Field, model_validator
from ..config import settings

limits = settings['limits']


class Point(BaseModel):
    x: float = Field(ge=0, le=1, allow_inf_nan=False)
    y: float = Field(ge=0, le=1, allow_inf_nan=False)
    t: float = Field(default=0, ge=0, allow_inf_nan=False)


class Stroke(BaseModel):
    points: list[Point] = Field(min_length=1, max_length=10000)
    width: float = Field(ge=1, le=40, allow_inf_nan=False)
    tool: Literal['draw', 'label', 'arrow'] = 'draw'


class RecognizedLabel(BaseModel):
    text: str
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    bbox: tuple[float, float, float, float]
    stroke_indices: list[int] = Field(default_factory=list, exclude=True)
    crop_image: str | None = Field(default=None, exclude=True)


class Annotation(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    labels: list[Stroke] = Field(default_factory=list, max_length=100)
    arrows: list[Stroke] = Field(default_factory=list, max_length=30)
    correction: str | None = Field(default=None, max_length=60)
    target: Point | None = None
    arrow_tail: Point | None = None
    arrow_approach: Point | None = None
    recognition: RecognizedLabel | None = None


class ColorizeRequest(BaseModel):
    width: int = Field(default=1200, ge=100, le=limits['max_dimension'])
    height: int = Field(default=700, ge=100, le=limits['max_dimension'])
    sketch: list[Stroke] = Field(min_length=1, max_length=limits['max_strokes'])
    annotations: list[Annotation] = Field(default_factory=list, max_length=limits['max_annotations'])
    auto_detect: bool = False
    label_strokes: list[Stroke] | None = Field(default=None, max_length=limits['max_strokes'])

    @model_validator(mode='after')
    def validate_budget(self):
        strokes = self.sketch + (self.label_strokes or []) + [s for a in self.annotations for s in a.labels + a.arrows]
        if sum(len(s.points) for s in strokes) > limits['max_total_points']:
            raise ValueError('Too many points. Simplify the drawing.')
        if len({a.id for a in self.annotations}) != len(self.annotations):
            raise ValueError('Annotation IDs must be unique.')
        return self


class DownloadRequest(BaseModel):
    image: str = Field(min_length=1, max_length=settings['app']['max_request_bytes'])
