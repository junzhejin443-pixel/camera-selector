"""Guess image-sensor vendor from model name (industrial MV heuristics).

Keep in sync with ui/js/shared.js chipVendor().
"""
from __future__ import annotations

import re


def guess_sensor_vendor(sensor: str | None) -> str | None:
    if not sensor:
        return None
    s = sensor.strip().upper().replace(" ", "")
    raw = sensor.strip().upper()

    # order matters: more specific before generic prefixes
    rules: list[tuple[str, str]] = [
        # Sony
        (r"^IMX", "Sony"),
        (r"^ISX", "Sony"),
        (r"^ICX", "Sony"),
        (r"^ILX", "Sony"),
        (r"^TCD", "Sony"),
        # Gpixel (before G1 Hamamatsu)
        (r"^GMAX", "Gpixel"),
        (r"^GSENSE", "Gpixel"),
        (r"^GSPRINT", "Gpixel"),
        (r"^GLT", "Gpixel"),
        (r"^GL\d", "Gpixel"),
        # Hamamatsu (G12242 InGaAs etc.) — after GMAX
        (r"^G1\d", "Hamamatsu"),
        (r"^G12", "Hamamatsu"),
        (r"^S13", "Hamamatsu"),
        (r"^S14", "Hamamatsu"),
        (r"^VOX", "Hamamatsu"),
        # onsemi / Aptina / Micron
        (r"^PYTHON", "onsemi"),
        (r"^AR0", "onsemi"),
        (r"^AR1", "onsemi"),
        (r"^AR2", "onsemi"),
        (r"^MT9", "onsemi"),
        (r"^NOIP", "onsemi"),
        (r"^LUPA", "onsemi"),
        (r"^XGS", "onsemi"),
        (r"^VITA", "onsemi"),
        (r"^KAI-?", "onsemi"),
        (r"^KLI", "onsemi"),
        (r"^RJ\d", "onsemi"),
        # ams / CMOSIS Dragster
        (r"^CMV", "ams/CMOSIS"),
        (r"^CHR", "ams/CMOSIS"),
        (r"^DR-?\d", "ams/CMOSIS"),
        (r"^MIRA", "ams"),
        # Teledyne e2v — LI8020 is Canon, not e2v
        (r"^LI8020", "Canon"),
        (r"^LI\d{4}", "Canon"),
        (r"^EV76", "Teledyne e2v"),
        (r"^EV2S", "Teledyne e2v"),
        (r"^EV2", "Teledyne e2v"),
        (r"^LINCE", "Teledyne e2v"),
        (r"^EMERALD", "Teledyne e2v"),
        (r"^LI\d", "Teledyne e2v"),
        # 中芯热成 — colloidal quantum-dot infrared FPA (CQD SWIR/MWIR)
        (r"^中芯热成", "中芯热成"),
        (r"CQD-?15", "中芯热成"),
        # SmartSens LA (SC430LA) — SCD is separate Israeli SWIR vendor
        (r"^SCD", "SCD"),
        (r"^SC\d", "SmartSens"),
        # RGBIC 南北微 line-scan P7044 / P5088 / P501612
        (r"^P70\d{2}", "RGBIC"),
        (r"^P50\d{2}", "RGBIC"),
        (r"^120MX", "Canon"),
        (r"^LUX\d", "Luxima/Alexima"),
        (r"^AM\d", "Alexima"),
        (r"^MN\d", "Panasonic"),
        (r"^GC\d", "GalaxyCore"),
        (r"^BRIGATES", "Brigates"),
        (r"^OV", "OmniVision"),
        (r"^OS\d", "OmniVision"),
        (r"^OG", "OmniVision"),
    ]
    for pat, vendor in rules:
        if re.match(pat, s, re.I):
            return vendor

    # free-text contains
    contains: list[tuple[str, str]] = [
        (r"SONY|PREGIUS|STARVIS", "Sony"),
        (r"GPIXEL", "Gpixel"),
        (r"HAMAMATSU|INTENSIFIED", "Hamamatsu"),
        (r"MICRON|ONSEMI|APTINA|ON\s*SEMI", "onsemi"),
        (r"\bAMS\b|CMOSIS", "ams/CMOSIS"),
        (r"E2V|TELEDYNE\s*E2V", "Teledyne e2v"),
        (r"SMARTSENS", "SmartSens"),
        (r"BRIGATES|锐芯", "Brigates"),
        (r"RGBIC|南北微", "RGBIC"),
        (r"CANON", "Canon"),
        (r"INGAAS", "InGaAs"),
        (r"XENICS", "Xenics"),
        (r"VIEWORKS", "Vieworks"),
        (r"\bSCD\b", "SCD"),
    ]
    for pat, vendor in contains:
        if re.search(pat, raw, re.I):
            return vendor
    return "Unknown"
