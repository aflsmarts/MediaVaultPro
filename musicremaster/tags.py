"""Tag reading, cleaning and the universal writer: ID3v2.3 (UTF-16, read by
Windows Explorer, phones and most car stereos) plus a transliterated ID3v1.1
footer for old head units that only understand v1."""
from __future__ import annotations

import io
import re
import struct
from pathlib import Path

import mutagen
from mutagen.id3 import (APIC, COMM, ID3, TALB, TCOM, TCON, TDRC, TIT2, TPE1, TPE2, TPOS,
                         TRCK, ID3NoHeaderError)

from .util import to_ascii

FIELDS = ["title", "artist", "album", "albumartist", "year", "genre", "track", "disc", "composer", "comment"]
_FRAME = {"title": TIT2, "artist": TPE1, "album": TALB, "albumartist": TPE2, "year": TDRC,
          "genre": TCON, "track": TRCK, "disc": TPOS, "composer": TCOM}
_EASY_KEYS = {"title": "title", "artist": "artist", "album": "album", "albumartist": "albumartist",
              "year": "date", "genre": "genre", "track": "tracknumber", "disc": "discnumber",
              "composer": "composer"}

# Windows-1252 / Latin-1 mojibake of UTF-8: "à®¤" (Tamil), "Ø§Ù" (Arabic), "Ã©" (Latin)
_MOJIBAKE = re.compile(r"(?:[ÃÂàáâØÙÚÛ][\x80-\xBF€‚ƒ„…†‡ˆ‰Š‹ŒŽ‘’“”•–—˜™š›œžŸ¡-¿])")


def looks_mojibake(s: str) -> bool:
    return bool(s) and len(_MOJIBAKE.findall(s)) >= 1


def fix_mojibake(s: str) -> str:
    if not looks_mojibake(s):
        return s
    raw = bytearray()
    for ch in s:  # mixed cp1252/latin-1 round trip covers both ways the damage happens
        try:
            raw += ch.encode("cp1252")
        except UnicodeEncodeError:
            try:
                raw += ch.encode("latin-1")
            except UnicodeEncodeError:
                return s
    try:
        fixed = raw.decode("utf-8")
    except UnicodeDecodeError:
        return s
    return fixed if not looks_mojibake(fixed) else s


def clean_text(s: str, junk: list[str]) -> str:
    if not s:
        return s
    s = fix_mojibake(str(s)).replace("_", " ").replace("\x00", "")
    for pat in junk:
        s = re.sub(pat, " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*-\s*-\s*", " - ", s)
    s = re.sub(r"\s+", " ", s).strip(" -_.,|")
    return s


def read_tags(path: Path) -> dict:
    """Normalised tag dict for any format mutagen understands."""
    out = {k: "" for k in FIELDS}
    out.update(v2_version="", has_v1=False, has_cover=False, cover=None)
    if path.suffix.lower() == ".mp3":
        out["has_v1"] = _has_v1(path)
        try:
            id3 = ID3(path)
        except ID3NoHeaderError:
            id3 = None
        except Exception:
            id3 = None
        if id3 is not None:
            out["v2_version"] = f"2.{id3.version[1]}"
            for k, cls in _FRAME.items():
                fr = id3.get(cls.__name__)
                if fr is not None and fr.text:
                    out[k] = str(fr.text[0])
            comms = id3.getall("COMM")
            if comms and comms[0].text:
                out["comment"] = str(comms[0].text[0])
            pics = id3.getall("APIC")
            if pics:
                front = next((p for p in pics if p.type == 3), pics[0])
                out["has_cover"], out["cover"] = True, front.data
        elif out["has_v1"]:
            out.update(_read_v1(path))
        return out
    try:
        f = mutagen.File(path, easy=True)
    except Exception:
        f = None
    if f is not None and f.tags:
        for k, ek in _EASY_KEYS.items():
            v = f.tags.get(ek)
            if v:
                out[k] = str(v[0])
    try:
        raw = mutagen.File(path)
        if raw is not None and raw.tags is not None:
            if "covr" in raw.tags and raw.tags["covr"]:  # MP4
                out["has_cover"], out["cover"] = True, bytes(raw.tags["covr"][0])
            pics = getattr(raw, "pictures", None)       # FLAC
            if pics:
                out["has_cover"], out["cover"] = True, pics[0].data
    except Exception:
        pass
    return out


