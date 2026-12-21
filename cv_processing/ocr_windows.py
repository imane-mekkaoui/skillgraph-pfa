"""Transcrit une page PNG en mémoire via le moteur OCR local de Windows."""
import asyncio
import sys

from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream


async def recognize(png):
    french = next((lang for lang in OcrEngine.available_recognizer_languages
                   if lang.language_tag.startswith("fr-")), None)
    engine = (OcrEngine.try_create_from_language(french) if french
              else OcrEngine.try_create_from_user_profile_languages())
    if not engine:
        raise RuntimeError("Aucune langue OCR disponible")
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(png)
    await writer.store_async()
    writer.detach_stream()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)
    return "\n".join(line.text for line in result.lines)


if __name__ == "__main__":
    sys.stdout.buffer.write(asyncio.run(recognize(sys.stdin.buffer.read())).encode("utf-8"))
