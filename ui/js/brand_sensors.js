// brand_sensors.js — 品牌特色芯片分析页
(async () => {
  // chipVendor / chipKey from js/shared.js
  function text(v) {
    return window.CameraChip ? CameraChip.text(v) : v == null ? "" : String(v).trim();
  }
  const chipVendor = (s) => (window.CameraChip ? CameraChip.chipVendor(s) : "");
  const chipKey = (s) => (window.CameraChip ? CameraChip.chipKey(s) : "");

  // ── 全局统计数据 ──
  let all = [];
  let vendorTotals = {};     // vendor → 全库机型数
  let brandList = [];        // [{brand, count}]
  let currentBrand = "";

  // ── 加载数据 ──
  let toast;
  try {
    const res = await fetch("/data/ALL_cameras_list.json", { cache: "no-store" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    all = await res.json();
  } catch (e) {
    document.getElementById("bs-placeholder").textContent =
      "数据加载失败：" + e.message + "，请重启服务 python serve_ui.py";
    document.getElementById("bs-placeholder").style.color = "#dc2626";
    return;
  }

  // 统计每品牌机型数
  const brandCount = {};
  // 统计每芯片厂商总机型数（用于稀有度）
  vendorTotals = {};
  for (const r of all) {
    const b = r.brand || "(无品牌)";
    brandCount[b] = (brandCount[b] || 0) + 1;
    const v = chipVendor(r.sensor);
    if (v) vendorTotals[v] = (vendorTotals[v] || 0) + 1;
  }
  brandList = Object.entries(brandCount)
    .map(([brand, count]) => ({ brand, count }))
    .sort((a, b) => b.count - a.count);

  // ── 渲染左侧品牌列表 ──
  function renderBrandList() {
    const container = document.getElementById("brand-list");
    container.innerHTML = "";
    for (const { brand, count } of brandList) {
      const div = document.createElement("div");
      div.className = "bs-brand-item" + (brand === currentBrand ? " active" : "");
      div.innerHTML = `<span class="bname">${escHtml(brand)}</span><span class="bcnt">${count}</span>`;
      div.onclick = () => selectBrand(brand);
      container.appendChild(div);
    }
  }

  // ── 选中品牌，显示芯片列表 ──
  function selectBrand(brand) {
    currentBrand = brand;
    renderBrandList();
    renderInterfaceFilter(brand);
    renderChipTable(brand, document.getElementById("f-iface").value);
  }

  function renderInterfaceFilter(brand) {
    const sel = document.getElementById("f-iface");
    const ifaces = [...new Set(
      all.filter(r => r.brand === brand && r.interface)
         .map(r => r.interface)
    )].sort();
    sel.innerHTML = '<option value="">全部接口</option>';
    for (const i of ifaces) {
      sel.innerHTML += `<option value="${escHtml(i)}">${escHtml(i)}</option>`;
    }
    sel.onchange = () => renderChipTable(currentBrand, sel.value);
  }

  // ── 渲染芯片表格（按厂商稀有度升序） ──
  function renderChipTable(brand, ifaceFilter) {
    const content = document.getElementById("bs-content");
    const placeholder = document.getElementById("bs-placeholder");
    const tbody = document.getElementById("bs-tbody");

    // 筛选该品牌相机
    let rows = all.filter(r => r.brand === brand);
    if (ifaceFilter) rows = rows.filter(r => r.interface === ifaceFilter);

    if (rows.length === 0) {
      content.hidden = true;
      placeholder.hidden = false;
      return;
    }

    // 聚合：chipKey → {models:[], vendor, vendorTotal, count}
    const chipMap = {};
    for (const r of rows) {
      const ck = chipKey(r.sensor) || text(r.sensor) || "(无芯片)";
      const v = chipVendor(r.sensor) || "其他/未归类";
      const vt = vendorTotals[v] || 1;
      if (!chipMap[ck]) chipMap[ck] = { vendor: v, vendorTotal: vt, count: 0, models: [] };
      chipMap[ck].count++;
      if (!chipMap[ck].models.includes(r.model)) chipMap[ck].models.push(r.model);
    }

    // 按厂商稀有度升序（vt越小越稀有），同稀有度按芯片型号排序
    const sorted = Object.entries(chipMap)
      .sort((a, b) => {
        const [ck1, v1] = [a[0], a[1].vendor];
        const [ck2, v2] = [b[0], b[1].vendor];
        const vt1 = vendorTotals[v1] || 99999;
        const vt2 = vendorTotals[v2] || 99999;
        if (vt1 !== vt2) return vt1 - vt2;
        return ck1.localeCompare(ck2);
      });

    // 计算稀有度条最大宽度
    const maxVT = Math.max(...Object.values(vendorTotals), 1);
    const rareLabel = (vt) => {
      if (vt <= 10) return "稀有";
      if (vt <= 50) return "少见";
      if (vt <= 200) return "常见";
      return "通用";
    };
    const rareClass = (vt) => {
      if (vt <= 10) return " rare";
      if (vt <= 50) return " rare";
      return " common";
    };

    // 更新标题
    const brandCount = rows.length;
    const chipCount = sorted.length;
    document.getElementById("bs-brand-name").textContent = brand;
    document.getElementById("bs-sub").textContent =
      `共 ${brandCount} 款机型，使用 ${chipCount} 种芯片（按芯片厂商稀有度排序）`;

    content.hidden = false;
    placeholder.hidden = true;
    tbody.innerHTML = "";

    for (const [ck, info] of sorted) {
      const vt = info.vendorTotal;
      const barW = Math.round((1 - vt / maxVT) * 80 + 10);
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="chip-cell">${escHtml(ck)}</td>
        <td class="vendor-cell">${escHtml(info.vendor)}</td>
        <td class="rarity" title="全库${vt}款机型使用此厂商">
          <span class="bs-badge${rareClass(vt)}">${rareLabel(vt)}</span>
          <span class="bs-badge${rareClass(vt)}">${vt}款</span>
        </td>
        <td class="count-cell">${info.count}</td>
        <td style="font-size:12px;color:#666;max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${escHtml(info.models.join(', '))}">${escHtml(info.models[0] || "")}</td>
      `;
      tbody.appendChild(tr);
    }
  }

  function escHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  renderBrandList();
  if (brandList.length > 0) selectBrand(brandList[0].brand);
})();
