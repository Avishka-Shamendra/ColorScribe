import base64
import binascii
from io import BytesIO
from PIL import Image, UnidentifiedImageError
from ..config import settings


def png_bytes(data_url: str) -> bytes:
    prefix = 'data:image/png;base64,'
    if not data_url.startswith(prefix):
        raise ValueError('A PNG image is required.')
    try:
        raw = base64.b64decode(data_url[len(prefix):], validate=True)
        if not raw.endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82'):
            raise ValueError('The PNG image is incomplete.')
        with Image.open(BytesIO(raw)) as image:
            maximum = settings['limits']['max_dimension']
            if image.format != 'PNG' or not (0 < image.width <= maximum and 0 < image.height <= maximum):
                raise ValueError('Invalid PNG dimensions or format.')
            image.verify()
        output = BytesIO()
        with Image.open(BytesIO(raw)) as image:
            image.convert('RGBA').save(output, format='PNG')
        return output.getvalue()
    except (binascii.Error, UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError('The PNG image could not be read.') from exc
