import base64
from threading import Lock

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.routes import decode_png
from config import Settings, settings
from main import app
from schemas import Arrow, ArrowCandidate, Label, Text
from services import association, ocr, regions, rendering


# Encoding images into PNG bytes for testing
def png(image):
    return cv2.imencode('.png', image)[1].tobytes()


# Testing nested region detection and outline preservation
def test_regions_preserve_nested_shapes_and_outlines():
    image = np.full((200, 200, 3), 255, np.uint8)
    cv2.rectangle(image, (20, 20), (180, 180), (0, 0, 0), 3)
    cv2.rectangle(image, (70, 70), (120, 120), (0, 0, 0), 3)
    found, masks = regions.detect(image, settings.regions)
    assert len(found) == 3
    label = Label(id='L1', text='red', color='red', hex='#ff0000', bbox=(0,0,10,10),
                  confidence=1, match_type='exact', match_score=100, source_ids=['T1'])
    from schemas import Association
    match = Association(label_id=label.id, color=label.color, hex=label.hex,
                        region_id=f'R{masks[40,40]}', status='matched')
    colored = rendering.colorize(image, masks, [match])
    assert tuple(colored[40,40]) == (0,0,255)
    assert tuple(colored[90,90]) == (255,255,255)
    assert np.array_equal(colored[image[:,:,0] == 0], image[image[:,:,0] == 0])


# Testing multiword color names and fuzzy matching
def test_multiword_colors_and_fuzzy_fragments():
    raw = [Text(id='T1',text='light',confidence=.9,bbox=(10,10,60,35)),
           Text(id='T2',text='blue',confidence=.9,bbox=(70,10,110,35)),
           Text(id='T3',text='dark green',confidence=.9,bbox=(10,100,110,125))]
    labels = ocr.group_text(raw, settings.ocr)
    assert [label.color for label in labels] == ['lightblue','darkgreen']
    assert ocr.match_color('Jre en',80)[0] == 'green'
    assert ocr.match_color('sandwich',80) is None


# Testing ambiguous arrows pointing between regions
def test_boundary_between_regions_stays_uncolored():
    masks = np.zeros((100,100),np.int32)
    masks[10:90,10:50] = 1
    masks[10:90,51:90] = 2
    xs = np.full(40,50); ys = np.arange(20,60)
    candidate = ArrowCandidate(Arrow(id='A1',bbox=(50,20,51,60),pixel_count=40,tail=(50,20),tip=(50,59)),xs,ys)
    label = Label(id='L1',text='red',color='red',hex='#ff0000',confidence=1,bbox=(40,0,60,10),match_type='exact',match_score=100,source_ids=['T1'])
    target, _, status = association.target_region(candidate,label,masks,12)
    assert target is None and status == 'ambiguous_region'


# Testing PNG transparency handling and configuration validation
def test_png_alpha_and_config_validation():
    image=np.zeros((20,20,4),np.uint8)
    assert np.all(decode_png(png(image),'Drawing') == 255)
    bad=settings.model_dump(); bad['regions']['gap_size_px']=-1
    with pytest.raises(ValueError):
        Settings.model_validate(bad)


# Testing API input validation and empty annotations
def test_multipart_api_validation_and_empty_annotations(monkeypatch):
    class Reader:
        def readtext(self, *args, **kwargs):
            return []
    monkeypatch.setattr(app.state,'reader',Reader(),raising=False)
    monkeypatch.setattr(app.state,'config',settings,raising=False)
    monkeypatch.setattr(app.state,'processing_lock',Lock(),raising=False)
    client=TestClient(app)
    image=np.full((100,100,3),255,np.uint8)
    cv2.rectangle(image,(10,10),(90,90),(0,0,0),3)
    files={'drawing':('drawing.png',png(image),'image/png'), 'annotations':('annotations.png',png(np.full_like(image,255)),'image/png')}
    result=client.post('/api/colorize',files=files).json()
    assert result['warnings'] and not result['associations'] and result['debug_image'] is None
    output=cv2.imdecode(np.frombuffer(base64.b64decode(result['colored_image']),np.uint8),cv2.IMREAD_COLOR)
    assert np.array_equal(output,image)
    assert client.get('/health').json()['ocr_ready'] is True
    assert client.post('/api/colorize',files={'drawing':('drawing.png',b'bad'),'annotations':files['annotations']}).status_code == 400
    assert client.post('/api/colorize',files={'drawing':('drawing.png',png(image[:50])),'annotations':files['annotations']}).status_code == 400
    assert client.post('/api/colorize',files={'drawing':files['drawing']}).status_code == 422
    assert client.post('/api/colorize',files={'drawing':('large.png',b'0'*(16*1024*1024+1)), 'annotations':files['annotations']}).status_code == 413


