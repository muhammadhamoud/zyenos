"""Avatar uploads are stored as small square thumbnails, never as the original file."""

import uuid
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

AVATAR_SIZE = 256                   # px, square
AVATAR_MAX_UPLOAD = 8 * 1024 * 1024  # bytes accepted before resizing
AVATAR_FORMAT, AVATAR_EXT = 'WEBP', 'webp'


def make_avatar_thumbnail(upload) -> ContentFile:
    """Centre-crop to a square, resize to AVATAR_SIZE, strip metadata, encode as WebP."""
    if upload.size and upload.size > AVATAR_MAX_UPLOAD:
        raise ValidationError(f'The photo is larger than {AVATAR_MAX_UPLOAD // (1024 * 1024)} MB.')
    try:
        upload.seek(0)
        image = Image.open(upload)
        image = ImageOps.exif_transpose(image)  # phone photos: honour the rotation flag
    except (UnidentifiedImageError, OSError):
        raise ValidationError('This file is not an image we can read (use JPG, PNG or WebP).')
    image = image.convert('RGBA' if image.mode in ('RGBA', 'LA', 'P') else 'RGB')
    image = ImageOps.fit(image, (AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    image.save(buffer, AVATAR_FORMAT, quality=85, method=6)
    return ContentFile(buffer.getvalue(), name=f'{uuid.uuid4().hex}.{AVATAR_EXT}')


def delete_file(field_file):
    """Remove a stored file (old avatar) without touching the model row."""
    if field_file and field_file.name:
        field_file.storage.delete(field_file.name)
