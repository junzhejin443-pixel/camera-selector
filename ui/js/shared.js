/* shared.js — chipVendor / chipKey shared by app, compare, brand_sensors
 * Keep in sync with scrapers/lib/sensor_vendor.py
 */
(function (global) {
  "use strict";

  function text(v) {
    return v == null ? "" : String(v).trim();
  }

  /**
   * Infer chip vendor family from free-text sensor string.
   * @returns {string} vendor label or "" if empty; "其他/未归类" if unknown
   */
  function chipVendor(sensor) {
    const s = text(sensor);
    if (!s) return "";
    const u = s.toUpperCase().replace(/\s+/g, "");
    const raw = s.toUpperCase();

    // Sony
    if (
      u.startsWith("IMX") ||
      u.includes("SONY") ||
      /^ICX[\d-]/.test(u) ||
      u.includes("PREGIUS") ||
      u.includes("STARVIS") ||
      u.startsWith("ILX") ||
      u.startsWith("TCD")
    )
      return "Sony";

    // Gpixel (before G1 Hamamatsu)
    if (
      u.startsWith("GMAX") ||
      u.startsWith("GSENSE") ||
      u.startsWith("GSPRINT") ||
      u.startsWith("GLT") ||
      /^GL\d/.test(u) ||
      u.includes("GPIXEL")
    )
      return "Gpixel";

    // Hamamatsu InGaAs / scientific — G12242-0707W etc.
    if (
      /^G1\d/.test(u) ||
      u.startsWith("G12") ||
      u.includes("HAMAMATSU") ||
      u.startsWith("S13") ||
      u.startsWith("S14") ||
      u.includes("INTENSIFIED") ||
      u.startsWith("VOX")
    )
      return "Hamamatsu";

    // onsemi / Aptina / Micron legacy
    if (
      u.startsWith("AR0") ||
      u.startsWith("AR1") ||
      u.startsWith("AR2") ||
      u.startsWith("MT9") ||
      u.startsWith("KAI") ||
      u.startsWith("RJ") ||
      u.startsWith("KLI") ||
      u.includes("ONSEMI") ||
      u.includes("ON SEMI") ||
      u.includes("APTINA") ||
      u.includes("MICRON") ||
      u.startsWith("PYTHON") ||
      u.startsWith("XGS") ||
      u.startsWith("LUPA") ||
      u.startsWith("VITA") ||
      u.startsWith("NOIP")
    )
      return "onsemi";

    // ams / CMOSIS / Mira
    if (
      u.startsWith("CMV") ||
      u.startsWith("CHR") ||
      /^DR-?\d/.test(u) ||
      u.startsWith("MIRA") ||
      (u.includes("AMS") && !u.includes("SMARTSENS"))
    )
      return "ams";

    // Canon 120MX / LI8020 before e2v LI*
    if (u.startsWith("120MX") || u.startsWith("LI8020") || /^LI\d{4}/.test(u) || u.includes("CANON"))
      return "Canon";

    // Teledyne e2v
    if (
      u.startsWith("EV76") ||
      u.startsWith("EV2") ||
      u.startsWith("LINCE") ||
      u.startsWith("EMERALD") ||
      u.includes("E2V") ||
      (u.includes("TELEDYNE") && !u.includes("DALSA")) ||
      /^LI\d/.test(u)
    )
      return "E2V";

    // 中芯热成 — colloidal quantum-dot infrared FPA (CQD SWIR)
    if (s.includes("中芯热成") || /CQD-?15/i.test(s) || u.includes("ZHONGXINRECHENG"))
      return "中芯热成";

    // SCD before SmartSens SC*
    if (u.startsWith("SCD") || u.includes("SCD CARDINAL") || /\bSCD\b/.test(raw))
      return "SCD";

    // SmartSens LA SC430LA / SC830LA
    if (/^SC\d/.test(u) || u.includes("SMARTSENS")) return "SmartSens";

    // RGBIC 南北微 P7044 / P5088
    if (/^P70\d{2}/.test(u) || /^P50\d{2}/.test(u) || u.includes("RGBIC") || u.includes("南北微"))
      return "RGBIC";

    if (u.includes("XENICS")) return "Xenics";
    if (u.startsWith("LUX")) return "Luxima";
    if (u.startsWith("MN")) return "Panasonic";
    if (u.includes("VIEWORKS") || u.startsWith("ISX") || u.startsWith("ISG")) return "Vieworks";
    if (u.startsWith("VR")) return "Vision Research";
    if (u.includes("NED")) return "NED";
    if (u.startsWith("OG") || u.startsWith("OV") || u.startsWith("OS") || u.includes("PIXELPLUS"))
      return "OmniVision";
    if (u.startsWith("PS") || u.includes("PIXART")) return "PixArt";
    if (u.includes("SNAKE")) return "Photonfocus";
    if (u.includes("SHARP")) return "Sharp";
    if (u.includes("BRIGATES") || u.includes("锐芯")) return "Brigates";
    if (u.includes("TELI")) return "TELI";
    if (u.startsWith("GC")) return "GalaxyCore";
    if (u.includes("INGAAS")) return "InGaAs";

    return "其他/未归类";
  }

  /** Normalize chip PN for matching (IMX250-AALR → IMX250) */
  function chipKey(sensor) {
    const s = text(sensor);
    if (!s) return "";
    const u = s.toUpperCase();
    const m = u.match(
      /(ICX[\d-]+[A-Z0-9]*|IMX\d{3,}[A-Z0-9]*|GMAX\d+[A-Z0-9]*|GSENSE\d+[A-Z0-9]*|GSPRINT\d+[A-Z0-9]*|GLT\d+[A-Z0-9]*|GL\d{2,}[\w-]*|AR0\d{2,}[A-Z0-9]*|AR1\d{2,}[A-Z0-9]*|MT9[\w-]+|CMV\d+[\w-]*|PYTHON\d+[\w-]*|EV76C\d+[\w-]*|EV2S[\w-]*|SC\d+[A-Z0-9]*|P\d{4,}[A-Z0-9]*|G1\d{4,}[\w-]*|MIRA\d+[A-Z0-9]*|LI\d+[A-Z0-9]*|KAI-?[\w-]+|KLI[\w-]*)/
    );
    if (m) return m[1];
    return s;
  }

  function num(v) {
    if (v === null || v === undefined || v === "") return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  }

  /** Industry type sizes — keep in sync with scrapers/lib/normalize.py */
  const OPTICAL_STANDARDS = [
    ['1/4"', 4.0],
    ['1/3.6"', 5.0],
    ['1/3.2"', 5.7],
    ['1/3.1"', 5.8],
    ['1/3"', 6.0],
    ['1/2.9"', 6.23],
    ['1/2.8"', 6.46],
    ['1/2.7"', 6.72],
    ['1/2.5"', 7.18],
    ['1/2.3"', 7.66],
    ['1/2"', 8.0],
    ['1/1.8"', 8.93],
    ['1/1.7"', 9.5],
    ['1/1.6"', 10.0],
    ['2/3"', 11.0],
    ['1/1.2"', 13.4],
    ['1"', 16.0],
    ['1.1"', 17.6],
    ['1.2"', 18.8],
    ['4/3"', 22.5],
    ["APS-C", 28.2],
    ["APS-H", 32.6],
    ["35mm", 43.3],
  ];

  /** Canonicalize optical format strings for display (add ", drop junk). */
  function normalizeOpticalLabel(raw) {
    if (raw == null || raw === "") return "";
    let s = String(raw).trim();
    if (!s || s.startsWith("DATE")) return "";
    s = s
      .replace(/[″”'＇]/g, '"')
      .replace(/''/g, '"')
      .replace(/\binch(es)?\b/gi, '"')
      .replace(/\s+/g, " ")
      .trim();
    // already ~6.4mm
    if (/^~\d+(\.\d+)?mm$/i.test(s)) return s;
    const low = s.toLowerCase().replace(/\s+/g, "");
    if (low.includes("aps-h") || low === "apsh") return "APS-H";
    if (low.includes("aps-c") || low === "apsc" || low === "aps") return "APS-C";
    if (low.includes("fullframe") || low.includes("35mm")) return "35mm";
    // fraction 1/2.8 or 1/2.8"
    let m = s.match(/(\d+)\s*\/\s*(\d+(?:\.\d+)?)\s*"?/);
    if (m) {
      const lab = `${m[1]}/${m[2]}"`;
      const hit = OPTICAL_STANDARDS.find(([l]) => l.toLowerCase() === lab.toLowerCase());
      return hit ? hit[0] : lab;
    }
    // bare 1.1 or 1.1"
    m = s.match(/^(\d+(?:\.\d+)?)\s*"?$/);
    if (m) {
      const fv = parseFloat(m[1]);
      if (fv < 1) return ""; // reject bogus 0.4"
      const lab = `${m[1]}"`;
      const hit = OPTICAL_STANDARDS.find(([l]) => l.toLowerCase() === lab.toLowerCase());
      return hit ? hit[0] : lab;
    }
    // mm diagonal
    m = s.match(/(?:diag(?:onal)?[:\s]*)?(\d+(?:\.\d+)?)\s*mm\b/i);
    if (m && !/[x×]/i.test(s)) {
      const diag = parseFloat(m[1]);
      if (diag >= 2 && diag <= 50) return matchOpticalFromDiag(diag);
    }
    return s.endsWith('"') ? s : s;
  }

  function matchOpticalFromDiag(diagMm) {
    let best = null;
    let bestErr = 1e9;
    for (const [label, nom] of OPTICAL_STANDARDS) {
      const err = Math.abs(diagMm - nom) / nom;
      if (err < bestErr) {
        bestErr = err;
        best = label;
      }
    }
    if (bestErr > 0.12) return `~${diagMm.toFixed(1)}mm`;
    return best;
  }

  /**
   * Sensor diagonal (mm) and optical format label from res × pixel_um.
   * Prefers calculation (same chip → same format) over raw catalog strings.
   * @returns {{ label: string, diagMm: number|null, sizeW: number|null, sizeH: number|null }}
   */
  function opticalFormat(row) {
    const w = num(row && row.res_w);
    const h = num(row && row.res_h);
    let p = num(row && row.pixel_um);
    const catalogLab = normalizeOpticalLabel(row && row.optical_format);

    // precomputed size from master catalog
    let sizeW = num(row && row.sensor_size_w_mm);
    let sizeH = num(row && row.sensor_size_h_mm);
    let diagMm = num(row && row.sensor_diag_mm);

    if (w != null && h != null && p != null && w > 0 && h > 0 && p > 0) {
      sizeW = Math.round(((w * p) / 1000) * 100) / 100;
      sizeH = Math.round(((h * p) / 1000) * 100) / 100;
      diagMm = Math.round(Math.sqrt(sizeW * sizeW + sizeH * sizeH) * 100) / 100;
      const label = matchOpticalFromDiag(diagMm) || catalogLab || "—";
      return { label, diagMm, sizeW, sizeH };
    }

    // no pixel: use catalog format (normalized); size may still be precomputed
    if (sizeW != null && sizeH != null) {
      diagMm =
        diagMm != null
          ? diagMm
          : Math.round(Math.sqrt(sizeW * sizeW + sizeH * sizeH) * 100) / 100;
    }
    return {
      label: catalogLab || (row && row.optical_format) || "—",
      diagMm,
      sizeW,
      sizeH,
    };
  }

  /** Format active area as "W×H" mm for table display. */
  function sensorSizeText(row) {
    const of = opticalFormat(row);
    if (of.sizeW != null && of.sizeH != null) {
      return `${of.sizeW}×${of.sizeH}`;
    }
    const w = num(row && row.res_w);
    const h = num(row && row.res_h);
    const p = num(row && row.pixel_um);
    if (w != null && h != null && p != null) {
      return `${((w * p) / 1000).toFixed(1)}×${((h * p) / 1000).toFixed(1)}`;
    }
    return "—";
  }

  /** Approximate effective interface bandwidth in MB/s (single-link typical). */
  const IFACE_BW_MBS = {
    USB2: 40,
    USB3: 350,
    USB10: 900,
    GigE: 100,
    "2GigE": 200,
    "2.5GigE": 250,
    "5GigE": 500,
    "10GigE": 1000,
    "10GigE-Fiber": 1000,
    "25GigE": 2500,
    "100GigE": 10000,
    CL: 680,
    CLHS: 3000,
    CXP: 625,
    CXP6: 625,
    CXP12: 1250,
    "CXP-Fiber": 1250,
    HDMI: 600,
    "HD-SDI": 180,
    SDI: 180,
    GMSL2: 600,
    "CSI-2": 400,
    BCON_MIPI: 400,
    Analog: 20,
  };

  /**
   * Estimate payload data rate (MB/s). Assumes bitDepth (default 8).
   * Area: res_w * res_h * fps * bits / 8 / 1e6
   * Line: res_w * line_rate_khz * 1000 * bits / 8 / 1e6
   */
  function dataRateMBs(row, bitDepth) {
    const bits = bitDepth || 8;
    const rw = num(row && row.res_w);
    const rh = num(row && row.res_h);
    const fps = num(row && row.fps);
    const lr = num(row && row.line_rate_khz);
    if (rw != null && lr != null && lr > 0) {
      return (rw * lr * 1000 * bits) / 8 / 1e6;
    }
    if (rw != null && rh != null && fps != null && fps > 0) {
      return (rw * rh * fps * bits) / 8 / 1e6;
    }
    const mp = num(row && row.mp);
    if (mp != null && fps != null && fps > 0) {
      return (mp * 1e6 * fps * bits) / 8 / 1e6;
    }
    return null;
  }

  function ifaceBandwidthMBs(iface) {
    if (!iface) return null;
    const s = String(iface).trim();
    if (IFACE_BW_MBS[s] != null) return IFACE_BW_MBS[s];
    const u = s.toUpperCase().replace(/\s+/g, "");
    if (u.includes("CXP12") || u.includes("CXP-12")) return 1250;
    if (u.includes("CXP6") || u.includes("CXP-6")) return 625;
    if (u.includes("CXP")) return 625;
    if (u.includes("100GIG")) return 10000;
    if (u.includes("25GIG")) return 2500;
    if (u.includes("10GIG")) return 1000;
    if (u.includes("5GIG")) return 500;
    if (u.includes("2.5GIG")) return 250;
    if (u.includes("2GIG") || u.includes("DUALGIG")) return 200;
    if (u.includes("GIGE")) return 100;
    if (u.includes("USB3") || u.includes("USB 3")) return 350;
    if (u.includes("USB2")) return 40;
    if (u.includes("CLHS")) return 3000;
    if (u.includes("CAMERA") || u === "CL") return 680;
    return null;
  }

  /**
   * Bandwidth check: warn when data rate > 70% of interface capacity.
   * @returns {{ rate: number|null, bw: number|null, ratio: number|null, warn: boolean, label: string }}
   */
  function bandwidthCheck(row, bitDepth) {
    const rate = dataRateMBs(row, bitDepth);
    const bw = ifaceBandwidthMBs(row && row.interface);
    if (rate == null) {
      return { rate: null, bw, ratio: null, warn: false, label: "—" };
    }
    const rateStr = rate >= 100 ? rate.toFixed(0) : rate.toFixed(1);
    if (bw == null) {
      return {
        rate,
        bw: null,
        ratio: null,
        warn: false,
        label: `~${rateStr} MB/s`,
      };
    }
    const ratio = rate / bw;
    const warn = ratio > 0.7;
    return {
      rate,
      bw,
      ratio,
      warn,
      label: `~${rateStr}/${bw} MB/s`,
    };
  }

  global.CameraChip = {
    text: text,
    chipVendor: chipVendor,
    chipKey: chipKey,
    opticalFormat: opticalFormat,
    sensorSizeText: sensorSizeText,
    normalizeOpticalLabel: normalizeOpticalLabel,
    dataRateMBs: dataRateMBs,
    ifaceBandwidthMBs: ifaceBandwidthMBs,
    bandwidthCheck: bandwidthCheck,
    IFACE_BW_MBS: IFACE_BW_MBS,
  };
})(typeof window !== "undefined" ? window : globalThis);
