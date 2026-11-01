import base64
from io import BytesIO
from PIL import Image
from app.models.schemas import Stroke, ColorizeRequest, RecognizedLabel
from app.services.regions import rasterize, extract_regions, target_region
from app.services.compositor import colorize


def stroke(points, width=3):
    return Stroke(width=width, points=[{'x': x/600, 'y': y/400} for x,y in points])


def decoded(result):
    return Image.open(BytesIO(base64.b64decode(result['image'].split(',')[1])))


def test_edge_divider_and_unpartitioned_background():
    labels, valid = extract_regions(rasterize([stroke([(0,200),(600,200)])], 601,401))
    sky = target_region(labels,valid,(.5,.25))
    ground = target_region(labels,valid,(.5,.75))
    assert sky in valid and ground in valid and sky != ground
    for marks in ([], [stroke([(100,200),(500,200)])]):
        _, valid = extract_regions(rasterize(marks,601,401))
        assert not valid


def test_nested_shape_and_outline_preservation():
    outer = stroke([(100,80),(500,80),(500,350),(100,350),(100,80)])
    window = stroke([(200,150),(300,150),(300,250),(200,250),(200,150)])
    result = colorize(ColorizeRequest(width=601,height=401,sketch=[outer,window],annotations=[{
        'id':'house','labels':[stroke([(20,20),(40,20)])], 'correction':'red', 'target':{'x':.7,'y':.5}}]))
    image = decoded(result)
    assert image.getpixel((420,200)) == (255,0,0)
    assert image.getpixel((250,200)) == (255,255,255)
    assert image.getpixel((200,200)) == (0,0,0)
    assert image.getpixel((100,200)) == (0,0,0)
    assert image.getpixel((20,20)) == (255,255,255)


def test_curved_arrow_uses_local_direction_and_label_side(monkeypatch):
    monkeypatch.setattr('app.services.detection.recognize',lambda *args, **kwargs:[RecognizedLabel(text='Reed',confidence=.95,bbox=(528,78,557,113))])
    shape = stroke([(350,200),(480,200),(480,340),(350,340),(350,200)])
    shaft = stroke([(500,100),(400,100),(300,160),(300,260),(360,300),(420,260)])
    head = stroke([(395,264),(420,260),(407,287)])
    word = [stroke([(530,80),(530,110)]),stroke([(545,80),(555,100),(545,110)])]
    request = ColorizeRequest(width=601,height=401,sketch=[shape],label_strokes=[shaft,head,*word],auto_detect=True)
    result = colorize(request)
    row = result['diagnostics'][0]
    assert row['status'] == 'ok'
    assert row['arrow_tip'] == {'x':420.0,'y':260.0}
    assert row['color'] == '#ff0000'
    assert row['region'] is not None
    assert len(result['annotations'][0]['labels']) == 2
    assert len(result['clean_sketch']) == 1
    image = decoded(result)
    assert image.getpixel((420,260)) == (255,0,0)
    assert image.getpixel((530,90)) == (255,255,255)
    # The same tip on a boundary must probe along the final curve segment.
    request.sketch = [stroke([(420,200),(550,200),(550,340),(420,340),(420,200)])]
    assert colorize(request)['diagnostics'][0]['status'] == 'ok'


def test_small_gap_repair_does_not_close_large_openings():
    for gap, expected in [(5,True),(40,False)]:
        shape = stroke([(100,300-gap),(100,100),(400,100),(400,300),(100,300)],width=4)
        labels, valid = extract_regions(rasterize([shape],601,401))
        assert (target_region(labels,valid,(.4,.5)) is not None) == expected
        assert target_region(labels,valid,(.05,.05)) is None
