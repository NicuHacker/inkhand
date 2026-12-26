"""Small helpers shared by the API tests."""
import io
import time

import cv2
import numpy as np


def png_bytes(img: np.ndarray) -> bytes:
    return cv2.imencode(".png", img)[1].tobytes()


def decode(data: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


def upload(client, url: str, data: bytes, name: str = "photo.png", ctype: str = "image/png"):
    return client.post(url, files={"file": (name, io.BytesIO(data), ctype)})


def worksheet_image() -> np.ndarray:
    """A clean synthetic worksheet: three long dark printed lines."""
    img = np.full((600, 900, 3), 235, np.uint8)
    for y in (150, 230, 310):
        cv2.line(img, (60, y), (840, y + 3), (40, 40, 40), 2)
    return img


def wait_for_job(client, job_id: str, timeout: float = 15.0) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] in ("done", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish")


SHEET = [[60, 40], [440, 55], [430, 610], [50, 595]]


def sheet_photo() -> np.ndarray:
    """A blank light sheet lying askew on a dark desk (corners `SHEET`)."""
    img = np.full((660, 500, 3), (40, 60, 90), np.uint8)
    cv2.fillConvexPoly(img, np.int32(SHEET), (235, 238, 240))
    return img
