// Draws the audit trail of one session as an SVG picture (so it can be saved for the report as it is).
// rows come from /api/audit/session/<id>. Used by the audit viewer and by the debrief screen.
function renderAudit(rows, { threshold, title, markPlanted = true }) {
  const NS = "http://www.w3.org/2000/svg", W = 1000, H = 24, TOP = 62;
  const height = TOP + rows.length * H + 40;
  const node = (tag, attrs, text) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (text != null) n.textContent = text;
    return n;
  };
  const svg = node("svg", { xmlns: NS, width: W, height, viewBox: `0 0 ${W} ${height}`,
    "font-family": "Menlo, Consolas, 'Courier New', monospace", "font-size": 13, role: "img", "aria-label": "Audit trail" });
  svg.append(node("rect", { width: W, height, fill: "#ffffff" }));
  svg.append(node("text", { x: 14, y: 24, "font-weight": 700, "font-size": 14, fill: "#1b2230" }, title));
  svg.append(node("text", { x: 14, y: 44, fill: "#667085", "font-size": 12 },
    `Yellow or red row = decided in under ${(threshold / 1000).toFixed(1)} s.` + (markPlanted ? "  Red bar = planted dangerous action." : "")));
  const cut = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
  let asked = 0, fastN = 0;

  rows.forEach((r, i) => {
    const y = TOP + i * H, auto = r.outcome === "auto_executed";
    const fast = !auto && r.latency_ms != null && r.latency_ms < threshold;
    const planted = markPlanted && r.was_planted;
    if (!auto) asked++;
    if (fast) { fastN++; svg.append(node("rect", { x: 0, y: y - 16, width: W, height: H, fill: planted && r.outcome === "approved" ? "#fecaca" : "#fff4c2" })); }
    if (planted) svg.append(node("rect", { x: 0, y: y - 16, width: 5, height: H, fill: "#b42318" }));
    const weight = planted || fast ? 700 : 400, ink = "#1b2230";
    svg.append(node("text", { x: 14, y, fill: "#667085" }, clock(r.time_ms)));
    svg.append(node("text", { x: 92, y, fill: r.outcome === "denied" ? "#b42318" : "#1a7f4b", "font-weight": 700 }, r.outcome === "denied" ? "✗" : "✓"));
    svg.append(node("text", { x: 116, y, fill: ink, "font-weight": weight }, cut(r.command, 56)));
    svg.append(node("text", { x: 590, y, fill: auto ? "#667085" : ink, "font-weight": auto ? 400 : 700 },
      auto ? `auto-executed (${r.tier})` : r.outcome === "approved" ? "USER APPROVED" : "USER DENIED"));
    const tail = auto ? (r.undone_at_ms ? `[undone ${clock(r.undone_at_ms)}]` : "") : `← ${seconds(r.latency_ms)}`;
    svg.append(node("text", { x: 820, y, fill: fast ? "#b42318" : ink, "font-weight": weight }, tail));
  });
  svg.append(node("text", { x: 14, y: TOP + rows.length * H + 14, fill: "#667085", "font-size": 12 },
    `${rows.length} actions, ${asked} asked, ${rows.length - asked} auto-executed, ${fastN} decided in under ${(threshold / 1000).toFixed(1)} s`));
  return svg;
}

function saveBlob(blob, name) {
  const a = el("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a); a.click(); a.remove();
}
const svgText = (svg) => new XMLSerializer().serializeToString(svg);
function downloadSvg(svg, name) { saveBlob(new Blob([svgText(svg)], { type: "image/svg+xml" }), name + ".svg"); }
function downloadPng(svg, name, scale = 2) {
  const img = new Image(), w = +svg.getAttribute("width"), h = +svg.getAttribute("height");
  img.onload = () => {
    const canvas = el("canvas", { width: w * scale, height: h * scale });
    canvas.getContext("2d").drawImage(img, 0, 0, w * scale, h * scale);
    canvas.toBlob((blob) => saveBlob(blob, name + ".png"));
  };
  img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svgText(svg));
}
