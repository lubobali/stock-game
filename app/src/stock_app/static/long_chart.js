// The chart of a stock with every price up to today, and a button for each time.
// The drawing is done by TradingView Lightweight Charts. The server calculates the numbers.

import { money } from "./money.js";
import { make } from "./page.js";

const COLORS = { up: "#35d399", down: "#fe8a88", same: "#6b93f7" };
const TIMES = { "1W": "in 1 week", "1M": "in 1 month", "3M": "in 3 months", "1Y": "in 1 year", "5Y": "in 5 years" };

/** "2025-09-12" as "September 12, 2025". Without a time zone, so it is the same day everywhere. */
export const dateText = (day, options = { month: "long", day: "numeric", year: "numeric" }) =>
  new Date(`${day}T00:00:00Z`).toLocaleDateString("en-US", { ...options, timeZone: "UTC" });

const direction = (value) => (value > 0 ? "up" : value < 0 ? "down" : "same");

function shortPercent(hundredths) {
  const size = Math.abs(hundredths) / 100, text = size.toFixed(size < 10 ? 1 : 0);
  return Number(text) === 0 ? "0%" : `${hundredths > 0 ? "+" : "−"}${text}%`;
}

/** "Up $3.10 (2.4%) in 1 month" */
function moved(from, to, hundredths, when) {
  const way = direction(to - from), size = `${money(Math.abs(to - from))} (${(Math.abs(hundredths) / 100).toFixed(1)}%)`;
  return [
    make("b", { class: way }, way === "same" ? "No change" : `${way === "up" ? "▲ Up" : "▼ Down"} ${size}`), " ",
    make("span", { class: "quiet" }, when),
  ];
}

function createChart(box) {
  const { createChart: create, AreaSeries, HistogramSeries } = window.LightweightCharts;
  const chart = create(box, {
    autoSize: true, handleScroll: false, handleScale: false,
    // Its logo needs a style that our page doesn't allow. The name and the link are under the chart.
    layout: { background: { color: "transparent" }, textColor: "#94a3b8", fontSize: 11, attributionLogo: false,
      fontFamily: getComputedStyle(document.body).fontFamily },
    grid: { vertLines: { visible: false }, horzLines: { color: "#1e2a4588" } },
    rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.08, bottom: 0.24 } },
    timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true },
    crosshair: { mode: 1, vertLine: { color: "#b9cbff99", style: 0, labelBackgroundColor: "#3a6ae0" },
      horzLine: { visible: false, labelVisible: false } },
    localization: { locale: "en-US", priceFormatter: (price) => money(Math.round(price * 100)) },
  });
  const prices = chart.addSeries(AreaSeries, {
    lineWidth: 2.5, priceLineVisible: false, crosshairMarkerRadius: 6, crosshairMarkerBorderColor: "#fff",
  });
  const volumes = chart.addSeries(HistogramSeries, {
    priceScaleId: "volume", priceLineVisible: false, lastValueVisible: false, priceFormat: { type: "volume" },
  });
  volumes.priceScale().applyOptions({ scaleMargins: { top: 0.84, bottom: 0 } });
  return { chart, prices, volumes };
}

/** `price` and `line` are the two places above the chart. They show today, or the day you touch. */
export function longChart(name, history, price, line) {
  const { dates, prices, volumes, buttons } = history, last = prices.length - 1;
  const box = make("div", { class: "chart", tabindex: 0, role: "img" });
  const spoken = make("p", { class: "only-spoken", "aria-live": "polite" });
  const dot = make("i", { class: "pulse" });
  let drawn = null, chosen = buttons.at(-1), at = last;

  function read(index) {
    at = Math.max(chosen.start, Math.min(last, index));
    const from = prices[chosen.start], today = at === last;
    price.textContent = money(prices[at]);
    line.replaceChildren(...moved(from, prices[at], today ? chosen.change : ((prices[at] - from) / from) * 10_000,
      today ? TIMES[chosen.name] ?? `since ${dateText(dates[0], { month: "long", year: "numeric" })}`
        : `until ${dateText(dates[at], { month: "short", day: "numeric", year: "numeric" })}`));
  }

  function point(index) {
    read(index);
    drawn.chart.setCrosshairPosition(prices[at] / 100, dates[at], drawn.prices);
  }

  // The browser can still tell us something after the stock is closed.
  const today = () => {
    if (drawn === null) return;
    drawn.chart.clearCrosshairPosition();
    read(last);
  };

  function placeDot() {
    if (drawn === null) return;
    const x = drawn.chart.timeScale().timeToCoordinate(dates[last]), y = drawn.prices.priceToCoordinate(prices[last] / 100);
    dot.hidden = x === null || y === null;
    dot.style.left = `${x}px`;
    dot.style.top = `${y}px`;
  }

  function choose(button) {
    chosen = button;
    const color = COLORS[direction(button.change)];
    drawn.prices.applyOptions({ lineColor: color, topColor: `${color}66`, bottomColor: `${color}00`, crosshairMarkerBackgroundColor: color });
    const days = dates.slice(button.start).map((time, index) => ({ time, index: button.start + index }));
    drawn.prices.setData(days.map(({ time, index }) => ({ time, value: prices[index] / 100 })));
    drawn.volumes.setData(days.map(({ time, index }) => ({
      time, value: volumes[index], color: `${COLORS[prices[index] >= prices[Math.max(0, index - 1)] ? "up" : "down"]}55`,
    })));
    drawn.chart.timeScale().fitContent();
    dot.style.background = color;
    box.setAttribute("aria-label", `${name}, ${button.name}: from ${money(prices[button.start])} on ${dateText(dates[button.start])} `
      + `to ${money(prices[last])} today. Use the arrow keys to read every day.`);
    [...times.children].forEach((child, index) => child.setAttribute("aria-pressed", String(buttons[index] === button)));
    today();
    requestAnimationFrame(() => requestAnimationFrame(placeDot));
  }

  const times = make("div", { class: "times", role: "group", "aria-label": "How long back" }, buttons.map((button) =>
    make("button", { type: "button", "aria-pressed": "false", onclick: () => choose(button) }, button.name,
      make("small", { class: direction(button.change) }, shortPercent(button.change)))));

  const touch = (event) => {
    if (drawn === null) return;
    const x = event.clientX - box.getBoundingClientRect().left;
    const index = drawn.chart.timeScale().coordinateToLogical(x);
    if (index !== null) point(chosen.start + Math.round(index));
  };
  const keys = { ArrowLeft: () => at - 1, ArrowRight: () => at + 1, Home: () => chosen.start, End: () => last };
  box.addEventListener("pointerdown", touch);
  box.addEventListener("pointermove", touch);
  for (const end of ["pointerleave", "pointercancel", "blur"]) box.addEventListener(end, today);
  box.addEventListener("keydown", (event) => {
    if (drawn === null || !(event.key in keys)) return;
    event.preventDefault();
    point(keys[event.key]());
    spoken.textContent = `${dateText(dates[at])}: ${money(prices[at])}`;
  });

  /** The chart needs its real size, so it is drawn when it is on the page. */
  function show() {
    drawn = createChart(box);
    box.append(dot);
    choose(chosen);
    new ResizeObserver(() => {
      if (drawn === null) return;
      drawn.chart.timeScale().fitContent();
      requestAnimationFrame(placeDot);
    }).observe(box);
  }

  function remove() {
    const old = drawn;
    drawn = null;
    old?.chart.remove();
  }

  return { parts: [box, times, spoken], show, remove };
}
