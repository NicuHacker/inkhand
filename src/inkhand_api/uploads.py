"""Reading uploaded photos safely, and serving stored ones."""
from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np
from fastapi import HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError

from .config import Settings


def read_image(upload: UploadFile, settings: Settings) -> np.ndarray:
    """Decode an uploaded photo to a BGR array, enforcing size limits before decoding.

    OpenCV applies the EXIF orientation while decoding, so phone photos come out upright.
    """
    data = upload.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"The file is larger than {settings.max_upload_mb:g} MB.")
    try:
        with Image.open(io.BytesIO(data)) as im:          # reads the header only
            w, h = im.size
    except (UnidentifiedImageError, OSError) as e:
        raise HTTPException(415, "That file is not an image OpenCV can read (use JPG or PNG).") from e
    if w * h > settings.max_pixels:
        raise HTTPException(413, f"The image is {w}x{h}; the limit is {settings.max_pixels / 1e6:g} megapixels.")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(415, "That file is not an image OpenCV can read (use JPG or PNG).")
    return img


def save_image(img: np.ndarray, path: Path) -> None:
    """Store as lossless PNG: pixels only, so EXIF metadata (GPS, device, time) is dropped."""
    if not cv2.imwrite(str(path), img):
        raise OSError(f"could not write {path.name}")


def load_image(path: Path) -> np.ndarray:
    img = cv2.imread(str(path))
    if img is None:
        raise FileNotFoundError(path.name)
    return img


def image_response(path: Path, max_width: int | None) -> Response:
    """A stored photo as JPEG, optionally downscaled for display (coordinates stay in full-size pixels)."""
    img = load_image(path)
    if max_width and img.shape[1] > max_width:
        f = max_width / img.shape[1]
        img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    ok, data = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return Response(data.tobytes(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})
