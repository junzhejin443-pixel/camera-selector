"""Shared field normalization for camera scrapers."""
from __future__ import annotations

import math
import re
from typing import Any


INTERFACE_MAP = {
    "usb 3.0": "USB3",
    "usb3": "USB3",
    "usb 3": "USB3",
    "usb3.0": "USB3",
    "usb3.1": "USB3",
    "usb3.2": "USB3",
    "usb 3.1": "USB3",
    "usb 3.2": "USB3",
    "u3": "USB3",
    "u3v": "USB3",
    "usb3 vision": "USB3",
    "usb 2.0": "USB2",
    "usb2": "USB2",
    "usb2.0": "USB2",
    "usb 2": "USB2",
    "usb10": "USB10",
    "usb 10": "USB10",
    "gige": "GigE",
    "1gige": "GigE",
    "1 gige": "GigE",
    "gigabit ethernet": "GigE",
    "gige vision": "GigE",
    "gige vision (poe)": "GigE",
    "gige poe": "GigE",
    "dual gige": "2GigE",
    "dualgige": "2GigE",
    "2gige": "2GigE",
    "2 gige": "2GigE",
    "2.5gige": "2.5GigE",
    "2.5 gige": "2.5GigE",
    "5gige": "5GigE",
    "5 gige": "5GigE",
    "10gige": "10GigE",
    "10 gige": "10GigE",
    "10g": "10GigE",
    "10 gigabit ethernet": "10GigE",
    "10gige-fiber": "10GigE-Fiber",
    "10gige fiber": "10GigE-Fiber",
    "10gige/gige": "10GigE",
    "25gige": "25GigE",
    "25 gige": "25GigE",
    "100gige": "100GigE",
    "100 gige": "100GigE",
    "coaxpress (cxp-12)": "CXP",
    "coaxpress": "CXP",
    "cxp": "CXP",
    "cxp-12": "CXP12",
    "cxp12": "CXP12",
    "cxp-6": "CXP6",
    "cxp6": "CXP6",
    "cxp-over-fiber": "CXP Fiber",
    "cxp fiber": "CXP Fiber",
    "cxp-fiber": "CXP Fiber",
    "coaxpress-over-fiber": "CXP Fiber",
    "coaxpress over fiber": "CXP Fiber",
    "cxp1": "CXP",
    "cxp4": "CXP",
    "camera link": "CL",
    "cameralink": "CL",
    "camera-link": "CL",
    "cl": "CL",
    "cl-full": "CL",
    "cl full": "CL",
    "clhs": "CLHS",
    "gmsl2": "GMSL2",
    "bcon for mipi": "BCON_MIPI",
    "csi-2": "CSI-2",
    "csi2": "CSI-2",
    "hdmi": "HDMI",
    "sdi": "SDI",
    "hd-sdi": "HD-SDI",
    "hd sdi": "HD-SDI",
    "fpd-link iii": "FPD-Link III",
    "analog tv format": "Analog",
    # Omron Sentech: Protocol = GVIF2 (not GMSL / generic Sony)
    "gvif": "GVIF2",
    "gvif2": "GVIF2",
    "gvif (sony)": "GVIF2",
    "gvif2 (sony)": "GVIF2",
}

# Not a host data protocol — storage / form-factor / system labels misfiled as interface.
# Exact keys only: do NOT match "FPC (Embedded)" via substring "embedded".
_NON_PROTOCOL_INTERFACE_EXACT = frozenset(
    {
        "system",
        "embedded",
        "cfast",
        "internal (usb-c)",
        "internal (sync)",
        "internal (lemo)",
    }
)


def is_non_protocol_interface(value: str | None) -> bool:
    """True when value is storage/system/form-factor, not a camera data protocol.

    Verified misfiles: Photron CFast (storage), IDT/NAC/Photron System,
    IDT Internal(*), illunis Embedded (board form). FPC (Embedded) is different
    and is NOT cleared here.
    """
    if value is None:
        return False
    key = re.sub(r"\s+", " ", str(value).strip().lower())
    key = key.replace("（", "(").replace("）", ")")
    if key in _NON_PROTOCOL_INTERFACE_EXACT:
        return True
    # other Internal (...) variants
    if key.startswith("internal ") or key == "internal":
        return True
    return False


def is_lens_mount_misfiled_as_interface(value: str | None) -> bool:
    """True when a string is clearly a lens mount, not a data interface.

    Common scrape error (e.g. MindVision): interface filled with
    'C/CS接口,提供转接环' / 'C口' while real link is GigE/USB.
    """
    if value is None:
        return False
    s = str(value).strip()
    if not s:
        return False
    # real data interfaces win even if "C" appears in noise
    if re.search(
        r"gige|usb|cxp|coax|camera\s*link|cameralink|\bcl\b|pcie|sfp|fiber|"
        r"hdmi|sdi|gmsl|csi|mipi|ethernet|qsfp|thunderbolt|wifi|wi-fi|"
        r"fpd|gvif|fakra|lvcmos|analog|cvbs|dvi|embedded",
        s,
        re.I,
    ):
        return False
    # explicit lens-mount patterns (CN + EN)
    if re.search(
        r"转接环|卡口|镜头|"
        r"\bC/?CS?\s*接口\b|\bC\s*口\b|\bCS\s*口\b|\bF\s*口\b|"
        r"c-?mount|cs-?mount|f-?mount|s-?mount|m12|m42|m58|m72|"
        r"\bc\s*/\s*cs\b",
        s,
        re.I,
    ):
        return True
    # bare "C接口" / "C口" / "C/CS接口..."
    compact = re.sub(r"\s+", "", s)
    if re.fullmatch(
        r"C/?CS?接口.*|C口|CS口|F口|C接口|CS接口|C/CS接口.*",
        compact,
        re.I,
    ):
        return True
    return False


