import os
from pathlib import Path
import pytest
from PIL import Image
from rapidfuzz.distance import Levenshtein
from app.services.handwriting import recognize_image


@pytest.mark.skipif(not os.getenv('RUN_OCR_TEST') and not os.getenv('OCR_SAMPLE'), reason='Set RUN_OCR_TEST=1 to run the pretrained model')
def test_real_handwriting():
    sample = Path(os.getenv('OCR_SAMPLE', str(Path(__file__).parent / 'fixtures' / 'iam_picture.jpeg')))
    expected = os.getenv('OCR_EXPECTED', 'industrie').strip().lower()
    image = Image.open(sample).convert('RGB')
    text, confidence = recognize_image(image)
    assert Levenshtein.distance(text.lower(), expected) <= 1
    assert confidence > .6


@pytest.mark.skipif(not os.getenv('RUN_OCR_TEST'), reason='Set RUN_OCR_TEST=1 to run the pretrained model')
def test_drawn_red_with_v_arrow_end_to_end():
    from app.models.schemas import Stroke, ColorizeRequest
    from app.services.compositor import colorize
    paths = [
        [(330,100),(550,100),(550,330),(330,330),(330,100)],
        [(60,80),(60,50),(65,45),(71,47),(74,53)],
        [(90,64),(108,58),(106,51),(98,47),(90,51),(87,61),(89,73),(97,78),(107,73)],
        [(137,55),(129,49),(120,54),(117,65),(121,76),(130,77),(138,68),(139,30),(137,78)],
        [(160,70),(260,120),(400,220)],
        [(369,217),(400,220),(383,195)],
    ]
    strokes = [Stroke(width=3, points=[{'x':x/600,'y':y/400} for x,y in path]) for path in paths]
    result = colorize(ColorizeRequest(width=601,height=401,sketch=strokes[:1],label_strokes=strokes[1:],auto_detect=True))
    assert len(result['diagnostics']) == 1
    assert result['diagnostics'][0]['status'] == 'ok'
    assert result['diagnostics'][0]['color'] == '#ff0000'
    assert len(result['clean_sketch']) == 1


@pytest.mark.skipif(not os.getenv('RUN_OCR_TEST'), reason='Set RUN_OCR_TEST=1 to run the pretrained model')
def test_red_to_right_of_left_pointing_arrow():
    from app.models.schemas import Stroke, ColorizeRequest
    from app.services.compositor import colorize
    letters = [
        [(60,80),(60,50),(65,45),(71,47),(74,53)],
        [(90,64),(108,58),(106,51),(98,47),(90,51),(87,61),(89,73),(97,78),(107,73)],
        [(137,55),(129,49),(120,54),(117,65),(121,76),(130,77),(138,68),(139,30),(137,78)],
    ]
    paths = [[(100,100),(300,100),(300,280),(100,280),(100,100)],
             [(265,181),(240,180),(268,170),(240,180),(360,165)]]
    paths += [[(x+320,y+110) for x,y in letter] for letter in letters]
    strokes = [Stroke(width=3,points=[{'x':x/600,'y':y/400} for x,y in p]) for p in paths]
    result = colorize(ColorizeRequest(width=601,height=401,sketch=strokes[:1],label_strokes=strokes[1:],auto_detect=True))
    assert len(result['diagnostics']) == 1
    assert result['diagnostics'][0]['status'] == 'ok'
    assert result['diagnostics'][0]['color'] == '#ff0000'
    assert len(result['clean_sketch']) == 1
