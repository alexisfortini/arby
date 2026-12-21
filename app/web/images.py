"""Validate the pixels once, discard metadata and keep upload size bounded."""
from io import BytesIO

from PIL import Image, ImageOps


def photo_bytes(upload):
    if not upload or not upload.filename:
        raise ValueError('Choose a photo first.')
    try:
        with Image.open(upload, formats=('JPEG', 'PNG', 'GIF', 'WEBP')) as source:
            if source.width * source.height > 25_000_000:
                raise ValueError('Image dimensions are too large.')
            picture = ImageOps.exif_transpose(source).convert('RGB')
            picture.thumbnail((2048, 2048))
            output = BytesIO()
            picture.save(output, format='JPEG', quality=88)
            return output.getvalue()
    except Exception as exc:
        raise ValueError('Choose a JPEG, PNG, GIF or WebP photo under 10 MB and 25 megapixels.') from exc