def normalize_interface(value: str | None) -> str | None:
    """Normalize interface strings to a short canonical label."""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw or raw.lower() in {"null", "none", "n/a", "-", "—"}:
        return None
    # lens mount mis-scraped into interface field
    if is_lens_mount_misfiled_as_interface(raw):
        return None
    # storage / system / form-factor — not a data protocol
    if is_non_protocol_interface(raw):
        return None
    # strip trailing punctuation / multi-value trailing commas
    s = raw.strip(" ,;|")
    # take first token if clearly multi (USB3.0, GigE) — keep full if slash combo meaningful
    key = re.sub(r"\s+", " ", s.lower())
    key = key.replace("（", "(").replace("）", ")")
    if key in INTERFACE_MAP:
        return INTERFACE_MAP[key]
    # compact form without spaces
    compact = key.replace(" ", "").replace("_", "-")
    compact_map = {
        "usb3.0": "USB3",
        "usb3.0,": "USB3",
        "usb3,": "USB3",
        "usb3vision": "USB3",
        "cameralink": "CL",
        "cameralinkbase": "CL",
        "cameralinkfull": "CL",
        "cameralinkmedium": "CL",
        "coaxpress": "CXP",
        "cxp-12x4": "CXP12",
        "cxp12x4": "CXP12",
        "10gigabitethernet": "10GigE",
        "10gige(sfp+)": "10GigE-Fiber",
        "10gigesfp+": "10GigE-Fiber",
        "dualgige": "2GigE",
        "1gige": "GigE",
        "gigevision": "GigE",
    }
    if compact in compact_map:
        return compact_map[compact]
    if compact in INTERFACE_MAP:
        return INTERFACE_MAP[compact]
    # pattern helpers
    if re.fullmatch(r"cxp[\-\s]?12.*", key):
        return "CXP12"
    if re.fullmatch(r"cxp[\-\s]?6.*", key):
        return "CXP6"
    if re.search(r"camera\s*link|cameralink", key) and "hs" not in key:
        return "CL"
    if "coaxpress" in key or re.fullmatch(r"cxp\d*", compact):
        return "CXP"
    if re.search(r"10\s*gig|10gige|10\s*ge\b", key):
        if "fiber" in key or "sfp" in key:
            return "10GigE-Fiber"
        return "10GigE"
    if re.search(r"25\s*gig|25gige", key):
        return "25GigE"
    if re.search(r"100\s*gig|100gige", key):
        return "100GigE"
    if re.search(r"5\s*gig|5gige", key):
        return "5GigE"
    if re.search(r"2\.5\s*gig|2\.5gige", key):
        return "2.5GigE"
    if re.search(r"dual\s*gig|2\s*gig", key):
        return "2GigE"
    if re.search(r"\bgige\b|gigabit", key):
        return "GigE"
    if re.search(r"usb\s*3|usb3", key):
        return "USB3"
    if re.search(r"usb\s*2|usb2", key):
        return "USB2"
    return s


# Exposure-time-like strings mis-scraped into shutter field
_SHUTTER_EXPOSURE_RE = re.compile(
    r"^[\d\s./,~～\-–—μusµ×x*to至]+$|^\d+/\d+|exposure|曝光时间|µs|μs|\dms\b",
    re.I,
)


def normalize_shutter(value: str | None) -> str | None:
    """Canonical shutter: Global | Rolling | Global & Rolling | ERS | HDR | TDI | None.

    Chinese labels mapped; pure exposure-time strings cleared (not shutter type).
    Mis-filed sensor materials (InGaAs) cleared.
    """
    if not value:
        return None
    raw = str(value).strip()
    if not raw or raw.lower() in {"null", "none", "n/a", "-", "—", "—"}:
        return None
    # mis-filed exposure ranges e.g. "1/1,000,000 ~ 0.013"
    if _SHUTTER_EXPOSURE_RE.search(raw) and not re.search(
        r"global|rolling|全局|卷帘|滚动|快门|shutter|gs\b|ers|hdr|曝光",
        raw,
        re.I,
    ):
        return None
    if re.fullmatch(r"[\d./,\s~～\-–—]+", raw):
        return None

    v = raw.lower().replace(" ", "").replace("　", "")
    v = v.replace("（", "(").replace("）", ")")
    # collapse mojibake-prone separators
    v = v.replace("／", "/").replace("\\", "/")

    # HDR / multi-exposure modes (incl. "线性曝光/ HDR", "多重曝光")
    if re.search(r"hdr|多重曝光|线性曝光|多曝光|double\s*shutter|dual\s*exposure", v, re.I):
        return "HDR"
    # sensor material mis-filed as shutter
    if re.fullmatch(r"ingaas|insb|mct|hgcdte", v, re.I):
        return None

    has_g = bool(
        re.search(r"global|全局|gs快门|gs$|全画素|globalshutter", v, re.I)
        or v in {"g", "gs", "global"}
    )
    has_r = bool(
        re.search(
            r"rolling|卷帘|滚动|电子卷帘|ers|rollingshutter|rs快门",
            v,
            re.I,
        )
        or v in {"r", "rs", "rolling"}
    )
    if has_g and has_r:
        return "Global & Rolling"
    if has_g:
        return "Global"
    if has_r:
        return "Rolling"
    if re.search(r"\bers\b|electronic\s*rolling", raw, re.I):
        return "ERS"
    # TDI is a scan mode often put in shutter field — keep as TDI
    if re.search(r"\btdi\b|时间延迟积分", v, re.I):
        return "TDI"
    # unknown free text kept only if short label-like ASCII enum
    if len(raw) <= 24 and not re.search(r"\d", raw) and not re.search(
        r"[\u4e00-\u9fff]", raw
    ):
        return raw
    return None


