/* Industrial camera selector UI — loads /data/ALL_cameras_list.json */
(function () {
  "use strict";

  const CLASS_ORDER = ["area_mv", "linescan", "highspeed", "scientific", "microscopy"];
  const CLASS_ZH = {
    area_mv: "面阵工业",
    linescan: "线阵/TDI",
    highspeed: "高速",
    scientific: "科学",
    microscopy: "显微/制冷",
  };

  const state = {
    all: [],
    filtered: [],
    classFilter: "",
    sortKey: "brand",
    sortDir: 1,
    page: 1,
    pageSize: 100,
    selectedIdx: -1,
    /** @type {Set<string>} selected brand display names */
    selectedBrands: new Set(),
    brandQuery: "",
    /** @type {Set<string>} selected chip model keys (e.g. IMX250) */
    selectedChips: new Set(),
    chipQuery: "",
    chipVendor: "",
    /** @type {Set<string>} selected interface display names */
    selectedIfaces: new Set(),
    /** @type {Set<string>} selected lens_mount values */
    selectedMounts: new Set(),
    /** suppress hash write while restoring from URL */
    _hashSilent: false,
  };

  const $ = (id) => document.getElementById(id);

  // chipVendor / chipKey / optics / bandwidth from js/shared.js (CameraChip)
  const chipVendor = (s) => (window.CameraChip ? CameraChip.chipVendor(s) : "");
  const chipKey = (s) => (window.CameraChip ? CameraChip.chipKey(s) : "");
  const opticalFormat = (r) =>
    window.CameraChip && CameraChip.opticalFormat
      ? CameraChip.opticalFormat(r)
      : { label: r.optical_format || "—", diagMm: null };
  const bandwidthCheck = (r) =>
    window.CameraChip && CameraChip.bandwidthCheck
      ? CameraChip.bandwidthCheck(r)
      : { rate: null, bw: null, warn: false, label: "—" };

  function num(v) {
    if (v === null || v === undefined || v === "") return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  }

  /**
   * FPS for display/filter: real fps first, else peer/sibling estimate.
   * Source/provenance stays in data (fps_est_source) — UI shows number only.
   */
  function displayFps(r) {
    const real = num(r && r.fps);
    if (real != null && real > 0) return real;
    const est = num(r && r.fps_est);
    if (est != null && est > 0) return est;
    return null;
  }

  function text(v) {
    return (v == null ? "" : String(v)).trim();
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function chips(row) {
    const out = [];
    if (row.scan_type === "TDI") out.push('<span class="chip tdi">TDI</span>');
    else if (row.scan_type === "line-scan") out.push('<span class="chip line">线扫</span>');
    const c = text(row.color).toUpperCase();
    if (c.includes("SWIR")) out.push('<span class="chip swir">SWIR</span>');
    else if (c.includes("UV")) out.push('<span class="chip">UV</span>');
    else if (c.includes("NIR")) out.push('<span class="chip">NIR</span>');
    if ((row.class_secondary || "").includes("special_waveband") && !c.includes("SWIR")) {
      out.push('<span class="chip">波段</span>');
    }
    return out.join("");
  }

  function uniqueSorted(arr) {
    return [...new Set(arr.filter(Boolean))].sort((a, b) =>
      String(a).localeCompare(String(b), "zh")
    );
  }

  function fillSelect(el, values, allLabel) {
    const cur = el.value;
    el.innerHTML = "";
    const o0 = document.createElement("option");
    o0.value = "";
    o0.textContent = allLabel;
    el.appendChild(o0);
    for (const v of values) {
      const o = document.createElement("option");
      o.value = v;
      o.textContent = v;
      el.appendChild(o);
    }
    if ([...el.options].some((o) => o.value === cur)) el.value = cur;
  }

  function buildTabs() {
    const counts = {};
    for (const r of state.all) {
      const k = r.class_primary || "area_mv";
      counts[k] = (counts[k] || 0) + 1;
    }
    const tabs = $("class-tabs");
    tabs.innerHTML = "";
    const allBtn = document.createElement("button");
    allBtn.type = "button";
    allBtn.className = "tab" + (state.classFilter === "" ? " active" : "");
    allBtn.dataset.class = "";
    allBtn.innerHTML = `全部<span class="n">${state.all.length}</span>`;
    tabs.appendChild(allBtn);
    for (const k of CLASS_ORDER) {
      if (!counts[k]) continue;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "tab" + (state.classFilter === k ? " active" : "");
      b.dataset.class = k;
      b.innerHTML = `${CLASS_ZH[k] || k}<span class="n">${counts[k]}</span>`;
      tabs.appendChild(b);
    }
    tabs.onclick = (e) => {
      const btn = e.target.closest(".tab");
      if (!btn) return;
      state.classFilter = btn.dataset.class || "";
      state.page = 1;
      [...tabs.querySelectorAll(".tab")].forEach((t) =>
        t.classList.toggle("active", t === btn)
      );
      applyFilters();
    };
  }

  function poolBase() {
    return state.classFilter
      ? state.all.filter((r) => r.class_primary === state.classFilter)
      : state.all;
  }

  function brandName(r) {
    return text(r.brand || r.brand_key);
  }

  function buildIfaceChecklist() {
    const pool = poolBase();
    const counts = {};
    for (const r of pool) {
      const iface = r.interface;
      if (!iface) continue;
      counts[iface] = (counts[iface] || 0) + 1;
    }
    const valid = new Set(Object.keys(counts));
    for (const iface of [...state.selectedIfaces]) {
      if (!valid.has(iface)) state.selectedIfaces.delete(iface);
    }
    const list = $("f-iface-list");
    const names = Object.keys(counts).sort((a, b) => {
      const sa = state.selectedIfaces.has(a) ? 0 : 1;
      const sb = state.selectedIfaces.has(b) ? 0 : 1;
      if (sa !== sb) return sa - sb;
      return counts[b] - counts[a] || a.localeCompare(b, "zh");
    });
    if (!names.length) {
      list.innerHTML = '<div class="empty-hint">无</div>';
    } else {
      list.innerHTML = names
        .map((n) => {
          const checked = state.selectedIfaces.has(n) ? "checked" : "";
          return `<label class="check-item">
            <input type="checkbox" value="${escapeHtml(n)}" ${checked} />
            <span class="name">${escapeHtml(n)}</span>
            <span class="n">${counts[n]}</span>
          </label>`;
        })
        .join("");
    }
    $("iface-count").textContent = `已选 ${state.selectedIfaces.size}`;
    $("iface-sel-hint").textContent =
      state.selectedIfaces.size > 0 ? `已选 ${state.selectedIfaces.size} 个` : "可多选";
  }

  /** Expand multi-mount "C-mount / M42" into tokens for counting & match */
  function mountTokens(mount) {
    const s = text(mount);
    if (!s) return [];
    return s.split(/\s*\/\s*/).map((x) => x.trim()).filter(Boolean);
  }

  function buildMountChecklist() {
    const pool = poolBase();
    const counts = {};
    for (const r of pool) {
      for (const t of mountTokens(r.lens_mount)) {
        counts[t] = (counts[t] || 0) + 1;
      }
    }
    const valid = new Set(Object.keys(counts));
    for (const m of [...state.selectedMounts]) {
      if (!valid.has(m)) state.selectedMounts.delete(m);
    }
    const list = $("f-mount-list");
    if (!list) return;
    const names = Object.keys(counts).sort((a, b) => {
      const sa = state.selectedMounts.has(a) ? 0 : 1;
      const sb = state.selectedMounts.has(b) ? 0 : 1;
      if (sa !== sb) return sa - sb;
      return counts[b] - counts[a] || a.localeCompare(b, "zh");
    });
    if (!names.length) {
      list.innerHTML = '<div class="empty-hint">无镜头接口数据</div>';
    } else {
      list.innerHTML = names
        .map((n) => {
          const checked = state.selectedMounts.has(n) ? "checked" : "";
          return `<label class="check-item">
            <input type="checkbox" value="${escapeHtml(n)}" ${checked} />
            <span class="name">${escapeHtml(n)}</span>
            <span class="n">${counts[n]}</span>
          </label>`;
        })
        .join("");
    }
    $("mount-count").textContent = `已选 ${state.selectedMounts.size}`;
    $("mount-sel-hint").textContent =
      state.selectedMounts.size > 0 ? `已选 ${state.selectedMounts.size} 个` : "可多选";
  }

  function buildBrandChecklist() {
    const pool = poolBase();
    const counts = {};
    for (const r of pool) {
      const b = brandName(r);
      if (!b) continue;
      counts[b] = (counts[b] || 0) + 1;
    }
    // drop selected brands that no longer exist in current class pool
    const valid = new Set(Object.keys(counts));
    for (const b of [...state.selectedBrands]) {
      if (!valid.has(b)) state.selectedBrands.delete(b);
    }

    const q = state.brandQuery.toLowerCase();
    let names = Object.keys(counts).sort((a, b) => {
      // selected first, then by count
      const sa = state.selectedBrands.has(a) ? 0 : 1;
      const sb = state.selectedBrands.has(b) ? 0 : 1;
      if (sa !== sb) return sa - sb;
      return counts[b] - counts[a] || a.localeCompare(b, "zh");
    });
    if (q) names = names.filter((n) => n.toLowerCase().includes(q));

    const list = $("f-brand-list");
    if (!names.length) {
      list.innerHTML = '<div class="empty-hint">无匹配品牌</div>';
    } else {
      list.innerHTML = names
        .map((n) => {
          const checked = state.selectedBrands.has(n) ? "checked" : "";
          return `<label class="check-item">
            <input type="checkbox" value="${escapeHtml(n)}" ${checked} />
            <span class="name" title="${escapeHtml(n)}">${escapeHtml(n)}</span>
            <span class="n">${counts[n]}</span>
          </label>`;
        })
        .join("");
    }
    $("brand-count").textContent = `已选 ${state.selectedBrands.size}`;
    $("brand-sel-hint").textContent =
      state.selectedBrands.size > 0
        ? `已选 ${state.selectedBrands.size} 个`
        : "可多选";
  }

  function buildFilterOptions() {
    const pool = poolBase();
    buildBrandChecklist();
    buildIfaceChecklist();
    buildMountChecklist();
    fillSelect(
      $("f-color"),
      uniqueSorted(pool.map((r) => r.color)),
      "全部"
    );

    // ① chip vendor options with counts
    const vendorCount = {};
    for (const r of pool) {
      const v = chipVendor(r.sensor);
      if (!v) continue;
      vendorCount[v] = (vendorCount[v] || 0) + 1;
    }
    const vendors = Object.keys(vendorCount).sort((a, b) => {
      if (a === "其他/未归类") return 1;
      if (b === "其他/未归类") return -1;
      return vendorCount[b] - vendorCount[a] || a.localeCompare(b, "zh");
    });
    const curVendor = state.chipVendor || $("f-chip-vendor").value;
    const vendEl = $("f-chip-vendor");
    vendEl.innerHTML = "";
    const o0 = document.createElement("option");
    o0.value = "";
    o0.textContent = "全部厂商（可选）";
    vendEl.appendChild(o0);
    for (const v of vendors) {
      const o = document.createElement("option");
      o.value = v;
      o.textContent = `${v} (${vendorCount[v]})`;
      vendEl.appendChild(o);
    }
    if (curVendor && [...vendEl.options].some((o) => o.value === curVendor)) {
      vendEl.value = curVendor;
      state.chipVendor = curVendor;
    } else {
      vendEl.value = "";
      state.chipVendor = "";
    }

    buildChipModelChecklist();
  }

  function setChipModelEnabled(on) {
    $("f-chip-q").disabled = !on;
    $("chip-all").disabled = !on;
    $("chip-none").disabled = !on;
    $("chip-model-field").classList.toggle("disabled", !on);
  }

  function buildChipModelChecklist() {
    const vendor = state.chipVendor || $("f-chip-vendor").value;
    const list = $("f-chip-list");

    // ✅ 不强制要求选厂商：可选「全部厂商」直接搜索芯片
    if (!vendor) {
      // show all chips from the pool (no vendor filter)
      const pool = poolBase().filter((r) => text(r.sensor));
      const counts = {};
      for (const r of pool) {
        const k = chipKey(r.sensor) || text(r.sensor);
        if (!k) continue;
        counts[k] = (counts[k] || 0) + 1;
      }
      const valid = new Set(Object.keys(counts));
      for (const c of [...state.selectedChips]) {
        if (!valid.has(c)) state.selectedChips.delete(c);
      }
      setChipModelEnabled(true);
      const q = state.chipQuery.toLowerCase();
      let keys = Object.keys(counts).sort((a, b) => {
        const sa = state.selectedChips.has(a) ? 0 : 1;
        const sb = state.selectedChips.has(b) ? 0 : 1;
        if (sa !== sb) return sa - sb;
        return counts[b] - counts[a] || a.localeCompare(b);
      });
      if (q) keys = keys.filter((k) => k.toLowerCase().includes(q));

      if (!keys.length) {
        list.innerHTML = '<div class="empty-hint">无匹配芯片</div>';
      } else {
        list.innerHTML = keys
          .slice(0, 500)
          .map((k) => {
            const checked = state.selectedChips.has(k) ? "checked" : "";
            return `<label class="check-item">
              <input type="checkbox" value="${escapeHtml(k)}" ${checked} />
              <span class="name mono" title="${escapeHtml(k)}">${escapeHtml(k)}</span>
              <span class="n">${counts[k]}</span>
            </label>`;
          })
          .join("");
      }
      $("chip-count").textContent = `已选 ${state.selectedChips.size}`;
      $("chip-sel-hint").textContent =
        state.selectedChips.size > 0
          ? `已选 ${state.selectedChips.size} 个`
          : `全部厂商 · 可直接搜索`;
      return;
    }

    setChipModelEnabled(true);
    const pool = poolBase().filter((r) => {
      if (!text(r.sensor)) return false;
      return chipVendor(r.sensor) === vendor;
    });
    const counts = {};
    for (const r of pool) {
      const k = chipKey(r.sensor) || text(r.sensor);
      if (!k) continue;
      counts[k] = (counts[k] || 0) + 1;
    }
    // drop chips not in this vendor
    const valid = new Set(Object.keys(counts));
    for (const c of [...state.selectedChips]) {
      if (!valid.has(c)) state.selectedChips.delete(c);
    }

    const q = state.chipQuery.toLowerCase();
    let keys = Object.keys(counts).sort((a, b) => {
      const sa = state.selectedChips.has(a) ? 0 : 1;
      const sb = state.selectedChips.has(b) ? 0 : 1;
      if (sa !== sb) return sa - sb;
      return counts[b] - counts[a] || a.localeCompare(b);
    });
    if (q) keys = keys.filter((k) => k.toLowerCase().includes(q));

    if (!keys.length) {
      list.innerHTML = '<div class="empty-hint">该厂商下无匹配型号</div>';
    } else {
      list.innerHTML = keys
        .slice(0, 500)
        .map((k) => {
          const checked = state.selectedChips.has(k) ? "checked" : "";
          return `<label class="check-item">
            <input type="checkbox" value="${escapeHtml(k)}" ${checked} />
            <span class="name mono" title="${escapeHtml(k)}">${escapeHtml(k)}</span>
            <span class="n">${counts[k]}</span>
          </label>`;
        })
        .join("");
    }
    $("chip-count").textContent = `已选 ${state.selectedChips.size}`;
    $("chip-sel-hint").textContent =
      state.selectedChips.size > 0
        ? `已选 ${state.selectedChips.size} 个`
        : `${vendor} · 可多选`;
  }

  function getFilters() {
    return {
      q: text($("f-q").value).toLowerCase(),
      brands: state.selectedBrands,
      ifaces: state.selectedIfaces,
      mounts: state.selectedMounts,
      color: $("f-color").value,
      scan: $("f-scan").value,
      series: text($("f-series").value).toLowerCase(),
      chipVendor: state.chipVendor || $("f-chip-vendor").value,
      chips: state.selectedChips,
      hasChip: $("f-has-chip").checked,
      mpMin: num($("f-mp-min").value),
      mpMax: num($("f-mp-max").value),
      fpsMin: num($("f-fps-min").value),
      lrMin: num($("f-lr-min").value),
      rwMin: num($("f-rw-min").value),
      rwMax: num($("f-rw-max").value),
      pxMin: num($("f-px-min").value),
      pxMax: num($("f-px-max").value),
      szMin: num($("f-sz-min").value),
      szMax: num($("f-sz-max").value),
    };
  }

  function matchRow(r, f) {
    if (state.classFilter && r.class_primary !== state.classFilter) return false;
    if (f.brands && f.brands.size > 0) {
      const b = brandName(r);
      if (!f.brands.has(b)) return false;
    }
    if (f.ifaces && f.ifaces.size > 0 && !f.ifaces.has(r.interface)) return false;
    if (f.mounts && f.mounts.size > 0) {
      const tokens = mountTokens(r.lens_mount);
      if (!tokens.some((t) => f.mounts.has(t))) return false;
    }
    if (f.color && r.color !== f.color) return false;
    if (f.scan && r.scan_type !== f.scan) return false;
    if (f.series && !text(r.series).toLowerCase().includes(f.series)) return false;

    const sens = text(r.sensor);
    if (f.hasChip && !sens) return false;
    if (f.chipVendor) {
      if (chipVendor(sens) !== f.chipVendor) return false;
    }
    if (f.chips && f.chips.size > 0) {
      const key = chipKey(sens) || sens;
      // match if key equals any selected, or selected is prefix of key
      let ok = false;
      for (const c of f.chips) {
        const cu = c.toUpperCase();
        const ku = key.toUpperCase();
        if (ku === cu || ku.startsWith(cu) || sens.toUpperCase().includes(cu)) {
          ok = true;
          break;
        }
      }
      if (!ok) return false;
    }

    const mp = num(r.mp);
    if (f.mpMin != null && (mp == null || mp < f.mpMin)) return false;
    if (f.mpMax != null && (mp == null || mp > f.mpMax)) return false;
    const fps = displayFps(r);
    if (f.fpsMin != null && (fps == null || fps < f.fpsMin)) return false;
    const lr = num(r.line_rate_khz);
    if (f.lrMin != null && (lr == null || lr < f.lrMin)) return false;
    const rw = num(r.res_w);
    if (f.rwMin != null && (rw == null || rw < f.rwMin)) return false;
    if (f.rwMax != null && (rw == null || rw > f.rwMax)) return false;

    // pixel size filter (µm)
    const px = num(r.pixel_um);
    if (f.pxMin != null && (px == null || px < f.pxMin)) return false;
    if (f.pxMax != null && (px == null || px > f.pxMax)) return false;

    // sensor size filter (mm), calculated as max(width, height) of sensor chip
    if (f.szMin != null || f.szMax != null) {
      const w = num(r.res_w);
      const h = num(r.res_h);
      const p = px;
      if (w != null && h != null && p != null) {
        const sizeW = (w * p) / 1000;
        const sizeH = (h * p) / 1000;
        const size = Math.max(sizeW, sizeH); // use larger dimension
        if (f.szMin != null && size < f.szMin) return false;
        if (f.szMax != null && size > f.szMax) return false;
      } else {
        return false; // can't calculate, skip
      }
    }

    if (f.q) {
      const blob = [r.model, r.brand, r.brand_key, r.series, r.sensor, r.res]
        .map(text)
        .join(" ")
        .toLowerCase();
      if (!blob.includes(f.q)) return false;
    }
    return true;
  }

  function applyFilters(opts) {
    const keepPage = opts && opts.keepPage;
    const f = getFilters();
    state.filtered = state.all.filter((r) => matchRow(r, f));
    sortFiltered();
    if (!keepPage) state.page = 1;
    $("match-n").textContent = String(state.filtered.length);
    // refresh dependent lists; preserve vendor + selected chips
    const vendorKeep = state.chipVendor || $("f-chip-vendor").value;
    buildFilterOptions();
    if (vendorKeep && [...$("f-chip-vendor").options].some((o) => o.value === vendorKeep)) {
      $("f-chip-vendor").value = vendorKeep;
      state.chipVendor = vendorKeep;
    }
    buildChipModelChecklist();
    renderTable();
    syncHash();
  }

  // ── B1: URL hash ↔ filters ──────────────────────────────────────────
  function setJoin(set) {
    return [...set].join(",");
  }

  function parseSet(s) {
    if (!s) return new Set();
    return new Set(
      String(s)
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean)
    );
  }

  function syncHash() {
    if (state._hashSilent) return;
    const f = getFilters();
    const p = new URLSearchParams();
    if (state.classFilter) p.set("class", state.classFilter);
    if (f.brands && f.brands.size) p.set("brand", setJoin(f.brands));
    if (f.ifaces && f.ifaces.size) p.set("iface", setJoin(f.ifaces));
    if (f.mounts && f.mounts.size) p.set("mount", setJoin(f.mounts));
    if (f.color) p.set("color", f.color);
    if (f.scan) p.set("scan", f.scan);
    if (f.series) p.set("series", f.series);
    if (f.chipVendor) p.set("chipVendor", f.chipVendor);
    if (f.chips && f.chips.size) p.set("chip", setJoin(f.chips));
    if (f.hasChip) p.set("hasChip", "1");
    if (f.mpMin != null) p.set("mpMin", String(f.mpMin));
    if (f.mpMax != null) p.set("mpMax", String(f.mpMax));
    if (f.fpsMin != null) p.set("fpsMin", String(f.fpsMin));
    if (f.lrMin != null) p.set("lrMin", String(f.lrMin));
    if (f.rwMin != null) p.set("rwMin", String(f.rwMin));
    if (f.rwMax != null) p.set("rwMax", String(f.rwMax));
    if (f.pxMin != null) p.set("pxMin", String(f.pxMin));
    if (f.pxMax != null) p.set("pxMax", String(f.pxMax));
    if (f.szMin != null) p.set("szMin", String(f.szMin));
    if (f.szMax != null) p.set("szMax", String(f.szMax));
    if (f.q) p.set("q", f.q);
    if (state.page > 1) p.set("page", String(state.page));
    if (state.pageSize !== 100) p.set("pageSize", String(state.pageSize));
    if (state.sortKey !== "brand") p.set("sort", state.sortKey);
    if (state.sortDir !== 1) p.set("dir", String(state.sortDir));
    const qs = p.toString();
    const next = qs ? "#" + qs : "";
    if (location.hash !== next) {
      history.replaceState(null, "", next || location.pathname + location.search);
    }
  }

  function applyHashToControls() {
    const raw = location.hash.replace(/^#/, "");
    if (!raw) return false;
    let p;
    try {
      p = new URLSearchParams(raw);
    } catch (_) {
      return false;
    }
    if (![...p.keys()].length) return false;

    state.classFilter = p.get("class") || "";
    state.selectedBrands = parseSet(p.get("brand"));
    state.selectedIfaces = parseSet(p.get("iface"));
    state.selectedMounts = parseSet(p.get("mount"));
    state.selectedChips = parseSet(p.get("chip"));
    state.chipVendor = p.get("chipVendor") || "";
    state.chipQuery = "";
    state.brandQuery = "";

    const setVal = (id, v) => {
      const el = $(id);
      if (el) el.value = v == null ? "" : v;
    };
    setVal("f-color", p.get("color") || "");
    setVal("f-scan", p.get("scan") || "");
    setVal("f-series", p.get("series") || "");
    setVal("f-chip-vendor", state.chipVendor);
    setVal("f-has-chip", ""); // checkbox below
    $("f-has-chip").checked = p.get("hasChip") === "1";
    setVal("f-mp-min", p.get("mpMin") || "");
    setVal("f-mp-max", p.get("mpMax") || "");
    setVal("f-fps-min", p.get("fpsMin") || "");
    setVal("f-lr-min", p.get("lrMin") || "");
    setVal("f-rw-min", p.get("rwMin") || "");
    setVal("f-rw-max", p.get("rwMax") || "");
    setVal("f-px-min", p.get("pxMin") || "");
    setVal("f-px-max", p.get("pxMax") || "");
    setVal("f-sz-min", p.get("szMin") || "");
    setVal("f-sz-max", p.get("szMax") || "");
    setVal("f-q", p.get("q") || "");
    setVal("f-brand-q", "");
    setVal("f-chip-q", "");

    const pg = parseInt(p.get("page") || "1", 10);
    if (Number.isFinite(pg) && pg > 0) state.page = pg;
    const ps = parseInt(p.get("pageSize") || "", 10);
    if (Number.isFinite(ps) && ps > 0) {
      state.pageSize = ps;
      const psEl = $("page-size");
      if (psEl && [...psEl.options].some((o) => Number(o.value) === ps)) {
        psEl.value = String(ps);
      }
    }
    if (p.get("sort")) state.sortKey = p.get("sort");
    if (p.get("dir")) state.sortDir = Number(p.get("dir")) || 1;
    return true;
  }

  /** Format sensor size as "W×H" mm (uses shared helper + precomputed fields) */
  function sensorSizeMM(r) {
    if (window.CameraChip && CameraChip.sensorSizeText) {
      return CameraChip.sensorSizeText(r);
    }
    if (r.sensor_size_w_mm != null && r.sensor_size_h_mm != null) {
      return `${r.sensor_size_w_mm}×${r.sensor_size_h_mm}`;
    }
    const w = num(r.res_w);
    const h = num(r.res_h);
    const p = num(r.pixel_um);
    if (w == null || h == null || p == null) return "—";
    const sw = ((w * p) / 1000).toFixed(1);
    const sh = ((h * p) / 1000).toFixed(1);
    return `${sw}×${sh}`;
  }

  function sortFiltered() {
    const k = state.sortKey;
    const d = state.sortDir;
    state.filtered.sort((a, b) => {
      let va, vb;
      if (k === "sensor_size_mm") {
        const wA = num(a.res_w), hA = num(a.res_h), pA = num(a.pixel_um);
        const wB = num(b.res_w), hB = num(b.res_h), pB = num(b.pixel_um);
        va = wA && hA && pA ? Math.max((wA * pA) / 1000, (hA * pA) / 1000) : null;
        vb = wB && hB && pB ? Math.max((wB * pB) / 1000, (hB * pB) / 1000) : null;
      } else if (k === "optical_format") {
        va = opticalFormat(a).diagMm;
        vb = opticalFormat(b).diagMm;
      } else {
        va = a[k];
        vb = b[k];
      }
      if (va == null) va = "";
      if (vb == null) vb = "";
      if (typeof va === "number" && typeof vb === "number") return (va - vb) * d;
      return String(va).localeCompare(String(vb), "zh", { numeric: true }) * d;
    });
  }

  function pageSlice() {
    const start = (state.page - 1) * state.pageSize;
    return state.filtered.slice(start, start + state.pageSize);
  }

  function renderTable() {
    const wrap = $("table-wrap");
    const pager = $("pager");
    if (!state.filtered.length) {
      wrap.innerHTML = '<div class="empty">无匹配机型，请调整筛选条件</div>';
      pager.hidden = true;
      return;
    }
    const totalPages = Math.max(1, Math.ceil(state.filtered.length / state.pageSize));
    if (state.page > totalPages) state.page = totalPages;
    const rows = pageSlice();
    const start = (state.page - 1) * state.pageSize;

    const th = (key, label) => {
      const active = state.sortKey === key;
      const arrow = active ? (state.sortDir > 0 ? "▲" : "▼") : "↕";
      return `<th data-sort="${key}" class="${active ? "active" : ""}">${label}<span class="sort">${arrow}</span></th>`;
    };

    let html = `<table><thead><tr>
      ${th("brand", "品牌")}
      ${th("model", "型号")}
      ${th("series", "系列")}
      ${th("res", "分辨率")}
      ${th("sensor_size_mm", "靶面 mm")}
      ${th("optical_format", "光学格式")}
      ${th("mp", "MP")}
      ${th("fps", "帧率")}
      ${th("line_rate_khz", "行频kHz")}
      ${th("interface", "接口")}
      ${th("lens_mount", "镜头")}
      ${th("color", "颜色")}
      ${th("sensor", "芯片")}
      <th>数据率</th>
      <th>标签</th>
    </tr></thead><tbody>`;

    rows.forEach((r, i) => {
      const idx = start + i;
      const ck = chipKey(r.sensor);
      const cv = chipVendor(r.sensor);
      const sensorTitle = r.sensor
        ? `${r.sensor}${cv ? " · " + cv : ""}（点击筛选该芯片）`
        : "";
      const of = opticalFormat(r);
      const opticTitle =
        of.diagMm != null
          ? `对角线 ${of.diagMm} mm${of.sizeW != null ? ` · ${of.sizeW}×${of.sizeH} mm` : ""}`
          : "光学格式（由分辨率×像元估算）";
      const bw = bandwidthCheck(r);
      let bwHtml = "—";
      if (bw.rate != null) {
        const tip = bw.bw != null
          ? `估算数据率 ${bw.rate.toFixed(1)} MB/s（8bit）/ 接口约 ${bw.bw} MB/s 有效带宽；阈值>70% 时警告`
          : `估算数据率 ${bw.rate.toFixed(1)} MB/s（8bit，接口带宽未知）`;
        if (bw.warn) {
          bwHtml = `<span class="chip bw-warn" title="${escapeHtml(tip)}">⚠️ ${escapeHtml(bw.label)}</span>`;
        } else {
          bwHtml = `<span class="muted-rate" title="${escapeHtml(tip)}">${escapeHtml(bw.label)}</span>`;
        }
      }
      html += `<tr data-idx="${idx}" class="${idx === state.selectedIdx ? "selected" : ""}">
        <td>${escapeHtml(r.brand || r.brand_key || "")}</td>
        <td class="mono" title="${escapeHtml(r.model || "")}">${escapeHtml(r.model || "")}</td>
        <td class="muted">${escapeHtml(r.series || "")}</td>
        <td class="mono">${escapeHtml(r.res || "")}</td>
        <td class="mono" title="靶面尺寸">${sensorSizeMM(r)}</td>
        <td class="mono" title="${escapeHtml(opticTitle)}">${escapeHtml(of.label)}</td>
        <td>${r.mp != null ? r.mp : "—"}</td>
        <td>${displayFps(r) != null ? displayFps(r) : "—"}</td>
        <td>${r.line_rate_khz != null ? r.line_rate_khz : "—"}</td>
        <td>${escapeHtml(r.interface || "—")}</td>
        <td class="muted">${escapeHtml(r.lens_mount || "—")}</td>
        <td>${escapeHtml(r.color || "—")}</td>
        <td class="muted sensor-cell" data-chip="${escapeHtml(ck)}" data-vendor="${escapeHtml(cv)}" title="${escapeHtml(sensorTitle)}">${escapeHtml(r.sensor || "—")}</td>
        <td class="bw-cell">${bwHtml}</td>
        <td>${chips(r)}</td>
      </tr>`;
    });
    html += "</tbody></table>";
    wrap.innerHTML = html;

    wrap.querySelector("thead").onclick = (e) => {
      const thEl = e.target.closest("th[data-sort]");
      if (!thEl) return;
      const key = thEl.dataset.sort;
      if (state.sortKey === key) state.sortDir *= -1;
      else {
        state.sortKey = key;
        state.sortDir = 1;
      }
      sortFiltered();
      renderTable();
      syncHash();
    };

    wrap.querySelector("tbody").onclick = (e) => {
      const chipCell = e.target.closest("td.sensor-cell[data-chip]");
      if (chipCell && chipCell.dataset.chip) {
        e.stopPropagation();
        const vend = chipCell.dataset.vendor || "";
        const chip = chipCell.dataset.chip;
        if (vend && [...$("f-chip-vendor").options].some((o) => o.value === vend)) {
          if (state.chipVendor !== vend) {
            state.selectedChips.clear();
          }
          state.chipVendor = vend;
          $("f-chip-vendor").value = vend;
        }
        state.selectedChips.add(chip);
        $("f-has-chip").checked = true;
        state.chipQuery = "";
        $("f-chip-q").value = "";
        buildChipModelChecklist();
        state.page = 1;
        applyFilters();
        return;
      }
      const tr = e.target.closest("tr[data-idx]");
      if (!tr) return;
      const idx = Number(tr.dataset.idx);
      openDrawer(state.filtered[idx], idx);
    };

    pager.hidden = false;
    $("pg-info").textContent = `第 ${state.page} / ${totalPages} 页 · 本页 ${rows.length} 条`;
    $("pg-prev").disabled = state.page <= 1;
    $("pg-next").disabled = state.page >= totalPages;
  }

  function openDrawer(row, idx) {
    if (!row) return;
    state.selectedIdx = idx;
    $("d-model").textContent = row.model || "—";
    const of = opticalFormat(row);
    const bw = bandwidthCheck(row);
    const opticDetail =
      of.diagMm != null
        ? `${of.label}（对角线 ${of.diagMm} mm${
            of.sizeW != null ? `，靶面 ${of.sizeW}×${of.sizeH} mm` : ""
          }）`
        : of.label;
    let bwDetail = bw.label;
    if (bw.rate != null) {
      bwDetail =
        `约 ${bw.rate.toFixed(1)} MB/s（按 8bit 估算）` +
        (bw.bw != null
          ? `；接口有效带宽约 ${bw.bw} MB/s` +
            (bw.warn ? " ⚠️ 超过 70% 容量，可能需更高规格/多链路" : "（充足）")
          : "；接口带宽未知");
    }
    const fields = [
      ["大类", row.class_primary_zh || row.class_primary],
      ["品牌", row.brand],
      ["内部 key", row.brand_key],
      ["系列", row.series],
      ["扫描类型", row.scan_type],
      ["分辨率", row.res],
      ["水平像素", row.res_w],
      ["垂直像素", row.res_h],
      ["MP", row.mp],
      ["帧率 fps", displayFps(row)],
      ["行频 kHz", row.line_rate_khz],
      ["接口", row.interface],
      ["镜头接口", row.lens_mount],
      ["颜色/波段", row.color],
      ["波长", row.wavelength],
      ["像元 µm", row.pixel_um],
      ["靶面尺寸", sensorSizeMM(row)],
      ["光学格式", opticDetail],
      ["数据率/带宽", bwDetail],
      ["快门", row.shutter],
      ["芯片型号", row.sensor],
      ["芯片厂商(推断)", chipVendor(row.sensor) || "—"],
      ["芯片 key", chipKey(row.sensor) || "—"],
      ["次级标签", row.class_secondary],
      ["源文件", row.source_file],
      ["抓取日期", row.scraped_at],
      ["状态", row.status],
    ];
    let html = '<dl class="kv">';
    for (const [k, v] of fields) {
      if (v == null || v === "") continue;
      html += `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(String(v))}</dd>`;
    }
    html += "</dl>";
    if (row.url) {
      html += `<p><a href="${escapeHtml(row.url)}" target="_blank" rel="noopener">打开产品页 ↗</a></p>`;
    }
    const cmpQ = encodeURIComponent(row.model || "");
    html += `<p style="margin-top:14px"><a class="btn primary" style="display:inline-block;text-decoration:none;padding:8px 14px" href="compare.html?model=${cmpQ}">以此型号做对比 →</a></p>`;
    $("d-body").innerHTML = html;
    $("drawer").classList.add("open");
    $("drawer-backdrop").classList.add("open");
    $("drawer").setAttribute("aria-hidden", "false");
    renderTable();
  }

  function closeDrawer() {
    state.selectedIdx = -1;
    $("drawer").classList.remove("open");
    $("drawer-backdrop").classList.remove("open");
    $("drawer").setAttribute("aria-hidden", "true");
    renderTable();
  }

  function exportCsv() {
    const cols = [
      "class_primary_zh",
      "brand",
      "model",
      "series",
      "scan_type",
      "res",
      "mp",
      "fps",
      "line_rate_khz",
      "interface",
      "lens_mount",
      "optical_format",
      "sensor_diag_mm",
      "data_rate_mbs",
      "bw_warn",
      "color",
      "sensor",
      "chip_vendor",
      "chip_key",
      "url",
    ];
    const enriched = state.filtered.map((r) => {
      const of = opticalFormat(r);
      const bw = bandwidthCheck(r);
      return {
        ...r,
        optical_format: of.label !== "—" ? of.label : r.optical_format || "",
        sensor_diag_mm: of.diagMm != null ? of.diagMm : r.sensor_diag_mm || "",
        data_rate_mbs: bw.rate != null ? Math.round(bw.rate * 10) / 10 : "",
        bw_warn: bw.warn ? "1" : "",
        chip_vendor: chipVendor(r.sensor),
        chip_key: chipKey(r.sensor),
      };
    });
    const esc = (v) => {
      const s = v == null ? "" : String(v);
      if (/[",\n]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
      return s;
    };
    const lines = [cols.join(",")];
    for (const r of enriched) {
      lines.push(cols.map((c) => esc(r[c])).join(","));
    }
    const blob = new Blob(["\ufeff" + lines.join("\n")], {
      type: "text/csv;charset=utf-8",
    });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `camera_filter_${state.filtered.length}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  function resetFilters() {
    state.classFilter = "";
    state.selectedBrands = new Set();
    state.brandQuery = "";
    state.selectedIfaces = new Set();
    state.selectedMounts = new Set();
    state.selectedChips = new Set();
    state.chipQuery = "";
    state.chipVendor = "";
    $("f-brand-q").value = "";
    $("f-chip-q").value = "";
    $("f-color").value = "";
    $("f-scan").value = "";
    $("f-series").value = "";
    $("f-chip-vendor").value = "";
    $("f-has-chip").checked = false;
    $("f-mp-min").value = "";
    $("f-mp-max").value = "";
    $("f-fps-min").value = "";
    $("f-lr-min").value = "";
    $("f-rw-min").value = "";
    $("f-rw-max").value = "";
    $("f-px-min").value = "";
    $("f-px-max").value = "";
    $("f-sz-min").value = "";
    $("f-sz-max").value = "";
    $("f-q").value = "";
    buildTabs();
    applyFilters();
  }

  function wire() {
    $("btn-apply").onclick = () => {
      state.page = 1;
      applyFilters();
    };
    $("btn-reset").onclick = resetFilters;
    $("btn-export").onclick = exportCsv;
    $("pg-prev").onclick = () => {
      if (state.page > 1) {
        state.page--;
        renderTable();
        syncHash();
      }
    };
    $("pg-next").onclick = () => {
      const totalPages = Math.ceil(state.filtered.length / state.pageSize);
      if (state.page < totalPages) {
        state.page++;
        renderTable();
        syncHash();
      }
    };
    $("page-size").onchange = () => {
      state.pageSize = Number($("page-size").value) || 100;
      state.page = 1;
      renderTable();
      syncHash();
    };
    let t = null;
    $("f-q").oninput = () => {
      clearTimeout(t);
      t = setTimeout(() => {
        state.page = 1;
        applyFilters();
      }, 200);
    };
    // Enter on number fields
    for (const id of [
      "f-series",
      "f-mp-min",
      "f-mp-max",
      "f-fps-min",
      "f-lr-min",
      "f-rw-min",
      "f-rw-max",
      "f-px-min",
      "f-px-max",
      "f-sz-min",
      "f-sz-max",
    ]) {
      $(id).addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          state.page = 1;
          applyFilters();
        }
      });
    }
    // brand multi-select
    $("f-brand-list").addEventListener("change", (e) => {
      const inp = e.target;
      if (!(inp instanceof HTMLInputElement) || inp.type !== "checkbox") return;
      const name = inp.value;
      if (inp.checked) state.selectedBrands.add(name);
      else state.selectedBrands.delete(name);
      $("brand-count").textContent = `已选 ${state.selectedBrands.size}`;
      $("brand-sel-hint").textContent =
        state.selectedBrands.size > 0
          ? `已选 ${state.selectedBrands.size} 个`
          : "可多选";
      state.page = 1;
      applyFilters();
    });
    let brandT = null;
    $("f-brand-q").oninput = () => {
      clearTimeout(brandT);
      brandT = setTimeout(() => {
        state.brandQuery = text($("f-brand-q").value);
        buildBrandChecklist();
      }, 120);
    };
    $("brand-all").onclick = () => {
      $("f-brand-list")
        .querySelectorAll('input[type="checkbox"]')
        .forEach((inp) => {
          state.selectedBrands.add(inp.value);
          inp.checked = true;
        });
      state.page = 1;
      applyFilters();
    };
    $("brand-none").onclick = () => {
      state.selectedBrands.clear();
      state.page = 1;
      applyFilters();
    };

    // interface multi-select
    $("f-iface-list").addEventListener("change", (e) => {
      const inp = e.target;
      if (!(inp instanceof HTMLInputElement) || inp.type !== "checkbox") return;
      if (inp.checked) state.selectedIfaces.add(inp.value);
      else state.selectedIfaces.delete(inp.value);
      $("iface-count").textContent = `已选 ${state.selectedIfaces.size}`;
      $("iface-sel-hint").textContent =
        state.selectedIfaces.size > 0
          ? `已选 ${state.selectedIfaces.size} 个`
          : "可多选";
      state.page = 1;
      applyFilters();
    });
    $("iface-all").onclick = () => {
      $("f-iface-list")
        .querySelectorAll('input[type="checkbox"]')
        .forEach((inp) => {
          state.selectedIfaces.add(inp.value);
          inp.checked = true;
        });
      state.page = 1;
      applyFilters();
    };
    $("iface-none").onclick = () => {
      state.selectedIfaces.clear();
      state.page = 1;
      applyFilters();
    };

    // lens mount multi-select
    if ($("f-mount-list")) {
      $("f-mount-list").addEventListener("change", (e) => {
        const inp = e.target;
        if (!(inp instanceof HTMLInputElement) || inp.type !== "checkbox") return;
        if (inp.checked) state.selectedMounts.add(inp.value);
        else state.selectedMounts.delete(inp.value);
        $("mount-count").textContent = `已选 ${state.selectedMounts.size}`;
        $("mount-sel-hint").textContent =
          state.selectedMounts.size > 0
            ? `已选 ${state.selectedMounts.size} 个`
            : "可多选";
        state.page = 1;
        applyFilters();
      });
      $("mount-all").onclick = () => {
        $("f-mount-list")
          .querySelectorAll('input[type="checkbox"]')
          .forEach((inp) => {
            state.selectedMounts.add(inp.value);
            inp.checked = true;
          });
        state.page = 1;
        applyFilters();
      };
      $("mount-none").onclick = () => {
        state.selectedMounts.clear();
        state.page = 1;
        applyFilters();
      };
    }

    // chip: vendor first → then model multi-select
    $("f-chip-vendor").onchange = () => {
      const v = $("f-chip-vendor").value;
      if (v !== state.chipVendor) {
        state.selectedChips.clear();
        state.chipQuery = "";
        $("f-chip-q").value = "";
      }
      state.chipVendor = v;
      buildChipModelChecklist();
      state.page = 1;
      applyFilters();
    };
    $("f-chip-list").addEventListener("change", (e) => {
      const inp = e.target;
      if (!(inp instanceof HTMLInputElement) || inp.type !== "checkbox") return;
      if (inp.checked) state.selectedChips.add(inp.value);
      else state.selectedChips.delete(inp.value);
      $("chip-count").textContent = `已选 ${state.selectedChips.size}`;
      $("chip-sel-hint").textContent =
        state.selectedChips.size > 0
          ? `已选 ${state.selectedChips.size} 个`
          : "可多选";
      state.page = 1;
      applyFilters();
    });
    let chipT = null;
    $("f-chip-q").oninput = () => {
      clearTimeout(chipT);
      chipT = setTimeout(() => {
        state.chipQuery = text($("f-chip-q").value);
        buildChipModelChecklist();
      }, 120);
    };
    $("chip-all").onclick = () => {
      if (!state.chipVendor) return;
      $("f-chip-list")
        .querySelectorAll('input[type="checkbox"]')
        .forEach((inp) => {
          state.selectedChips.add(inp.value);
          inp.checked = true;
        });
      state.page = 1;
      applyFilters();
    };
    $("chip-none").onclick = () => {
      state.selectedChips.clear();
      state.page = 1;
      applyFilters();
    };
    $("f-has-chip").onchange = () => {
      state.page = 1;
      applyFilters();
    };
    $("d-close").onclick = closeDrawer;
    $("drawer-backdrop").onclick = closeDrawer;
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeDrawer();
    });
    // restore filters when user navigates history / edits hash
    window.addEventListener("hashchange", () => {
      if (!state.all.length) return;
      state._hashSilent = true;
      applyHashToControls();
      buildTabs();
      buildFilterOptions();
      applyFilters({ keepPage: true });
      state._hashSilent = false;
      syncHash();
    });
  }

  async function load() {
    wire();
    const wrap = $("table-wrap");
    try {
      const res = await fetch("/data/ALL_cameras_list.json");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (!Array.isArray(data)) throw new Error("数据格式不是数组");
      state.all = data;
      $("meta-line").textContent = `${data.length.toLocaleString()} 款机型`;
      const counts = {};
      for (const r of data) {
        const k = r.class_primary || "?";
        counts[k] = (counts[k] || 0) + 1;
      }
      $("stat-pills").innerHTML = CLASS_ORDER.filter((k) => counts[k])
        .map(
          (k) =>
            `<span class="pill">${CLASS_ZH[k]}<strong>${counts[k]}</strong></span>`
        )
        .join("");
      // B1: restore filters from URL hash before first apply
      state._hashSilent = true;
      const hadHash = applyHashToControls();
      buildTabs();
      buildFilterOptions();
      applyFilters({ keepPage: hadHash });
      state._hashSilent = false;
      syncHash();
    } catch (e) {
      wrap.innerHTML = `<div class="error">加载失败：${escapeHtml(e.message)}<br/><br/>
        请在项目根目录运行：<br/><code class="mono">python serve_ui.py</code><br/>
        然后打开 <code class="mono">http://127.0.0.1:8877</code></div>`;
      $("meta-line").textContent = "加载失败";
    }
  }

  load();
})();
