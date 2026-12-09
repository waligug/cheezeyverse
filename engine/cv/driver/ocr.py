"""Button labels are read with Windows' own English OCR on a small crop (WinRT, Windows only)."""
from __future__ import annotations

import asyncio
import re


def normalize(text: str) -> str:
    return re.sub(r"[^A-Z]", "", (text or "").upper())


def close(a: str, b: str) -> bool:
    """Same word allowing one OCR slip or a truncated end ('TRAININGCAMP' for TRAINING CAMPS)."""
    if abs(len(a) - len(b)) > 2:
        return False
    if len(a) == len(b):
        return sum(1 for x, y in zip(a, b) if x != y) <= 1
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    if len(short) < 4:
        return False
    return long_.startswith(short) or (long_.startswith(short[:4]) and long_.endswith(short[-4:]))


def same(got: str, want: str) -> bool:
    got, want = normalize(got), normalize(want)
    return bool(got) and (got == want or close(got, want))


def read_image(image) -> str:
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    import winrt.windows.foundation  # noqa: F401
    import winrt.windows.foundation.collections  # noqa: F401

    engine = OcrEngine.try_create_from_language(Language("en-US"))
    if engine is None:
        raise RuntimeError("Windows English OCR is unavailable")
    image = image.resize((image.width * 3, image.height * 3)).convert("RGBA")

    async def recognize():
        with SoftwareBitmap.create_copy_with_alpha_from_buffer(
                image.tobytes("raw", "BGRA"), BitmapPixelFormat.BGRA8,
                image.width, image.height, BitmapAlphaMode.IGNORE) as bitmap:
            result = await asyncio.wait_for(engine.recognize_async(bitmap), timeout=5)
            return normalize(result.text)

    return asyncio.run(recognize())


class ButtonReader:
    """OCR with a cache keyed on the crop's bytes: a static button reads identically every poll."""

    def __init__(self, grab, read=read_image):
        self._grab, self._read, self._cache = grab, read, {}

    def text(self, box) -> str:
        image = self._grab(box)
        signature = image.tobytes()
        hit = self._cache.get(box)
        if hit and hit[0] == signature:
            return hit[1]
        text = self._read(image)
        self._cache[box] = (signature, text)
        return text
