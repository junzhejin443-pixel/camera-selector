/* Camera comparison page */
(function () {
  "use strict";

  const MAX_CAND = 5;
  const COMPARE_FIELDS = [
    { key: "brand", label: "品牌", type: "text" },
    { key: "model", label: "型号", type: "text" },
    { key: "series", label: "系列", type: "text" },
    { key: "class_primary_zh", label: "大类", type: "text" },
    { key: "scan_type", label: "扫描类型", type: "text" },
    { key: "sensor", label: "芯片/传感器", type: "text" },
    { key: "res", label: "分辨率", type: "text" },
    { key: "res_w", label: "水平像素", type: "num" },
    { key: "res_h", label: "垂直像素", type: "num" },
    { key: "mp", label: "像素数 MP", type: "num", higher: "better" },
    { key: "pixel_um", label: "像元 µm", type: "num", higher: "context" },
    { key: "fps", label: "帧率 fps", type: "num", higher: "better" },
    { key: "line_rate_khz", label: "行频 kHz", type: "num", higher: "better" },
    { key: "interface", label: "接口", type: "text" },
    { key: "color", label: "颜色/波段", type: "text" },
    { key: "wavelength", label: "波长", type: "text" },
    { key: "shutter", label: "快门", type: "text" },
    { key: "url", label: "产品页", type: "url" },
  ];

  const state = {
    all: [],
    base: null,
    /** @type {Map<string, object>} id -> row for candidates from search */
    found: new Map(),
    /** @type {Set<string>} selected candidate ids for compare */
    selected: new Set(),
    /** @type {object[]} last matrix columns [base, ...cands] */
    columns: [],
  };

  const $ = (id) => document.getElementById(id);

  function text(v) {
    return v == null ? "" : String(v).trim();
  }
  function num(v) {
    if (v === null || v === undefined || v === "") return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  }
  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function rowId(r) {
    return `${r.brand_key || ""}||${r.model || ""}||${r.source_file || ""}`;
  }
  // chipKey from js/shared.js
  function chipKey(sensor) {
    if (window.CameraChip) return CameraChip.chipKey(sensor);
    const s = text(sensor).toUpperCase();
    return s || "";
  }

  function toast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => {
      el.hidden = true;
    }, 2200);
  }

  function renderBase() {
    const box = $("base-card");
    const b = state.base;
    if (!b) {
      box.className = "base-empty";
      box.textContent = "尚未选择基准机型";
      $("btn-find").disabled = true;
      return;
    }
    box.className = "base-picked";
    box.innerHTML = `
      <div class="tag">基准 BASE</div>
      <div class="model">${escapeHtml(b.model || "—")}</div>
      <div class="meta">
        <span>品牌 <b>${escapeHtml(b.brand || b.brand_key || "—")}</b></span>
        <span>芯片 <b>${escapeHtml(b.sensor || "—")}</b></span>
        <span>分辨率 <b>${escapeHtml(b.res || "—")}</b></span>
        <span>接口 <b>${escapeHtml(b.interface || "—")}</b></span>
        <span>大类 <b>${escapeHtml(b.class_primary_zh || b.class_primary || "—")}</b></span>
      </div>`;
    $("btn-find").disabled = false;
  }

  function searchBase(q) {
    q = text(q).toLowerCase();
    const box = $("base-suggest");
    if (q.length < 1) {
      box.hidden = true;
      box.innerHTML = "";
      return;
    }
    const hits = [];
    for (const r of state.all) {
      const blob = [r.model, r.brand, r.brand_key, r.series, r.sensor]
        .map(text)
        .join(" ")
        .toLowerCase();
      if (!blob.includes(q)) continue;
      hits.push(r);
      if (hits.length >= 30) break;
    }
    if (!hits.length) {
      box.hidden = false;
      box.innerHTML = `<div class="suggest-item" style="cursor:default;color:var(--muted)">无匹配机型</div>`;
      return;
    }
    box.hidden = false;
    box.innerHTML = hits
      .map((r) => {
        const id = rowId(r);
        return `<button type="button" class="suggest-item" data-id="${escapeHtml(id)}">
          <div class="m">${escapeHtml(r.model || "")}</div>
          <div class="meta">${escapeHtml(r.brand || "")} · ${escapeHtml(r.res || "—")} · ${escapeHtml(r.sensor || "无芯片")} · ${escapeHtml(r.interface || "—")}</div>
        </button>`;
      })
      .join("");
    // stash for click
    searchBase._map = new Map(hits.map((r) => [rowId(r), r]));
  }

  function pickBase(r) {
    state.base = r;
    state.found.clear();
    state.selected.clear();
    state.columns = [];
    $("base-q").value = r.model || "";
    $("base-suggest").hidden = true;
    renderBase();
    renderCands();
    $("cmp-result").hidden = true;
    $("cmp-placeholder").hidden = false;
    $("cmp-n").textContent = "1";
  }

  function scoreCandidate(base, r, opts) {
    if (rowId(r) === rowId(base)) return null;
    let score = 0;
    const reasons = [];
    const bChip = chipKey(base.sensor);
    const rChip = chipKey(r.sensor);

    if (opts.chip) {
      if (!bChip || !rChip) return null;
      if (bChip !== rChip && !rChip.startsWith(bChip) && !bChip.startsWith(rChip)) return null;
      score += 50;
      reasons.push("同芯片");
    }
    if (opts.brand) {
      if ((base.brand || base.brand_key) !== (r.brand || r.brand_key)) return null;
      score += 20;
      reasons.push("同品牌");
    }
    if (opts.iface) {
      if (!base.interface || base.interface !== r.interface) return null;
      score += 10;
      reasons.push("同接口");
    }
    if (opts.classKeep) {
      if (base.class_primary && r.class_primary && base.class_primary !== r.class_primary)
        return null;
      score += 5;
    }
    if (opts.res) {
      const bw = num(base.res_w);
      const bh = num(base.res_h);
      const rw = num(r.res_w);
      const rh = num(r.res_h);
      if (bw == null || rw == null) return null;
      const tol = opts.tol;
      const okW = Math.abs(rw - bw) / bw <= tol;
      // for line-scan, height often 1 — only compare width
      let okH = true;
      if (bh != null && rh != null && bh > 2 && rh > 2) {
        okH = Math.abs(rh - bh) / bh <= tol;
      }
      if (!okW || !okH) return null;
      const dist = Math.abs(rw - bw) / bw + (bh && rh && bh > 2 ? Math.abs(rh - bh) / bh : 0);
      score += Math.max(0, 30 - dist * 40);
      reasons.push("分辨率接近");
    }

    // need at least one positive criterion matched if any required
    if (!opts.chip && !opts.res && !opts.brand && !opts.iface) {
      // soft similarity fallback
      if (bChip && rChip && (bChip === rChip || rChip.startsWith(bChip))) {
        score += 40;
        reasons.push("同芯片");
      }
      const bw = num(base.res_w);
      const rw = num(r.res_w);
      if (bw && rw && Math.abs(rw - bw) / bw <= 0.2) {
        score += 20;
        reasons.push("分辨率接近");
      }
      if (score < 20) return null;
    }

    if (score <= 0) return null;
    return { score, reasons, row: r };
  }

  function findSimilar() {
    const base = state.base;
    if (!base) return;
    const opts = {
      chip: $("c-chip").checked,
      res: $("c-res").checked,
      brand: $("c-brand").checked,
      iface: $("c-iface").checked,
      classKeep: $("c-class").checked,
      tol: num($("c-res-tol").value) || 0.2,
    };
    if (!opts.chip && !opts.res && !opts.brand && !opts.iface) {
      toast("请至少勾选一种匹配条件");
      return;
    }
    const limit = Number($("c-limit").value) || 20;
    const scored = [];
    for (const r of state.all) {
      const s = scoreCandidate(base, r, opts);
      if (s) scored.push(s);
    }
    scored.sort((a, b) => b.score - a.score || text(a.row.model).localeCompare(text(b.row.model)));
    state.found.clear();
    state.selected.clear();
    for (const s of scored.slice(0, limit)) {
      const id = rowId(s.row);
      state.found.set(id, { ...s.row, _score: s.score, _reasons: s.reasons });
    }
    renderCands();
    toast(state.found.size ? `找到 ${state.found.size} 款相近机型` : "未找到符合条件的机型，请放宽条件");
  }

  function renderCands() {
    const box = $("cand-list");
    if (!state.found.size) {
      box.innerHTML =
        '<div class="empty-hint">选定基准并点击「查找相似机型」后，在此勾选要对比的机型</div>';
      $("btn-run").disabled = true;
      $("cmp-n").textContent = state.base ? "1" : "0";
      return;
    }
    const items = [...state.found.entries()];
    box.innerHTML = items
      .map(([id, r]) => {
        const checked = state.selected.has(id) ? "checked" : "";
        const why = (r._reasons || []).join(" · ");
        return `<label class="cand-item">
          <input type="checkbox" value="${escapeHtml(id)}" ${checked} ${
          !state.selected.has(id) && state.selected.size >= MAX_CAND ? "disabled" : ""
        } />
          <div>
            <div class="m">${escapeHtml(r.model || "")}</div>
            <div class="s">${escapeHtml(r.brand || "")} · ${escapeHtml(r.res || "—")} · ${escapeHtml(r.sensor || "—")} · ${escapeHtml(r.interface || "—")}</div>
            <div class="why">${escapeHtml(why)}</div>
          </div>
          <div class="score">匹配 ${Math.round(r._score || 0)}</div>
        </label>`;
      })
      .join("");
    $("btn-run").disabled = state.selected.size === 0;
    $("cmp-n").textContent = String(1 + state.selected.size);
    $("cand-hint").textContent = `已选 ${state.selected.size}/${MAX_CAND}`;
  }

  function valEqual(a, b) {
    if (a == null && b == null) return true;
    if (a == null || b == null) return false;
    if (typeof a === "number" && typeof b === "number") {
      return Math.abs(a - b) < 1e-9;
    }
    return String(a).trim() === String(b).trim();
  }

  function cellClass(baseVal, val, field) {
    if (valEqual(baseVal, val)) return "same";
    const bn = num(baseVal);
    const vn = num(val);
    if (field.type === "num" && bn != null && vn != null && field.higher === "better") {
      return vn > bn ? "up" : vn < bn ? "down" : "same";
    }
    if (field.type === "num" && bn != null && vn != null) {
      return vn > bn ? "up" : vn < bn ? "down" : "diff";
    }
    return "diff";
  }

  function formatVal(v, field) {
    if (v == null || v === "") return "—";
    if (field.type === "url") {
      return `<a href="${escapeHtml(String(v))}" target="_blank" rel="noopener">链接</a>`;
    }
    if (typeof v === "number") return String(v);
    return escapeHtml(String(v));
  }

  function deltaText(baseVal, val, field) {
    const bn = num(baseVal);
    const vn = num(val);
    if (bn == null || vn == null || field.type !== "num") return "";
    if (Math.abs(vn - bn) < 1e-9) return "";
    const d = vn - bn;
    const pct = bn !== 0 ? ((d / bn) * 100).toFixed(1) : "—";
    const sign = d > 0 ? "+" : "";
    return `${sign}${d.toPrecision(4)} (${sign}${pct}%)`;
  }

  function buildMatrix() {
    const base = state.base;
    if (!base || !state.selected.size) {
      toast("请至少勾选一款候选机型");
      return;
    }
    const cols = [base];
    for (const id of state.selected) {
      const r = state.found.get(id);
      if (r) cols.push(r);
    }
    state.columns = cols;
    renderMatrix();
    $("cmp-placeholder").hidden = true;
    $("cmp-result").hidden = false;
    $("cmp-title").textContent = `对比 ${cols.length} 款机型`;
    $("cmp-sub").textContent = `基准：${base.model || ""}`;
  }

  function renderMatrix() {
    const cols = state.columns;
    if (!cols.length) return;
    const onlyDiff = $("only-diff").checked;
    const base = cols[0];

    let html = "<thead><tr><th>参数</th>";
    cols.forEach((c, i) => {
      const cls = i === 0 ? "col-base" : "";
      html += `<th class="${cls}">${i === 0 ? "基准" : "对比 " + i}
        <span class="sub">${escapeHtml(c.model || "")}</span>
        <span class="sub">${escapeHtml(c.brand || "")}</span>
      </th>`;
    });
    html += "</tr></thead><tbody>";

    for (const field of COMPARE_FIELDS) {
      const vals = cols.map((c) => c[field.key]);
      const allSame = vals.every((v) => valEqual(v, vals[0]));
      if (onlyDiff && allSame) continue;

      html += `<tr><td class="param">${escapeHtml(field.label)}</td>`;
      vals.forEach((v, i) => {
        if (i === 0) {
          html += `<td class="base-col mono">${formatVal(v, field)}</td>`;
        } else {
          const cls = cellClass(vals[0], v, field);
          const delta = deltaText(vals[0], v, field);
          html += `<td class="${cls} mono">${formatVal(v, field)}${
            delta ? `<span class="delta">${escapeHtml(delta)}</span>` : ""
          }</td>`;
        }
      });
      html += "</tr>";
    }
    html += "</tbody>";
    $("diff-table").innerHTML = html;
  }

  function exportCsv() {
    const cols = state.columns;
    if (!cols.length) return;
    const onlyDiff = $("only-diff").checked;
    const headers = ["参数", ...cols.map((c, i) => (i === 0 ? `基准:${c.model}` : c.model))];
    const lines = [headers.map(csvEsc).join(",")];
    for (const field of COMPARE_FIELDS) {
      const vals = cols.map((c) => c[field.key]);
      const allSame = vals.every((v) => valEqual(v, vals[0]));
      if (onlyDiff && allSame) continue;
      lines.push([field.label, ...vals.map((v) => (v == null ? "" : v))].map(csvEsc).join(","));
    }
    const blob = new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `camera_compare_${cols.length}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  }
  function csvEsc(v) {
    const s = v == null ? "" : String(v);
    if (/[",\n]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
    return s;
  }

  function wire() {
    let t = null;
    $("base-q").oninput = () => {
      clearTimeout(t);
      t = setTimeout(() => searchBase($("base-q").value), 180);
    };
    $("base-suggest").onclick = (e) => {
      const btn = e.target.closest(".suggest-item[data-id]");
      if (!btn || !searchBase._map) return;
      const r = searchBase._map.get(btn.dataset.id);
      if (r) pickBase(r);
    };
    document.addEventListener("click", (e) => {
      if (!e.target.closest("#base-q") && !e.target.closest("#base-suggest")) {
        $("base-suggest").hidden = true;
      }
    });

    $("btn-find").onclick = findSimilar;
    $("cand-list").addEventListener("change", (e) => {
      const inp = e.target;
      if (!(inp instanceof HTMLInputElement) || inp.type !== "checkbox") return;
      if (inp.checked) {
        if (state.selected.size >= MAX_CAND) {
          inp.checked = false;
          toast(`最多选择 ${MAX_CAND} 款对比`);
          return;
        }
        state.selected.add(inp.value);
      } else {
        state.selected.delete(inp.value);
      }
      renderCands();
    });
    $("btn-run").onclick = buildMatrix;
    $("btn-clear").onclick = () => {
      state.selected.clear();
      renderCands();
    };
    $("only-diff").onchange = () => {
      if (state.columns.length) renderMatrix();
    };
    $("btn-export-cmp").onclick = exportCsv;
  }

  async function load() {
    wire();
    try {
      const res = await fetch("/data/ALL_cameras_list.json", { cache: "no-store" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      state.all = await res.json();
      // deep-link: ?model=
      const params = new URLSearchParams(location.search);
      const m = params.get("model");
      if (m) {
        const hit = state.all.find(
          (r) => text(r.model).toLowerCase() === m.toLowerCase()
        ) || state.all.find((r) => text(r.model).toLowerCase().includes(m.toLowerCase()));
        if (hit) pickBase(hit);
      }
    } catch (e) {
      $("base-card").innerHTML = `<div class="base-empty" style="color:var(--danger)">
        数据加载失败：${escapeHtml(e.message)}<br/>请运行 python serve_ui.py
      </div>`;
    }
  }

  load();
})();