# Allowed color / spectral-band labels after normalization
COLOR_ENUM = {
    "Mono",
    "Color",
    "Mono/Color",
    "SWIR",
    "NIR",
    "MWIR",
    "LWIR",
    "UV",
    "Polarized",
    "Multispectral",
    "X-Ray",
    "RGB-IR",
    "ToF",
    "Bayer",
}


def normalize_color(value: str | None) -> str | None:
    """Canonical color / spectral band labels (limited enum + passthrough rare).

    Color (chroma): Mono / Color / Mono/Color / RGB-IR / Polarized / ToF
    Spectral band: UV / NIR / SWIR / MWIR / LWIR / X-Ray / Multispectral

    Not accepted as color/band (mapped away):
      - ALL / M/C scrapes → Mono/Color (family dual mono+color)
      - MonoHG → Mono (illunis mono high-grade SKU token)
      - EMCCD → Mono (sensor tech, not chroma; Hawk 252 is mono EMCCD)
      - bare RGB alone → Color (Bayer RGB visible)
    RGB-IR is checked before RGB→Color so it is not collapsed.
    Bare 'IR' is left as-is for sensor-based cleanup elsewhere.
    """
    if not value:
        return None
    raw = str(value).strip()
    if not raw or raw.lower() in {"null", "none", "n/a", "-", "—"}:
        return None
    v = raw.lower().replace(" ", "").replace("_", "").replace("-", "")
    v = v.replace("（", "(").replace("）", ")")

    # --- dual / unknown family chroma ---
    if v in {
        "all",
        "m/c",
        "mc",
        "mono/color",
        "monoorcolor",
        "black/whiteorcolor",
        "黑白/彩色",
        "黑白或彩色",
        "彩色/黑白",
        "both",
        "mono,color",
        "monocolor",
    } or ("mono" in v and "color" in v) or ("黑白" in raw and "彩色" in raw):
        return "Mono/Color"

    # --- mono variants (before generic mono) ---
    if v in {"monohg", "mhg"} or v.startswith("monohg"):
        return "Mono"  # illunis MonoHG = high-grade monochrome
    if v in {"mono", "monochrome", "黑白", "m", "bw", "b/w", "mono(b/w)", "emccd"}:
        return "Mono"

    # --- RGB-IR before rgb→Color ---
    if "rgbir" in v or v in {"rgb/ir", "rgb+ir"}:
        return "RGB-IR"

    if v in {"color", "colour", "彩色", "c", "rgb", "colour/color", "bayer"}:
        return "Color"

    # --- spectral bands (order: SWIR before NIR substring traps) ---
    if "swir" in v or "短波红外" in raw or "ingaas" in v:
        return "SWIR"
    if "mwir" in v or "中波红外" in raw:
        return "MWIR"
    if "lwir" in v or "长波红外" in raw or "thermal" in v:
        return "LWIR"
    # NIR: avoid matching inside "swir" (already handled) / "rgbir"
    if v in {"nir", "nearir", "nearinfrared"} or "近红外" in raw:
        return "NIR"
    if re.search(r"(^|[^a-z])nir([^a-z]|$)", v) or (
        "nir" in v and "swir" not in v and "rgbir" not in v
    ):
        return "NIR"
    if v in {"uv", "ultraviolet"} or "紫外" in raw:
        return "UV"
    if "polar" in v or "偏振" in raw:
        return "Polarized"
    if ("multi" in v and "spectral" in v) or "多光谱" in raw or "hyperspectral" in v:
        return "Multispectral"
    if "xray" in v or "x射线" in raw or "x光" in raw:
        return "X-Ray"
    if v in {"tof", "timeofflight"} or "time-of-flight" in raw.lower() or "飞行时间" in raw:
        return "ToF"

    # bare IR kept for sensor-assisted pass (do not invent SWIR/NIR)
    if v == "ir" or v == "红外":
        return "IR"

    # keep short unknown labels
    if len(raw) <= 32:
        return raw
    return raw[:64]


# Model name marks both mono and color SKUs in one catalog row (Vieworks/itek/revealer…)
_MC_IN_MODEL_RE = re.compile(r"M\s*/\s*C", re.I)
# Explicit mono-only suffixes (not M/C): "…-M 42 I", "…-M", "GR210M"
_MONO_ONLY_MODEL_RE = re.compile(
    r"(?:-|\s)M(?:\s|$)|(?<![A-Za-z])\dM(?:_?Pro)?$",
    re.I,
)
# Explicit color-only (rare): "…-C 30" when not Alvium CSI "C-xxx"
_COLOR_ONLY_MODEL_RE = re.compile(r"(?:-|\s)C(?:\s|$)", re.I)


def expand_mono_color_model(model: str | None) -> list[tuple[str, str]] | None:
    """If model encodes dual chroma as M/C, return [(mono_model, Mono), (color_model, Color)].

    Example: 'VC-25MX-M/C 72' → [('VC-25MX-M 72', 'Mono'), ('VC-25MX-C 72', 'Color')]
    Returns None when model does not contain M/C (caller keeps single row).
    """
    if not model:
        return None
    m = str(model).strip()
    if not _MC_IN_MODEL_RE.search(m):
        return None
    mono = _MC_IN_MODEL_RE.sub("M", m, count=1)
    color = _MC_IN_MODEL_RE.sub("C", m, count=1)
    if mono == color:
        return None
    return [(mono, "Mono"), (color, "Color")]


