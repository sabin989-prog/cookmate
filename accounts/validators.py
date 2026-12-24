"""Reusable upload checks. Rules come from docs/decisions.md and settings.IMAGE_MAX_UPLOAD_MB."""
from django.conf import settings
from django.core.exceptions import ValidationError

ALLOWED_IMAGE_FORMATS = {"JPEG": "JPG", "PNG": "PNG", "WEBP": "WebP"}
IMAGE_TYPE_MESSAGE = "Please upload a JPG, PNG or WebP picture."


def validate_image_upload(upload, max_mb=None):
    """
    Check a freshly uploaded picture: real JPG, PNG or WebP, and not too large.

    Call it from a form's clean_<field>() AFTER Django's ImageField has run, because
    ImageField opens the file with Pillow and gives us the true format (`upload.image.format`).
    The file extension is never trusted.
    """
    max_mb = settings.IMAGE_MAX_UPLOAD_MB if max_mb is None else max_mb
    if upload.size > max_mb * 1024 * 1024:
        raise ValidationError(f"This picture is too large. The maximum size is {max_mb:g} MB.")

    image_format = getattr(getattr(upload, "image", None), "format", None)
    if image_format not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError(IMAGE_TYPE_MESSAGE)
