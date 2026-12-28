// The price chart of a question: only its form, without a name, a price or a date.
// The drawing is done by TradingView Lightweight Charts.

import { make } from "./page.js";

const NAMES = ["3 months ago", "1 month ago", "Today"];
const DAY = 86_400; // The chart needs a time for every point. These are no real days.
const way = (from, to) => (to > from ? "went up" : to < from ? "went down" : "stayed the same");

/** The same three dots in words, for a player who does not see the chart. */
const spoken = ([first, second, third]) =>
  `A price chart without a name. From 3 months ago to 1 month ago the price ${way(first, second)}. From 1 month ago to today it ${way(second, third)}.`;

export function formChart({ line, marks }) {
  const dots = marks.map(() => make("i", { class: "mark" }));
  const labels = NAMES.map((name) => make("span", { class: "chart-label" }, name));
  const box = make("div", { class: "form", role: "img", "aria-label": spoken(marks.map((at) => line[at])) });

  /** Beside each other, also on a small phone: the middle one makes room for the last one. */
  function place(chart, series) {
    const width = box.clientWidth;
    let end = width - 6;
    for (const at of [2, 1, 0]) {
      const x = chart.timeScale().timeToCoordinate(marks[at] * DAY), y = series.priceToCoordinate(line[marks[at]]);
      if (x === null || y === null) return;
      dots[at].style.left = `${Math.max(9, Math.min(width - 9, x))}px`;
      dots[at].style.top = `${y}px`;
      const wide = labels[at].offsetWidth;
      const left = Math.max(6, Math.min(end - wide, x - wide / 2));
      labels[at].style.left = `${left}px`;
      end = left - 8;
    }
  }

  function draw() {
    const { createChart, AreaSeries } = window.LightweightCharts;
    const chart = createChart(box, {
      width: box.clientWidth, height: box.clientHeight, handleScroll: false, handleScale: false,
      layout: { background: { color: "transparent" }, attributionLogo: false },
      grid: { vertLines: { visible: false }, horzLines: { color: "#1e2a4588" } },
      rightPriceScale: { visible: false, scaleMargins: { top: 0.1, bottom: 0.24 } },
      timeScale: { visible: false, fixLeftEdge: true, fixRightEdge: true },
      crosshair: { mode: 2, vertLine: { visible: false, labelVisible: false }, horzLine: { visible: false, labelVisible: false } },
    });
    const series = chart.addSeries(AreaSeries, {
      lineWidth: 2.5, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
      lineColor: "#6b93f7", topColor: "#6b93f766", bottomColor: "#6b93f700",
    });
    series.setData(line.map((value, at) => ({ time: at * DAY, value })));
    box.append(...dots, ...labels);
    /** First the line, then the dots on it. */
    function fit() {
      chart.resize(box.clientWidth, box.clientHeight, true);
      chart.timeScale().fitContent();
      requestAnimationFrame(() => box.isConnected && place(chart, series));
    }
    return { fit, remove: () => chart.remove() };
  }

  // It can only draw on the page. A new screen takes the box away, so the chart goes too.
  let chart = null;
  const waiting = new ResizeObserver(() => {
    if (box.isConnected) (chart ??= draw()).fit();
    else if (chart !== null) { chart.remove(); waiting.disconnect(); }
  });
  waiting.observe(box);
  return make("div", { class: "form-box" }, box,
    make("p", { class: "quiet made-by" }, "Chart by ", make("a", { href: "https://www.tradingview.com/", target: "_blank", rel: "noopener noreferrer" }, "TradingView")));
}
