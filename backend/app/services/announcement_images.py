"""Announcement posters (2026-12-16): checked, turned the right way up and
saved as WebP under uploads/announcements/ (kept across deploys, like reward
photos): a sharp full-size copy for the poster viewer (up to 2000 px on the
long side) and a small one for banners and the student feed (up to 640 px)."""
from __future__ import annotations

import io
import secrets
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

UPLOAD_DIR = Path("uploads/announcements")
MAX_BYTES = 8 * 1024 * 1024
FULL_SIDE = 2000
THUMB_SIDE = 640


class PosterError(ValueError):
    pass


def _Open(Data: bytes) -> Image.Image:
    if not Data:
        raise PosterError("Choose a poster to upload.")
    if len(Data) > MAX_BYTES:
        raise PosterError("The poster is bigger than 8 MB. Choose a smaller file.")
    try:
        with Image.open(io.BytesIO(Data)) as Probe:
            Probe.verify()
        Picture = Image.open(io.BytesIO(Data))
        Picture.load()
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise PosterError("That file isn't an image we can read. Use a JPG, PNG or WebP.")
    if Picture.format not in ("JPEG", "PNG", "WEBP"):
        raise PosterError("Use a JPG, PNG or WebP image.")
    if Picture.width < 400 or Picture.height < 400:
        raise PosterError("The poster is too small. Use one at least 400 × 400 pixels.")
    Picture = ImageOps.exif_transpose(Picture)
    if Picture.mode in ("RGBA", "LA", "P"):
        Picture = Picture.convert("RGBA")
        Flat = Image.new("RGB", Picture.size, (255, 255, 255))
        Flat.paste(Picture, mask=Picture.split()[-1])
        Picture = Flat
    return Picture.convert("RGB")


def _Webp(Picture: Image.Image, Side: int, Quality: int) -> tuple[bytes, int, int]:
    Copy = Picture.copy()
    Copy.thumbnail((Side, Side), Image.LANCZOS)
    Out = io.BytesIO()
    Copy.save(Out, "WEBP", quality=Quality, method=6)
    return Out.getvalue(), Copy.width, Copy.height


def SavePoster(Data: bytes, Prefix: str) -> dict:
    """Returns {"imageUrl", "thumbUrl", "width", "height"} (of the full copy)."""
    Picture = _Open(Data)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    Safe = "".join(Ch if Ch.isalnum() or Ch in "-_" else "-" for Ch in Prefix)[:40] or "poster"
    Stem = f"{Safe}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(3)}"
    Full, Width, Height = _Webp(Picture, FULL_SIDE, 90)
    Thumb, _, _ = _Webp(Picture, THUMB_SIDE, 86)
    (UPLOAD_DIR / f"{Stem}.webp").write_bytes(Full)
    (UPLOAD_DIR / f"{Stem}-thumb.webp").write_bytes(Thumb)
    return {"imageUrl": f"/uploads/announcements/{Stem}.webp", "thumbUrl": f"/uploads/announcements/{Stem}-thumb.webp", "width": Width, "height": Height}