# Testing color refinement and preservation of other regions
def test_stateless_refinement_preserves_other_regions(monkeypatch):
    monkeypatch.setattr(app.state, 'config', settings, raising=False)
    client = TestClient(app)
    original = np.full((200, 200, 3), 255, np.uint8)
    cv2.rectangle(original, (20, 20), (180, 180), (0, 0, 0), 3)
    cv2.rectangle(original, (70, 70), (120, 120), (0, 0, 0), 3)
    _, masks = regions.detect(original, settings.regions)

    def request(colored, x, y, color, drawing=original):
        return client.post('/api/refine', files={
            'drawing': ('drawing.png', png(drawing), 'image/png'),
            'colored': ('colored.png', png(colored), 'image/png'),
        }, data={'x': str(x), 'y': str(y), 'color': color})

    def output(response):
        assert response.status_code == 200
        return cv2.imdecode(np.frombuffer(base64.b64decode(response.json()['colored_image']), np.uint8), cv2.IMREAD_COLOR)

    first = output(request(original, 40, 40, '#000000'))
    second = output(request(first, 90, 90, '#00ff00'))
    response = request(second, 40, 40, '#0000FF')
    final = output(response)
    assert response.json()['region_id'] == f'R{masks[40, 40]}'
    assert tuple(final[40, 40]) == (255, 0, 0)
    assert tuple(final[90, 90]) == (0, 255, 0)
    assert np.array_equal(final[masks != masks[40, 40]], second[masks != masks[40, 40]])
    assert np.array_equal(final[original[:, :, 0] == 0], original[original[:, :, 0] == 0])
    assert request(final, 5, 5, '#0000ff').status_code == 200
    assert request(final, 20, 40, '#0000ff').status_code == 400
    assert request(final, 200, 40, '#0000ff').status_code == 400
    assert request(final, -1, 40, '#0000ff').status_code == 422
    assert request(final, 40, 40, 'blue').status_code == 422
    assert request(final, 40, 40, '#0000ff', original[:100]).status_code == 400


# Testing region separation using canvas boundaries
@pytest.mark.parametrize('start,end,first,second', [
    ((0, 100), (199, 100), (50, 50), (150, 150)),
    ((100, 0), (100, 199), (50, 50), (150, 150)),
    ((0, 0), (199, 199), (150, 50), (50, 150)),
    ((3, 100), (196, 100), (50, 50), (150, 150)),
])
def test_canvas_edges_enclose_separate_regions(start, end, first, second):
    drawing = np.full((200, 200, 3), 255, np.uint8)
    cv2.line(drawing, start, end, (0, 0, 0), 3)
    found, masks = regions.detect(drawing, settings.regions)
    assert len(found) == 2
    x1, y1 = first
    x2, y2 = second
    assert masks[y1, x1] and masks[y2, x2] and masks[y1, x1] != masks[y2, x2]
    output = rendering.refine(drawing, drawing, masks, int(masks[y1, x1]), '#008000')
    assert tuple(output[y1, x1]) == (0, 128, 0)
    assert tuple(output[y2, x2]) == (255, 255, 255)
    assert np.array_equal(output[drawing[:, :, 0] == 0], drawing[drawing[:, :, 0] == 0])


# Testing background region detection without false separation
def test_canvas_frame_encloses_background_without_false_splits():
    drawing = np.full((200, 200, 3), 255, np.uint8)
    found, masks = regions.detect(drawing, settings.regions)
    assert len(found) == 1 and np.all(masks[5:-5, 5:-5] == 1)
    assert all(abs(value - 100) <= 1 for value in found[0].center)
    cv2.line(drawing, (25, 100), (175, 100), (0, 0, 0), 3)
    found, masks = regions.detect(drawing, settings.regions)
    assert len(found) == 1
    assert masks[50, 50] == masks[150, 150] != 0


# Testing handwriting cropping, bounding boxes and color recognition using mock models
def test_handwriting_crops_keep_detector_coordinates():
    from types import SimpleNamespace
    import torch

    crops = []

    class Detector:
        def detect(self, image, **kwargs):
            assert kwargs['add_margin'] == 0
            return [[[0, 50, 0, 20], [70, 110, 0, 20]]], [[]]

    class Processor:
        image_processor = SimpleNamespace(size={'width': 384, 'height': 384})

        def __call__(self, images, **kwargs):
            crops.append(np.asarray(images))
            return SimpleNamespace(pixel_values=torch.zeros(1))

        def batch_decode(self, *args, **kwargs):
            return ['light' if len(crops) == 1 else 'blue']

    class Model:
        device = 'cpu'

        def generate(self, *args, **kwargs):
            return SimpleNamespace(sequences=torch.tensor([[1]]), scores=())

        def compute_transition_scores(self, *args, **kwargs):
            return torch.tensor([[-.1]])

    reader = ocr.HandwritingReader.__new__(ocr.HandwritingReader)
    reader.detector, reader.processor, reader.model = Detector(), Processor(), Model()
    image = np.full((60, 140, 3), 255, np.uint8)
    image[5:15, 5:45] = (255, 0, 0)
    labels, raw, warnings = ocr.detect_colors(image, reader, settings.ocr)
    assert [item.bbox for item in raw] == [(0, 0, 51, 21), (70, 0, 111, 21)]
    assert labels[0].color == 'lightblue' and labels[0].bbox == (0, 0, 111, 21)
    assert not warnings and all(crop.shape == (384, 384, 3) for crop in crops)
    assert crops[0][192, 192, 2] > crops[0][192, 192, 0]
    assert ocr.match_color('Reed', settings.ocr.fuzzy_cutoff)[0] == 'red'
    