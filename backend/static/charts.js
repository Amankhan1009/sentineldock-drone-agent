/**
 * Lightweight pure-SVG chart helpers for the Experiments & Scale dashboard tab.
 */

export function renderAblationChart(variants) {
  if (!variants || !variants.length) return "";
  const metrics = [
    { key: "precision", label: "Precision" },
    { key: "recall", label: "Recall" },
    { key: "f1", label: "F1 Score" },
  ];
  const colors = ["#64748b", "#f59e0b", "#22c55e"];
  const width = 620;
  const height = 248;
  const padL = 44;
  const padT = 46;
  const padB = 40;
  const plotW = width - padL - 20;
  const plotH = height - padT - padB;
  const groupW = plotW / metrics.length;
  const barW = 36;

  const gridLines = [0, 0.25, 0.5, 0.75, 1.0]
    .map((v) => {
      const y = padT + plotH * (1 - v);
      return `
        <line x1="${padL}" y1="${y}" x2="${width - 16}" y2="${y}" stroke="#1d2b42" stroke-dasharray="3,3"/>
        <text x="${padL - 8}" y="${y + 4}" text-anchor="end" fill="#8ea3c1" font-size="10" font-family="ui-monospace, monospace">${Math.round(v * 100)}%</text>`;
    })
    .join("");

  const bars = metrics
    .map((m, gi) => {
      const gx = padL + gi * groupW + groupW / 2 - (variants.length * (barW + 8)) / 2;
      const gBars = variants
        .map((v, vi) => {
          const val = Number(v[m.key] || 0);
          const bh = Math.max(2, val * plotH);
          const x = gx + vi * (barW + 8);
          const y = padT + plotH - bh;
          return `
            <rect x="${x}" y="${y}" width="${barW}" height="${bh}" rx="4" fill="${colors[vi]}" opacity="0.9"/>
            <text x="${x + barW / 2}" y="${y - 6}" text-anchor="middle" fill="#e6edf7" font-size="10" font-family="ui-monospace, monospace">${(val * 100).toFixed(0)}%</text>`;
        })
        .join("");
      return `
        ${gBars}
        <text x="${padL + gi * groupW + groupW / 2}" y="${height - 14}" text-anchor="middle" fill="#cbd5e1" font-size="11.5" font-weight="600">${m.label}</text>`;
    })
    .join("");

  const legend = variants
    .map((v, i) => {
      const short = i === 0 ? "A: Keyword" : i === 1 ? "B: Geofence" : "C: SentinelDock";
      return `<g transform="translate(${padL + i * 165}, 10)">
        <rect width="10" height="10" rx="2" fill="${colors[i]}"/>
        <text x="15" y="9" fill="#cbd5e1" font-size="10.5">${short}</text>
      </g>`;
    })
    .join("");

  return `<svg viewBox="0 0 ${width} ${height}" style="width:100%;height:auto;display:block;">
    ${legend}${gridLines}${bars}
  </svg>`;
}

export function renderFpComparisonChart(variants) {
  if (!variants || !variants.length) return "";
  const width = 460;
  const height = 248;
  const padL = 44;
  const padT = 46;
  const padB = 50;
  const plotW = width - padL - 20;
  const plotH = height - padT - padB;
  const maxFp = Math.max(5, ...variants.map((v) => v.fp || 0));
  const colors = ["#ef4444", "#f59e0b", "#22c55e"];
  const labels = ["Baseline A\nKeyword", "Baseline B\nGeofence", "Proposed C\nSentinelDock"];

  const gridLines = [0, 0.5, 1.0]
    .map((t) => {
      const val = Math.round(maxFp * t);
      const y = padT + plotH * (1 - t);
      return `<line x1="${padL}" y1="${y}" x2="${width - 16}" y2="${y}" stroke="#1d2b42" stroke-dasharray="3,3"/>
        <text x="${padL - 8}" y="${y + 4}" text-anchor="end" fill="#8ea3c1" font-size="10" font-family="ui-monospace, monospace">${val}</text>`;
    })
    .join("");

  const bars = variants
    .map((v, i) => {
      const slot = plotW / variants.length;
      const bw = 62;
      const x = padL + i * slot + slot / 2 - bw / 2;
      const bh = Math.max(4, (v.fp / maxFp) * plotH);
      const y = padT + plotH - bh;
      const lines = labels[i].split("\n");
      return `
        <rect x="${x}" y="${y}" width="${bw}" height="${bh}" rx="5" fill="${colors[i]}" opacity="0.88"/>
        <text x="${x + bw / 2}" y="${y - 7}" text-anchor="middle" fill="#e6edf7" font-size="12" font-weight="700" font-family="ui-monospace, monospace">${v.fp} FP</text>
        <text x="${x + bw / 2}" y="${height - 26}" text-anchor="middle" fill="#cbd5e1" font-size="10.5">${lines[0]}</text>
        <text x="${x + bw / 2}" y="${height - 11}" text-anchor="middle" fill="#8ea3c1" font-size="10">${lines[1]}</text>`;
    })
    .join("");

  return `<svg viewBox="0 0 ${width} ${height}" style="width:100%;height:auto;display:block;">
    <text x="${padL}" y="16" fill="#cbd5e1" font-size="10.5" font-weight="600">False Positive Frames (Lower is Better)</text>
    ${gridLines}${bars}
  </svg>`;
}
