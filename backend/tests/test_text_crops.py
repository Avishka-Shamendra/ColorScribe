import base64
from io import BytesIO

import numpy as np
from PIL import Image, ImageChops

from app.models.schemas import Stroke
from app.services.handwriting import recognize, prepare_image
from app.services.text_crops import group_strokes, crop_strokes


def stroke(points, tool='label', width=3):
    return Stroke(points=[{'x':x/600,'y':y/400} for x,y in points], width=width, tool=tool)


def test_phrase_spacing_rows_and_detached_dot():
    top = [stroke([(x,50),(x,75)]) for x in (20,35,50,95,110,125)]
    dot = stroke([(35,40),(36,40)])
    bottom = [stroke([(x,120),(x,145)]) for x in (20,35,50)]
    distant = stroke([(300,50),(300,75)])
    groups = group_strokes([*top,dot,*bottom,distant],601,401)
    assert sorted(map(sorted,groups)) == [list(range(7)),[7,8,9],[10]]


def test_crop_excludes_arrows_and_preserves_edge_ink(monkeypatch):
    letters = [stroke([(0,20),(0,50)],width=5),stroke([(20,20),(25,30),(20,50)])]
    arrows = [stroke([(0,35),(80,35)],tool='arrow'),stroke([(30,70),(10,10)])]
    crops = []
    monkeypatch.setattr('app.services.handwriting.recognize_image',lambda image: (crops.append(image) or 'red',.95))
    result = recognize(letters+arrows,601,401,excluded={3})
    assert len(result) == 1
    assert result[0].stroke_indices == [0,1]
    expected, box = crop_strokes(letters,601,401)
    assert result[0].bbox == box
    assert ImageChops.difference(crops[0],expected).getbbox() is None
    preview = Image.open(BytesIO(base64.b64decode(result[0].crop_image.split(',')[1])))
    assert ImageChops.difference(preview,expected).getbbox() is None
    assert min(ImageChops.invert(expected).getbbox()[:2]) >= 8


def test_model_input_keeps_aspect_ratio():
    image = Image.new('RGB',(200,50),'black')
    prepared = prepare_image(image,(384,384))
    assert prepared.size == (384,384)
    ink = np.asarray(prepared).mean(axis=2) < 128
    y,x = np.where(ink)
    assert abs((x.max()-x.min()+1)/(y.max()-y.min()+1)-4) < .05