def infer_color_from_model_name(
    model: str | None, *, brand_key: str | None = None
) -> str | None:
    """Infer Mono/Color from model naming only when unambiguous.

    - contains M/C → Mono/Color (prefer expand_mono_color_model for split)
    - …-M / trailing digit+M (revealer GR210M) → Mono
    - does NOT treat Alvium 'C-050' as Color (C = CSI-2 interface)
    """
    if not model:
        return None
    m = str(model).strip()
    if _MC_IN_MODEL_RE.search(m):
        return "Mono/Color"
    # AVT Alvium/Alecs: letter before dash is interface (U/C/G/G1…), not chroma
    bk = (brand_key or "").lower()
    if bk == "avt":
        return None
    if _MONO_ONLY_MODEL_RE.search(m) and not _MC_IN_MODEL_RE.search(m):
        return "Mono"
    # color-only: Vieworks-style "…-C 30" only when brand uses that convention
    if bk in {"vieworks", "itek", "revealer", "bopixel"} and re.search(
        r"(?:-|\s)C(?:\s|$)", m
    ):
        # exclude CSI-like "C-123" mid tokens for non-vieworks
        if not re.search(r"\sC-\d", m):
            return "Color"
    return None


def refine_color_with_sensor(
    color: str | None, sensor: str | None = None, model: str | None = None
) -> str | None:
    """Refine vague IR using known sensor chemistry (evidence-based only).

    - InGaAs → SWIR
    - MCT / HgCdTe / InSb → MWIR (typical cooled mid-wave)
    Does not override already-specific bands (SWIR/NIR/Mono/…).
    Bare IR with no chemical cue stays IR.
    """
    col = normalize_color(color) if color else None
    blob = re.sub(r"[\s_\-]+", "", f"{sensor or ''}{model or ''}").upper()
    if col and col != "IR":
        return col
    if "INGAAS" in blob:
        return "SWIR"
    if any(x in blob for x in ("MCT", "HGCDTE", "INSB")):
        return "MWIR"
    return col


# brand_key → display name (brand_key unchanged in catalog)
BRAND_DISPLAY: dict[str, str] = {
    "adimec": "Adimec",
    "andor": "Andor",
    "aos": "AOS",
    "artray": "ARTRAY",
    "avt": "AVT",
    "basler": "Basler",
    "baumer": "Baumer",
    "bluevision": "BlueVision",
    "bopixel": "博视像元",
    "brigates": "锐芯微",
    "catchbest": "CatchBEST",
    "chromasens": "Chromasens",
    "cis": "CIS",
    "crevis": "Crevis",
    "daheng": "大恒图像",
    "dahua": "大华/华睿",
    "dalsa": "DALSA",
    "do3think": "度申",
    "e2v": "e2v",
    "emergent": "Emergent",
    "gpixel": "Gpixel",
    "hamamatsu": "Hamamatsu",
    "hikrobot": "海康机器人",
    "ids": "IDS",
    "idt": "IDT",
    "illunis": "illunis",
    "imagingsource": "Imaging Source",
    "imperx": "Imperx",
    "inovance": "汇川",
    "ioindustries": "IO Industries",
    "itek": "埃科",
    "ixcameras": "iX Cameras",
    "jai": "JAI",
    "lucid": "Lucid",
    "lumenera": "Lumenera",
    "luster": "凌云光",
    "matrixvision": "Matrix Vision",
    "microview": "微视",
    "mikrotron": "Mikrotron",
    "mindvision": "迈德威视",
    "nac": "NAC",
    "ned": "NED",
    "nip": "NIP",
    "omron": "欧姆龙",
    "opt": "OPT",
    "optronis": "OPTRONIS",
    "pco": "PCO",
    "phantom": "Phantom",
    "photometrics": "Photometrics",
    "photonfocus": "Photonfocus",
    "photron": "Photron",
    "pointgrey": "Point Grey",
    "princeton": "Princeton",
    "raptor": "Raptor",
    "revealer": "千眼狼",
    "sony": "Sony",
    "sszn": "深视智能",
    "svs": "SVS",
    "teli": "Toshiba Teli",
    "touptek": "ToupTek",
    "tucsen": "Tucsen",
    "vieworks": "Vieworks",
    "vrmagic": "VRmagic",
    "xenics": "Xenics",
    "ximea": "XIMEA",
}


def normalize_brand_display(brand: str | None, brand_key: str | None = None) -> str | None:
    """Unify brand display name; brand_key wins when mapped."""
    if brand_key:
        key = brand_key.strip().lower()
        if key in BRAND_DISPLAY:
            return BRAND_DISPLAY[key]
    if not brand:
        return brand_key
    b = str(brand).strip()
    # case-fold known Latin brands to map via key heuristic
    key_guess = re.sub(r"[^a-z0-9]", "", b.lower())
    # direct map by normalized key
    for k, disp in BRAND_DISPLAY.items():
        if k.replace("-", "") == key_guess or k == b.lower():
            return disp
    # ASCII brand → Title Case words (keep short all-caps like JAI/AVT/IDS)
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\s\-/&.]+", b):
        if b.isupper() and len(b) <= 6:
            return b
        if b.lower() in {"artray"}:
            return "ARTRAY"
        return b
    return b


PIXEL_UM_MIN = 0.5
# Visible/NIR industrial chips are typically ≤30 µm; X-ray line/TDI detectors
# commonly use 0.1–0.4 mm (100–400 µm) scintillator pitch (e.g. Hamamatsu C14300).
PIXEL_UM_MAX = 1000.0


