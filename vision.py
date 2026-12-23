"""Local grayscale OCR. No layout or color lookup in the detector."""

import numpy as np
import csv
import io
import os
import subprocess
from collections import Counter

from PIL import Image
from pathlib import Path
from functools import lru_cache

TARGETS = ("inbox", "notes", "tasks")
POINTS = (160, 480, 800)


@lru_cache(maxsize=3)
def card(name):
    if name not in TARGETS:
        raise ValueError("Unknown card")
    with Image.open(Path(__file__).parent / "web" / (name + ".png")) as image:
        return image.convert("RGB")


def draw_board(order):
    image = Image.new("RGB", (960, 260))
    for i, name in enumerate(order):
        image.paste(card(name), (i * 320, 0))
    return image


def locate(image):
    data = io.BytesIO()
    # Suppress the outer dark canvas by using a mask for ink inside light panels.
    a = np.asarray(image.convert("L"))
    ink = (a < 100) & (np.roll(a, 45, axis=0) > 190) & (np.roll(a, -45, axis=0) > 190)
    gray = Image.fromarray(np.where(ink, 0, 255).astype("uint8"))
    gray.save(data, format="PPM")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "11", "tsv"],
        input=data.getvalue(),
        capture_output=True,
        timeout=2,
        check=True,
        env=dict(os.environ, OMP_THREAD_LIMIT="1"),
    )
    hits = []
    rows = csv.DictReader(io.StringIO(result.stdout.decode()), delimiter="\t")
    for row in rows:
        word = row["text"].lower()
        if word in TARGETS:
            x, y, w, h = (int(row[k]) for k in ("left", "top", "width", "height"))
            hits.append((word, (x + w // 2, y + h // 2), float(row["conf"])))
    counts = Counter(name for name, _, _ in hits)
    return {name: pt for name, pt, score in hits if counts[name] == 1 and score >= 70}
