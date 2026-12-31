"""Parse Slicer Next comments locally. Never interpret G-code as executable Python."""

import json
import math
import re

from .const import PROFILES


def profile(material):
    value = str(material).upper().strip()
    return "PLA" if value in ("PLA+", "PLA PLUS") else value


def model_id(name):
    value = " ".join(str(name).casefold().split()).removeprefix("anycubic ")
    if value != "kobra s1":
        raise ValueError("Only the Kobra S1 profile is supported in this beta.")
    return "kobra_s1"


def _polygons(text):
    # Slicer Next's bed-space footprint, never arbitrary SVG from a file.
    polygons = []
    for match in re.finditer(
        r"(?m)^EXCLUDE_OBJECT_DEFINE [^\n]{1,512}?POLYGON=(\[\[.{1,16384}?\]\])", text
    ):
        try:
            path = json.loads(match[1])
            if not isinstance(path, list) or len(path) < 3 or len(path) > 512:
                continue
            if all(
                isinstance(p, list)
                and len(p) == 2
                and all(type(n) in (float, int) and 0 <= n <= 250 for n in p)
                for p in path
            ):
                polygons.append([[round(x, 2), round(y, 2)] for x, y in path])
        except ValueError, RecursionError:
            continue
        if len(polygons) >= 8:
            break
    return polygons


def parse_time(value: str) -> int:
    text = value.strip().lower()
    if match := re.fullmatch(r"(\d+):([0-5]\d):([0-5]\d)", text):
        h, m, s = map(int, match.groups())
        return h * 3600 + m * 60 + s
    if not re.fullmatch(r"(?:\d+\s*[dhms]\s*)+", text):
        return 0
    return sum(
        int(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u]
        for n, u in re.findall(r"(\d+)\s*([dhms])", text)
    )


def metadata(head: bytes, tail: bytes) -> dict:
    if b"\x00" in head or b"\x00" in tail or head.startswith(b"PK\x03\x04"):
        raise ValueError("Expected a plain-text G-code file.")
    text = (head + b"\n" + tail).decode("utf-8-sig", "replace")

    def field(name):
        m = re.search(
            r"(?im)^;[ \t]*" + re.escape(name) + r"[ \t]*[:=][ \t]*([^\r\n;]{1,2048})",
            text,
        )
        return m[1].strip() if m else ""

    model = model_id(field("printer_model"))
    if not re.search(r"(?m)^G0?1\s+[^\n;]{0,200}\bE-?\d", text):
        raise ValueError("No extrusion moves in G-code.")
    data = json.loads(field("paint_info") or "[]")
    if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
        raise ValueError("One Slicer Next material with paint_info is required.")
    material = str(data[0].get("material_type", "")).strip().upper()
    if profile(material) not in PROFILES or profile(
        field("filament_type") or material
    ) != profile(material):
        raise ValueError("Unsupported or inconsistent material profile.")
    nozzle = field("nozzle_diameter")
    if not re.fullmatch(r"\d(?:\.\d{1,3})?", nozzle) or not 0.1 <= float(nozzle) <= 1.2:
        raise ValueError("Missing or invalid nozzle diameter.")
    color = field("filament_colour")
    layers = field("total layer number")
    seconds = 0
    for name in (
        "total estimated time",
        "estimated printing time (normal mode)",
        "estimated printing time",
        "model printing time",
    ):
        seconds = parse_time(field(name))
        if seconds:
            break
    if not seconds and re.fullmatch(r"\d{1,8}", field("TIME")):
        seconds = int(field("TIME"))
    grams = field("total filament used [g]") or field("filament used [g]")
    return {
        "model": model,
        "nozzle": float(nozzle),
        "footprints": _polygons(text),
        "color": color if re.fullmatch(r"#[a-fA-F0-9]{6}", color) else None,
        "layers": int(layers) if re.fullmatch(r"\d{1,6}", layers) else None,
        "seconds": seconds,
        "minutes": math.ceil(seconds / 60),
        "grams": float(grams) if re.fullmatch(r"\d{1,6}(?:\.\d+)?", grams) else None,
        "material": material,
    }