def sanitize_pixel_um(value: Any) -> tuple[float | None, str | None]:
    """Return (value_or_None, flag). Flag set when out of (0.5, 1000] µm range.

    Upper bound allows X-ray line-scan / TDI pixel pitch (hundreds of µm).
    """
    if value is None or value == "":
        return None, None
    try:
        px = float(value)
    except (TypeError, ValueError):
        px = parse_pixel_um(value)
    if px is None:
        return None, "pixel_um_unparseable"
    if px < PIXEL_UM_MIN or px > PIXEL_UM_MAX:
        return None, f"pixel_um_out_of_range:{px}"
    return px, None


def _first_number(text: str) -> float | None:
    """Extract first real number; reject bare '.' from patterns like [\\d.]+."""
    m = re.search(r"\d+(?:\.\d+)?|\.\d+", text.replace(",", ""))
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def parse_mp(value: Any) -> float | None:
    if value is None:
        return None
    return _first_number(str(value))


def parse_fps(value: Any) -> float | None:
    if value is None:
        return None
    s = str(value).strip()
    # non-numeric prose (embedded camera fps depends on host, etc.)
    if not re.search(r"\d", s):
        return None
    if re.search(r"depend|variable|n/?a|see\s", s, re.I) and not re.match(
        r"^[\d.\s]+$", s
    ):
        return None
    return _first_number(s)


def parse_pixel_um(value: Any) -> float | None:
    if value is None:
        return None
    s = str(value).replace("µ", "u").replace("μ", "u")
    m = re.search(r"(\d+(?:\.\d+)?|\.\d+)\s*[ux×*]", s, re.I)
    if m:
        return float(m.group(1))
    return _first_number(s)


def parse_resolution_hv(text: str | None) -> tuple[int | None, int | None, str | None]:
    """Parse strings like '2464 x 2056' or '2464×2056'."""
    if not text:
        return None, None, None
    m = re.search(r"(\d+)\s*[x×*]\s*(\d+)", text.replace(",", ""), re.I)
    if not m:
        return None, None, text.strip()
    w, h = int(m.group(1)), int(m.group(2))
    return w, h, f"{w}x{h}"


# Canonical lens mounts for filter UI
LENS_MOUNT_CANONICAL = {
    "c-mount",
    "cs-mount",
    "s-mount",
    "f-mount",
    "nf-mount",
    "tfl-mount",
    "tfl-ii",
    "ef-mount",
    "e-mount",
    "board",
    "no-mount",
    "universal",
}


