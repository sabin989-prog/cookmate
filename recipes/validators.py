"""Server-side checks for uploaded recipe videos (Member 2, Week 2 Day 2).

Rules from the decision log: MP4 or WebM only, maximum 50 MB. The limit is read
from settings (RECIPE_VIDEO_MAX_MB, default 50) so it can change without code edits.
The file's real header is checked as well as its extension, because the extension
and the browser's content type are easy to fake.
"""
import os

from django.conf import settings
from django.core.exceptions import ValidationError

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".webm"}
WEBM_SIGNATURE = b"\x1a\x45\xdf\xa3"  # EBML header at the start of every WebM file


def max_video_mb():
    return int(getattr(settings, "RECIPE_VIDEO_MAX_MB", 50))


def validate_video(upload):
    """Raise ValidationError unless `upload` is an MP4 or WebM within the size limit."""
    max_mb = max_video_mb()
    if upload.size > max_mb * 1024 * 1024:
        raise ValidationError(f"Video is too large. The maximum size is {max_mb} MB.")

    extension = os.path.splitext(upload.name)[1].lower()
    if extension not in ALLOWED_VIDEO_EXTENSIONS:
        raise ValidationError("Unsupported video type. Use MP4 or WebM.")

    header = upload.read(12)
    upload.seek(0)  # leave the file ready to be saved
    is_mp4 = header[4:8] == b"ftyp"
    is_webm = header[:4] == WEBM_SIGNATURE
    if (extension == ".mp4" and not is_mp4) or (extension == ".webm" and not is_webm):
        raise ValidationError("This file is not a valid MP4 or WebM video.")
