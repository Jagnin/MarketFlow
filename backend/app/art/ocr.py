"""Optional Windows text-location hints. OCR never supplies the replacement text."""

import asyncio
import math
import sys

from pydantic import BaseModel


class Region(BaseModel):
    text: str
    top: int
    bottom: int


class Scan(BaseModel):
    available: bool
    regions: list[Region]


def collect(lines, height: int, found: list[Region]) -> None:
    for line in lines:
        text = line.text.replace(" ", "").strip()
        if not text or not any(ch.isalnum() for ch in text):
            continue
        boxes = [word.bounding_rect for word in line.words]
        if not boxes:
            continue
        start = max(0, math.floor(100 * min(b.y for b in boxes) / height))
        end = min(100, math.ceil(100 * max(b.y + b.height for b in boxes) / height))
        if start >= end or any(start < earlier.bottom and end > earlier.top for earlier in found):
            continue
        found.append(Region(text=text[:60], top=start, bottom=end))


async def _recognize(data: bytes) -> Scan:
    # Lazy imports let manual typesetting work even without a Windows OCR language pack.
    import winrt.windows.foundation.collections  # noqa: F401
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import (
        BitmapAlphaMode,
        BitmapDecoder,
        BitmapPixelFormat,
        BitmapTransform,
        ColorManagementMode,
        ExifOrientationMode,
    )
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = OcrEngine.try_create_from_language(Language("zh-Hans-CN"))
    if engine is None:
        return Scan(available=False, regions=[])

    stream = InMemoryRandomAccessStream()
    try:
        writer = DataWriter(stream)
        writer.write_bytes(data)
        await writer.store_async()
        writer.detach_stream()
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        width, height = decoder.oriented_pixel_width, decoder.oriented_pixel_height
        found: list[Region] = []
        # Two input scales catch both small labels and large stylized headings.
        for scale in (min(1.4, 1750 / max(width, height)), min(0.5, 640 / max(width, height))):
            transform = BitmapTransform()
            transform.scaled_width = max(1, int(decoder.pixel_width * scale))
            transform.scaled_height = max(1, int(decoder.pixel_height * scale))
            bitmap = await decoder.get_software_bitmap_async(
                BitmapPixelFormat.BGRA8,
                BitmapAlphaMode.IGNORE,
                transform,
                ExifOrientationMode.RESPECT_EXIF_ORIENTATION,
                ColorManagementMode.DO_NOT_COLOR_MANAGE,
            )
            try:
                result = await engine.recognize_async(bitmap)
                collect(result.lines, bitmap.pixel_height, found)
            finally:
                bitmap.close()
        return Scan(available=True, regions=sorted(found, key=lambda r: r.top)[:12])
    finally:
        stream.close()


def recognize(data: bytes) -> Scan:
    if sys.platform == "win32":
        try:
            return asyncio.run(asyncio.wait_for(_recognize(data), timeout=10))
        except ImportError, OSError, RuntimeError, ValueError:
            pass
    return Scan(available=False, regions=[])