def _has_v1(path: Path) -> bool:
    try:
        with open(path, "rb") as fh:
            fh.seek(-128, 2)
            return fh.read(3) == b"TAG"
    except OSError:
        return False


def _read_v1(path: Path) -> dict:
    with open(path, "rb") as fh:
        fh.seek(-128, 2)
        b = fh.read(128)

    def s(x):
        return x.split(b"\x00")[0].decode("latin-1").strip()

    d = {"title": s(b[3:33]), "artist": s(b[33:63]), "album": s(b[63:93]), "year": s(b[93:97])}
    if b[125] == 0 and b[126]:
        d["track"] = str(b[126])
    return d


def prepare_cover(data: bytes | None, max_px: int) -> tuple[bytes, str] | None:
    """Downscale to a baseline JPEG (car stereos often reject PNG/progressive/large)."""
    if not data:
        return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im = im.convert("RGB")
        if max(im.size) > max_px:
            im.thumbnail((max_px, max_px))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88, progressive=False, optimize=True)
        return buf.getvalue(), "image/jpeg"
    except Exception:
        mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
        return data, mime


def _v1_genre(genre: str) -> int:
    from mutagen.id3 import TCON as _T
    names = [g.lower() for g in _T.GENRES]
    g = (genre or "").lower()
    return names.index(g) if g in names else 255


def _v1_block(tags: dict, transliterate: bool) -> bytes:
    def enc(v, n):
        v = str(v or "")
        if transliterate:
            v = to_ascii(v)
        return v.encode("latin-1", "replace")[:n].ljust(n, b"\x00")

    track = 0
    m = re.match(r"\d+", str(tags.get("track") or ""))
    if m:
        track = min(int(m.group()), 255)
    year = re.match(r"\d{4}", str(tags.get("year") or ""))
    return (b"TAG" + enc(tags.get("title"), 30) + enc(tags.get("artist"), 30)
            + enc(tags.get("album"), 30) + enc(year.group() if year else "", 4)
            + enc(tags.get("comment"), 28) + b"\x00" + struct.pack("B", track)
            + struct.pack("B", _v1_genre(tags.get("genre", ""))))


def write_tags(path: Path, tags: dict, cover: bytes | None = None, cover_max_px: int = 500,
               transliterate_v1: bool = True) -> None:
    """Replace all tags on an MP3 with clean ID3v2.3 + ID3v1.1."""
    if path.suffix.lower() != ".mp3":
        raise ValueError("Only MP3 files take ID3 tags; remaster other formats to MP3 first")
    try:
        ID3(path).delete(path, delete_v1=True, delete_v2=True)
    except ID3NoHeaderError:
        _strip_v1(path)
    id3 = ID3()
    for k, cls in _FRAME.items():
        v = str(tags.get(k) or "").strip()
        if v:
            id3.add(cls(encoding=1, text=[v]))  # UTF-16 with BOM: the v2.3-safe Unicode
    if tags.get("comment"):
        id3.add(COMM(encoding=1, lang="eng", desc="", text=[str(tags["comment"])]))
    pic = prepare_cover(cover, cover_max_px)
    if pic:
        id3.add(APIC(encoding=0, mime=pic[1], type=3, desc="Cover", data=pic[0]))
    id3.save(path, v1=0, v2_version=3, v23_sep="/", padding=lambda info: 1024)
    _strip_v1(path)
    with open(path, "ab") as fh:
        fh.write(_v1_block(tags, transliterate_v1))


def _strip_v1(path: Path) -> None:
    if _has_v1(path):
        with open(path, "r+b") as fh:
            fh.seek(-128, 2)
            fh.truncate()