def _norm_one_mount_token(token: str) -> str | None:
    """Normalize a single mount token (no multi-value split).

    Pitch variants collapse to diameter only (M72x0.75 → M72) so the
    filter UI stays short; multi-mount lists are split by caller.
    """
    s = token.strip().rstrip(",.;")
    if not s:
        return None
    # roman numeral II → ascii for TFL-II
    s = s.replace("Ⅱ", "II").replace("ⅱ", "II").replace("Ⅱ", "II")
    s = s.replace("–", "-").replace("—", "-").replace("×", "x").replace("*", "x")
    # strip Chinese marketing prefixes / suffixes
    s = re.sub(r"^(标配|标准|可选|支持|默认)+", "", s)
    s = re.sub(r"(可选|支持电动控制|支持电控|支持电动|镜头接口|接口)+$", "", s)
    s = s.strip()
    # drop trailing flange / BFL / "available" marketing notes
    s = re.split(
        r"[,，]|法兰|后焦|bfl|flange|mounting|物距|视野",
        s,
        maxsplit=1,
        flags=re.I,
    )[0].strip()
    s = re.sub(r"\s+(with|w)\s*$", "", s, flags=re.I).strip()
    # "F Mount Available" / "M52 / F Mount Available" residue
    s = re.sub(r"\s*available\s*$", "", s, flags=re.I).strip()
    s = re.sub(r"\s*mount\s+available\s*$", "", s, flags=re.I).strip()
    if not s:
        return None
    # interface / data-port mis-filed as lens mount
    if re.fullmatch(
        r"qsfp\d*|cxp[\d\-]*|gige|10gige|25gige|100gige|cameralink|cl|usb\d*|pcie|sfp\+?",
        re.sub(r"\s+", "", s),
        re.I,
    ):
        return None
    # built-in / fixed focal prose
    if re.search(
        r"自带镜头|integrated\s*lens|built[-\s]?in\s*lens|fixed\s*\d+\s*mm|内置镜头",
        s,
        re.I,
    ):
        return "Built-in"
    # Extended head alone is not a mount — drop (caller keeps paired C-mount)
    if re.fullmatch(r"extended\s*head", s, re.I):
        return None
    low = re.sub(r"\s+", "", s.lower())
    low = low.replace("_", "-")
    # Chinese mount vocabulary → ascii key
    low = (
        low.replace("口", "")
        .replace("接口", "")
        .replace("镜头", "")
        .replace("卡口", "")
    )
    # strip trailing "mount" noise after Chinese strip
    low = re.sub(r"mount$", "", low)
    low = low.rstrip("-")

    mapping = {
        "c": "C-mount",
        "c-mount": "C-mount",
        "cmount": "C-mount",
        "cinterface": "C-mount",
        "c口": "C-mount",
        "c接口": "C-mount",
        "标准c": "C-mount",
        "标准c接口": "C-mount",
        "c-mountextendedhead": "C-mount",
        "cmountextendedhead": "C-mount",
        "cs": "CS-mount",
        "cs-mount": "CS-mount",
        "csmount": "CS-mount",
        "cs口": "CS-mount",
        "cs接口": "CS-mount",
        "s": "S-mount",
        "s-mount": "S-mount",
        "smount": "S-mount",
        "s口": "S-mount",
        "m12": "S-mount",
        "m12-mount": "S-mount",
        "m12mount": "S-mount",
        "f": "F-mount",
        "f-mount": "F-mount",
        "fmount": "F-mount",
        "f口": "F-mount",
        "标准f": "F-mount",
        "标准f口": "F-mount",
        "nikonf": "F-mount",
        "nf": "NF-mount",
        "nf-mount": "NF-mount",
        "nfmount": "NF-mount",
        "tfl": "TFL-mount",
        "tfl-mount": "TFL-mount",
        "tflmount": "TFL-mount",
        "tfl-ii": "TFL-II",
        "tflii": "TFL-II",
        "tfl-iimount": "TFL-II",
        "tfliimount": "TFL-II",
        "ef": "EF-mount",
        "ef-mount": "EF-mount",
        "efmount": "EF-mount",
        "ef口": "EF-mount",
        "ef接口": "EF-mount",
        "佳能ef": "EF-mount",
        "e": "E-mount",
        "e-mount": "E-mount",
        "emount": "E-mount",
        "e口": "E-mount",
        "e接口": "E-mount",
        "rf": "RF-mount",
        "rf-mount": "RF-mount",
        "pl": "PL-mount",
        "pl-mount": "PL-mount",
        "plmount": "PL-mount",
        "board": "Board",
        "boardlevel": "Board",
        "board-level": "Board",
        "nolensmount": "No-mount",
        "nolensmountwith": "No-mount",
        "nolens": "No-mount",
        "no-mount": "No-mount",
        "nomount": "No-mount",
        "universal": "Universal",
        "liquidlensintegrated": "Liquid-lens",
        "liquidlens": "Liquid-lens",
        "用户定制": "Custom",
        "用户可定制": "Custom",
        "可定制": "Custom",
        "custom": "Custom",
        "customizable": "Custom",
        "user-defined": "Custom",
        "userdefined": "Custom",
        "built-in": "Built-in",
        "builtin": "Built-in",
        "eyepiece": "Eyepiece",
    }
    if low in mapping:
        return mapping[low]
    # bare diameter marketing: "52mm" → M52
    m_mm = re.fullmatch(r"(\d+(?:\.\d+)?)mm", low, re.I)
    if m_mm:
        return f"M{m_mm.group(1)}"
    # M-series thread: M42, M42x1, M58x0.75, M72 Mount, M42x1x12mm, M10.5 Interface …
    # Collapse pitch / flange extras → diameter only for filter UI.
    m = re.match(
        r"m(\d+(?:\.\d+)?)(?:x[\d.]+)*(?:mm)?(?:-?(?:mount|interface))?$",
        low,
        re.I,
    )
    if m:
        return f"M{m.group(1)}"
    # eyepiece etc.
    if "eyepiece" in low or "目镜" in s:
        return "Eyepiece"
    # pure Chinese residue after strip → drop (not a mount enum)
    if re.fullmatch(r"[\u4e00-\u9fff\s]+", s):
        if re.search(r"定制|可选", s):
            return "Custom"
        return None
    if len(s) <= 40:
        # Title-case simple labels
        return s if re.search(r"[A-Za-z]", s) else s
    return s[:48]


# Preferred display order for multi-mount strings (common first)
_MOUNT_SORT_KEY = {
    "C-mount": 0,
    "CS-mount": 1,
    "S-mount": 2,
    "F-mount": 3,
    "EF-mount": 4,
    "E-mount": 5,
    "RF-mount": 6,
    "NF-mount": 7,
    "TFL-mount": 8,
    "TFL-II": 9,
    "PL-mount": 10,
    "Board": 20,
    "No-mount": 21,
    "Universal": 22,
    "Liquid-lens": 23,
    "Eyepiece": 24,
    "Built-in": 25,
    "Custom": 90,
}


def _mount_sort_key(label: str) -> tuple:
    if label in _MOUNT_SORT_KEY:
        return (_MOUNT_SORT_KEY[label], label)
    # M42 / M58 / M72 …
    m = re.fullmatch(r"M(\d+(?:\.\d+)?)", label, re.I)
    if m:
        return (15, float(m.group(1)), label)
    return (50, label)


def normalize_lens_mount(value: str | None) -> str | None:
    """Canonical lens mount label(s). Multi-mount → 'A / B' sorted uniquely.

    Examples:
      'C Mount' → 'C-mount'
      'M72*0.75' / 'M72x0.75' → 'M72'  (pitch collapsed)
      'C / M42' → 'C-mount / M42'
      'M52 / F Mount Available' → 'F-mount / M52'
    Chinese forms (C口/F口/标配EF/用户定制) mapped to English enums.
    """
    if value is None:
        return None
    raw = str(value).strip()
    if not raw or raw.lower() in {"null", "none", "n/a", "-", "—", "—"}:
        return None
    # built-in lens + FOV description (not a multi-mount list)
    if re.search(r"自带镜头|物距\s*\d|视野范围|fixed\s*\d+\s*mm", raw, re.I):
        return "Built-in"
    # avoid splitting "w/ Flange" / "w/mounting" prose
    raw_safe = re.sub(r"\bw/\s*", "with ", raw, flags=re.I)
    # strip Chinese parenthetical notes before split: （支持电动控制）
    raw_safe = re.sub(r"[（(][^）)]*[）)]", "", raw_safe)
    # multi-mount: "C / M42", "F/M42/M58", "or", Chinese "、" / "可选"
    if re.search(r"\s+/\s+|\||、|\bor\b|可选", raw_safe, re.I):
        parts = re.split(
            r"\s+/\s+|\s*\|\s*|、|\s+or\s+|可选",
            raw_safe,
            flags=re.I,
        )
    elif re.fullmatch(r"[A-Za-z0-9.\-]+(?:/[A-Za-z0-9.\-]+)+", re.sub(r"\s+", "", raw_safe)):
        # compact F/M42/M58
        parts = re.sub(r"\s+", "", raw_safe).split("/")
    else:
        parts = [raw_safe]
    norms: list[str] = []
    seen: set[str] = set()
    for p in parts:
        p = p.strip()
        if not p:
            continue
        # strip remaining parenthetical adapters e.g. "M48 Mount (F Mount Adaptor)"
        p0 = re.sub(r"\([^)]*\)", "", p).strip()
        p0 = re.sub(r"标配|标准", "", p0).strip()
        n = _norm_one_mount_token(p0 or p)
        if n and n not in seen:
            seen.add(n)
            norms.append(n)
    if not norms:
        return None
    norms.sort(key=_mount_sort_key)
    return " / ".join(norms)


