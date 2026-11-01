import base64
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_png_download_and_validation():
    stream = BytesIO()
    Image.new('RGB', (100, 100), 'red').save(stream, format='PNG')
    image = 'data:image/png;base64,' + base64.b64encode(stream.getvalue()).decode()
    response = client.post('/api/download', json={'image': image})
    assert response.status_code == 200
    assert response.headers['content-type'] == 'image/png'
    assert response.headers['content-disposition'].startswith('attachment;')
    assert Image.open(BytesIO(response.content)).getpixel((0, 0)) == (255, 0, 0, 255)
    for invalid in ('data:image/jpeg;base64,AAAA', 'data:image/png;base64,@@', image[:-8]):
        assert client.post('/api/download', json={'image': invalid}).status_code == 422


def test_single_docs_page():
    assert client.get('/docs').status_code == 200
    assert client.get('/redoc').status_code == 404
    assert client.get('/openapi.json').status_code == 200
