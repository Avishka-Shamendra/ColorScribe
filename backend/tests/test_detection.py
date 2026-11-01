import pytest

from app.models.schemas import Stroke, ColorizeRequest, RecognizedLabel
from app.services.detection import detect_arrows, detect_annotations
from app.services.compositor import colorize


def stroke(points):
    return Stroke(width=3, points=[{'x': x/600, 'y': y/400} for x, y in points])


def scene(single=False, reverse=False):
    shape = stroke([(330,100),(550,100),(550,330),(330,330),(330,100)])
    word = [stroke([(70,170),(70,190)]), stroke([(85,170),(90,180),(85,190)]), stroke([(105,165),(105,190)])]
    shaft = [(140,180),(400,220)]
    if reverse:
        shaft.reverse()
    arrows = [stroke(shaft),stroke([(400,220),(376,200)]),stroke([(400,220),(370,232)])]
    if single:
        arrows = [stroke([(140,180),(400,220),(376,200),(400,220),(370,232)])]
    return [shape, *word, *arrows]


@pytest.mark.parametrize('single,reverse', [(False,False),(True,False),(False,True)])
def test_stroke_arrow_geometry(single, reverse):
    arrows, _ = detect_arrows(scene(single, reverse), 601, 401)
    assert len(arrows) == 1
    assert tuple(arrows[0][1]) == (400,220)


def test_text_strokes_and_box_association(monkeypatch):
    strokes = scene()
    calls = []
    def recognize(layer, width, height, excluded=()):
        calls.append([stroke for i, stroke in enumerate(layer) if i not in excluded])
        return [RecognizedLabel(text='Reed', confidence=.95, bbox=(68,163,108,193))]
    monkeypatch.setattr('app.services.detection.recognize', recognize)
    result = colorize(ColorizeRequest(width=601,height=401,sketch=strokes[:1],label_strokes=strokes[1:],auto_detect=True))
    assert calls == [strokes[1:4]]
    row = result['diagnostics'][0]
    assert row['status'] == 'ok'
    assert row['color'] == '#ff0000'
    assert row['recognized_text'] == 'Reed'
    assert row['bbox'] == (68,163,108,193)
    assert row['confidence'] == .95
    assert row['arrow_tip'] == {'x':400.0,'y':220.0}
    assert len(result['annotations'][0]['labels']) == 3
    assert len(result['clean_sketch']) == 1


def test_unmatched_word_and_low_confidence(monkeypatch):
    monkeypatch.setattr('app.services.detection.recognize', lambda *args, **kwargs: [
        RecognizedLabel(text='red',confidence=.2,bbox=(68,163,108,193))])
    strokes = scene()
    result = colorize(ColorizeRequest(width=601,height=401,sketch=strokes[:1],label_strokes=strokes[1:],auto_detect=True))
    assert result['diagnostics'][0]['color'] is None
    assert result['diagnostics'][0]['status'] == 'error'
    _, groups, _ = detect_annotations(strokes[1:4],601,401)
    assert len(groups) == 1
    assert groups[0].target is None


def test_v_shaped_arrowhead_and_curved_shaft():
    strokes = scene()[:4] + [stroke([(140,180),(210,140),(290,170),(400,220)]),
                            stroke([(376,200),(400,220),(370,232)])]
    arrows, _ = detect_arrows(strokes,601,401)
    assert len(arrows) == 1
    assert tuple(arrows[0][1]) == (400,220)