# (canonical label, nominal image-circle / diagonal mm)
# Sources: industry type sizes (Sony / common FA tables)
def _build_optical_standards() -> list[tuple[str, float]]:
    return [
        ('1/4"', 4.0),
        ('1/3.6"', 5.0),
        ('1/3.2"', 5.7),
        ('1/3.1"', 5.8),
        ('1/3"', 6.0),
        ('1/2.9"', 6.23),
        ('1/2.8"', 6.46),
        ('1/2.7"', 6.72),
        ('1/2.5"', 7.18),
        ('1/2.3"', 7.66),
        ('1/2"', 8.0),
        ('1/1.8"', 8.93),
        ('1/1.7"', 9.5),
        ('1/1.6"', 10.0),
        ('2/3"', 11.0),
        ('1/1.2"', 13.4),
        ('1"', 16.0),
        ('1.1"', 17.6),
        ('1.2"', 18.8),
        ('4/3"', 22.5),
        ("APS-C", 28.2),
        ("APS-H", 32.6),
        ("35mm", 43.3),
    ]


OPTICAL_FORMAT_STANDARDS = _build_optical_standards()
_OPTIC_BY_LABEL = {lab.lower(): (lab, nom) for lab, nom in OPTICAL_FORMAT_STANDARDS}


def match_optical_from_diag(diag_mm: float, *, max_rel_err: float = 0.12) -> tuple[str | None, float]:
    """Nearest standard optical format for a sensor diagonal in mm."""
    if diag_mm is None or diag_mm <= 0:
        return None, 0.0
    best_label = None
    best_err = 1e9
    for label, nom in OPTICAL_FORMAT_STANDARDS:
        err = abs(diag_mm - nom) / nom
        if err < best_err:
            best_err = err
            best_label = label
    if best_err > max_rel_err:
        # far from type chart — show diagonal mm (not bogus 0.4")
        return f"~{diag_mm:.1f}mm", best_err
    return best_label, best_err


