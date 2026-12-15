"""Small auditable adapters, with no background fetch or external inference."""

import hashlib
import io
import json

from PIL import Image, ImageOps
from pypdf import PdfReader

PALETTE = {
    "red": (213, 48, 40),
    "orange": (238, 128, 35),
    "yellow": (245, 210, 44),
    "green": (38, 150, 78),
    "teal": (27, 151, 155),
    "blue": (45, 89, 202),
    "purple": (126, 64, 180),
    "pink": (228, 101, 154),
    "black": (25, 25, 25),
    "white": (245, 245, 245),
    "gray": (120, 120, 120),
    "brown": (124, 73, 38),
}
MAX_BYTES = 8 * 1024 * 1024


def decode(kind: str, body: bytes, media_type: str, title: str = ""):
    if not isinstance(body, bytes) or not 0 < len(body) <= MAX_BYTES:
        raise ValueError("expected 1 to 8388608 source bytes")
    if not isinstance(title, str) or len(title) > 512:
        raise ValueError("invalid title")
    if kind == "image":
        if media_type not in {"image/png", "image/jpeg"}:
            raise ValueError("use a PNG or JPEG")
        with Image.open(io.BytesIO(body), formats=("PNG", "JPEG")) as image:
            if image.width * image.height > 16000000 or Image.MIME[image.format] != media_type:
                raise ValueError("image dimensions or type invalid")
            rgb = ImageOps.exif_transpose(image).convert("RGB")
            rgb.thumbnail((96, 96))
            top = sorted(rgb.quantize(colors=12).convert("RGB").getcolors(128), reverse=True)
            count, color = top[0]
            name = min(
                PALETTE, key=lambda label: sum((a - b) ** 2 for a, b in zip(color, PALETTE[label]))
            )
            locator = {
                "method": "palette-v1",
                "rgb": list(color),
                "share": count / (rgb.width * rgb.height),
                "size": [image.width, image.height],
                "label_from_client": title,
            }
            return f"{title} image dominant color = {name}".strip(), locator
    if kind == "document" and media_type == "application/pdf":
        pdf = PdfReader(io.BytesIO(body))
        if pdf.is_encrypted or len(pdf.pages) > 80:
            raise ValueError("encrypted or too many PDF pages")
        pages = [page.extract_text().strip() for page in pdf.pages]
        text = "\n".join(pages)
        loc = {"method": "pdf-text", "pages": []}
        offset = 0
        for i, page in enumerate(pages, 1):
            loc["pages"].append({"page": i, "start": offset, "end": offset + len(page)})
            offset += len(page) + 1
    elif media_type == "text/plain":
        text = body.decode("utf-8").strip()
        loc = {"method": "utf8", "bytes": [0, len(body)]}
    elif kind == "chat" and media_type == "application/json":
        turns = json.loads(body)
        if not isinstance(turns, list) or not all(
            isinstance(t, dict)
            and t.get("role") in {"user", "assistant"}
            and isinstance(t.get("content"), str)
            and t["content"].strip()
            for t in turns
        ):
            raise ValueError("expected a list of role and content turns")
        text = "\n".join(t["role"] + ": " + t["content"] for t in turns)
        loc = {"method": "chat-json", "turns": list(range(len(turns)))}
    else:
        raise ValueError("incompatible media type")
    if not text or len(text) > 200000 or "\0" in text:
        raise ValueError("expected 1 to 200000 extracted characters")
    return text, loc


def checksum(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()
