import base64
from io import BytesIO
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app.models.schemas import Stroke, Annotation
from app.services.color_resolver import resolve_color
from app.services.regions import rasterize, extract_regions, target_region
from app.services.arrows import arrow_target

client = TestClient(app)


def stroke(points, tool='draw'):
    return {'points': [{'x': x, 'y': y} for x, y in points], 'width': 3, 'tool': tool}


def payload():
    return {'width': 200, 'height': 200,
            'sketch': [stroke([(.2,.2),(.8,.2),(.8,.8),(.2,.8),(.2,.2)])],
            'annotations': [{'id': 'red', 'labels': [stroke([(.05,.1),(.1,.1)], 'label')],
                             'correction': 'red', 'target': {'x': .5, 'y': .5}}]}


@pytest.mark.parametrize('name, expected', [('red','#ff0000'), ('light blue','#add8e6'), ('dark green','#006400'), ('navy','#000080')])
def test_colors(name, expected):
    assert resolve_color(name)[0] == expected


def test_uncertain_color_requires_confirmation():
    assert resolve_color('bleu')[0] is None
    assert resolve_color('cloud sandwich') == (None, None)
    assert resolve_color('light navy')[0] is None


def test_closed_region_and_boundary():
    image = rasterize([Stroke(**payload()['sketch'][0])], 200, 200)
    labels, valid = extract_regions(image)
    assert len(valid) == 1
    assert target_region(labels, valid, (.5,.5)) in valid
    assert target_region(labels, valid, (.05,.05)) is None
    assert target_region(labels, valid, (.2,.5), (1,0)) in valid


def test_open_shape_does_not_fill_background():
    image = rasterize([Stroke(**stroke([(.2,.2),(.8,.2),(.8,.8),(.2,.8)]))], 200, 200)
    _, valid = extract_regions(image)
    assert not valid


def test_arrow_direction_and_explicit_grouping():
    a = Annotation(id='a', arrows=[stroke([(.1,.1),(.5,.5)], 'arrow')])
    tip, direction = arrow_target(a, 200, 200)
    assert tip == (.5,.5)
    assert direction[0] > 0 and direction[1] > 0
    with pytest.raises(ValueError):
        arrow_target(Annotation(id='b'), 200, 200)


def test_colorize_preserves_outline_and_hides_notes():
    response = client.post('/api/colorize', json=payload())
    assert response.status_code == 200
    result = response.json()
    assert result['diagnostics'][0]['status'] == 'ok'
    image = Image.open(BytesIO(base64.b64decode(result['image'].split(',')[1])))
    assert image.getpixel((100,100)) == (255,0,0)
    assert image.getpixel((40,100)) == (0,0,0)
    assert image.getpixel((10,20)) == (255,255,255)
    assert client.post('/api/colorize', json=payload()).json()['image'] == result['image']


def test_unclosed_target_diagnostic():
    data = payload(); data['annotations'][0]['target'] = {'x': .05, 'y': .05}
    result = client.post('/api/colorize', json=data).json()
    assert result['diagnostics'][0]['status'] == 'error'


def test_multiple_shapes_and_conflict():
    data = payload()
    data['annotations'].append({**data['annotations'][0], 'id':'blue', 'correction':'blue'})
    result = client.post('/api/colorize', json=data).json()
    assert result['diagnostics'][1]['status'] == 'error'
    assert 'same region' in result['diagnostics'][1]['message']


def test_validation():
    data = payload(); data['sketch'][0]['points'][0]['x'] = 2
    assert client.post('/api/colorize', json=data).status_code == 422
    data = payload(); data['sketch'] = []
    assert client.post('/api/colorize', json=data).status_code == 422
    assert client.get('/api/health').json()['status'] == 'ok'


@pytest.mark.parametrize('size', [200, 600])
def test_normalized_coordinates_scale(size):
    image = rasterize([Stroke(**payload()['sketch'][0])], size, size)
    labels, valid = extract_regions(image)
    assert target_region(labels, valid, (.5,.5)) in valid


def test_independent_rectangle_and_triangle_groups():
    data = payload()
    data['sketch'] = [stroke([(.1,.1),(.4,.1),(.4,.4),(.1,.4),(.1,.1)]),
                      stroke([(.6,.8),(.8,.5),(.95,.8),(.6,.8)])]
    data['annotations'][0]['target'] = {'x': .25, 'y': .25}
    data['annotations'].append({'id': 'blue', 'labels': [stroke([(.5,.1),(.6,.1)], 'label')],
                                'correction': 'light blue', 'arrows': [stroke([(.5,.5),(.8,.7)], 'arrow')]})
    result = client.post('/api/colorize', json=data).json()
    assert all(d['status'] == 'ok' for d in result['diagnostics'])
    assert len({d['region'] for d in result['diagnostics']}) == 2
    image = Image.open(BytesIO(base64.b64decode(result['image'].split(',')[1])))
    assert image.getpixel((50,50)) == (255,0,0)
    assert image.getpixel((159,139)) == (173,216,230)


def test_missing_arrow_and_unknown_color():
    data = payload(); data['annotations'][0].pop('target')
    assert 'Add an arrow' in client.post('/api/colorize', json=data).json()['diagnostics'][0]['message']
    data['annotations'][0]['correction'] = 'sandwich'
    assert 'Could not read a color' in client.post('/api/colorize', json=data).json()['diagnostics'][0]['message']


@pytest.mark.parametrize('text, expected', [('" Reed','#ff0000'),('bluue','#0000ff'),('greeen','#008000')])
def test_duplicate_ocr_letter_resolves_color(text, expected):
    assert resolve_color(text)[0] == expected


def test_valid_color_names_with_repeated_letters_are_unchanged():
    assert resolve_color('green') == ('#008000', None)
    assert resolve_color('yellow') == ('#ffff00', None)
    assert resolve_color('bleu')[0] is None