def normalize_optical_format(value: Any) -> str | None:
    """Canonical optical format: always '1/2.8\"' style, never bare 0.4\" or mixed quotes.

    Accepts: 1/2.8, 1/2.8\", Type 1/2.8, 1/2.8-inch, 6.46 mm, 5.6×3.1 mm, APS-C, …
    Rejects: pure exposure-like junk, DATE_CORRUPT, bare tiny decimals without type.
    """
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        # Excel fraction 0.5 → 1/2"; bare 1.1 → 1.1"
        try:
            fv = float(value)
        except (TypeError, ValueError):
            return None
        if fv <= 0:
            return None
        # common Excel serials already handled upstream as DATE
        for lab, nom in OPTICAL_FORMAT_STANDARDS:
            # bare number might be inch type 1.1 or 2.3
            if abs(fv - float(lab.rstrip('"').split("/")[-1] if "/" not in lab else -1)) < 1e-9:
                pass
        # treat as inch type if in [0.25, 4] matching known labels like 1.1, 2.3
        for lab, nom in OPTICAL_FORMAT_STANDARDS:
            core = lab.rstrip('"')
            try:
                if "/" not in core and abs(fv - float(core)) < 1e-6:
                    return lab
            except ValueError:
                continue
        # fraction approx: 0.5 → 1/2, 0.666 → 2/3
        for lab, nom in OPTICAL_FORMAT_STANDARDS:
            core = lab.rstrip('"')
            if "/" in core:
                a, b = core.split("/", 1)
                try:
                    if abs(fv - (float(a) / float(b))) < 0.02:
                        return lab
                except ValueError:
                    continue
        return None

    s = str(value).strip()
    if not s or s.lower() in {"null", "none", "n/a", "-", "—"}:
        return None
    if s.startswith("DATE"):
        return None

    # unify quotes / units
    s = (
        s.replace("″", '"')
        .replace("”", '"')
        .replace("“", '"')
        .replace("''", '"')
        .replace("＇", '"')
        .replace("×", "x")
        .replace("*", "x")
    )
    s = re.sub(r"\s+", " ", s).strip()

    # Prefer explicit type fraction early: "5.95mm(Type 1/2.8)" / "Type 1/2.8"
    m = re.search(r"(?:type\s*)?(\d+)\s*/\s*(\d+(?:\.\d+)?)\s*\"?", s, re.I)
    if m:
        lab = f'{m.group(1)}/{m.group(2)}"'
        key = lab.lower()
        if key in _OPTIC_BY_LABEL:
            return _OPTIC_BY_LABEL[key][0]
        return lab

    # APS / full frame
    low0 = s.lower().replace(" ", "")
    if "aps-h" in low0 or "apsh" in low0:
        return "APS-H"
    if "aps-c" in low0 or "apsc" in low0 or re.search(r"\baps\b", s, re.I):
        return "APS-C"
    if "fullframe" in low0 or "full-frame" in low0 or re.search(r"\b35\s*mm\b", s, re.I):
        if re.search(r"\bfull|\bframe\b", s, re.I) or "35mm" in low0:
            return "35mm"

    # WxH mm active area e.g. "5.6 x 3.1 mm" or "29.9 mm × 22.4 mm"
    m = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*[x×]\s*(\d+(?:\.\d+)?)\s*(?:mm)?",
        s,
        re.I,
    )
    if m and ("mm" in s.lower() or float(m.group(1)) < 80):
        try:
            sw, sh = float(m.group(1)), float(m.group(2))
            if 0.5 < sw < 80 and 0.1 < sh < 80:
                diag = (sw * sw + sh * sh) ** 0.5
                lab, _ = match_optical_from_diag(diag, max_rel_err=0.15)
                return lab
        except ValueError:
            pass

    # bare diagonal mm: "6.46 mm", "18.1mm", "diagonal 11.0 mm"
    m = re.search(
        r"(?:diag(?:onal)?[:\s]*)?(\d+(?:\.\d+)?)\s*mm\b",
        s,
        re.I,
    )
    if m and not re.search(r"\d\s*[x×]\s*\d", s):
        try:
            diag = float(m.group(1))
            if 2.0 <= diag <= 50:
                lab, _ = match_optical_from_diag(diag)
                return lab
        except ValueError:
            pass

    # strip noise then bare inch type
    s2 = s
    s2 = re.sub(r"\b(type|format|optical|sensor\s*size|image\s*size)\b", " ", s2, flags=re.I)
    s2 = re.sub(r"\b(inches?|inch)\b", '"', s2, flags=re.I)
    s2 = re.sub(r"\s+", " ", s2).strip()

    # bare type inch: 1.1", 1.1
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*\"?", s2.strip())
    if m:
        fv = float(m.group(1))
        # reject bogus tiny "formats" from diag/16 mistakes (0.3–0.9)
        if fv < 1.0:
            return None
        lab = f'{m.group(1)}"'
        key = lab.lower()
        if key in _OPTIC_BY_LABEL:
            return _OPTIC_BY_LABEL[key][0]
        for std_lab, _nom in OPTICAL_FORMAT_STANDARDS:
            core = std_lab.rstrip('"')
            try:
                if "/" not in core and abs(fv - float(core)) < 0.05:
                    return std_lab
            except ValueError:
                continue
        if 1.0 <= fv <= 4.5:
            return lab
        return None

    return None


def optical_format_from_res(
    res_w: Any, res_h: Any, pixel_um: Any
) -> tuple[str | None, float | None]:
    """Estimate optical format label from resolution × pixel size.

    Returns (label like '1/2.8\"', diagonal_mm) or (None, None).
    Missing/0 res_h is treated as 1 (line-scan single line).
    """
    try:
        w = float(res_w)
        p = float(pixel_um)
    except (TypeError, ValueError):
        return None, None
    try:
        h = float(res_h) if res_h not in (None, "") else 1.0
    except (TypeError, ValueError):
        h = 1.0
    if h <= 0:
        h = 1.0
    if w <= 0 or p <= 0:
        return None, None
    sw = w * p / 1000.0
    sh = h * p / 1000.0
    diag = (sw * sw + sh * sh) ** 0.5
    lab, _ = match_optical_from_diag(diag)
    return lab, round(diag, 2)


def _round_mm(v: float) -> float:
    """Round sensor dimension mm; keep sub-0.1 mm precision for single-line height."""
    if v >= 1.0:
        return round(v, 2)
    if v >= 0.01:
        return round(v, 3)
    return round(v, 4)


def sensor_size_mm(
    res_w: Any, res_h: Any, pixel_um: Any
) -> tuple[float | None, float | None]:
    """Active area W×H in mm from resolution and pixel size.

    Missing/0 res_h → 1 (line-scan single line); width still computed.
    """
    try:
        w = float(res_w)
        p = float(pixel_um)
    except (TypeError, ValueError):
        return None, None
    try:
        h = float(res_h) if res_h not in (None, "") else 1.0
    except (TypeError, ValueError):
        h = 1.0
    if h <= 0:
        h = 1.0
    if w <= 0 or p <= 0:
        return None, None
    return _round_mm(w * p / 1000.0), _round_mm(h * p / 1000.0)


def estimate_pixel_from_optical(
    res_w: Any, res_h: Any, optical_format: str | None
) -> float | None:
    """Back-solve pixel_um from type diagonal + resolution (when pixel missing)."""
    if not optical_format:
        return None
    try:
        w = float(res_w)
        h = float(res_h)
    except (TypeError, ValueError):
        return None
    if w <= 0 or h <= 0:
        return None
    lab = normalize_optical_format(optical_format) or str(optical_format).strip()
    nom = None
    key = lab.lower() if lab else ""
    if key in _OPTIC_BY_LABEL:
        nom = _OPTIC_BY_LABEL[key][1]
    else:
        # ~6.4mm style
        m = re.match(r"~?(\d+(?:\.\d+)?)\s*mm$", str(lab), re.I)
        if m:
            nom = float(m.group(1))
    if not nom:
        return None
    # diag = p/1000 * sqrt(w^2+h^2) → p = diag*1000/hypot
    p = nom * 1000.0 / math.hypot(w, h)
    if 0.5 <= p <= 100:
        return round(p, 3)
    return None
