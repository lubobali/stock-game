// The small chart of a stock: the 30 days before the level, then the played days. It ends today.

import { draw } from "./page.js";

const BEFORE = 30;

function scale(prices, width, height, right) {
  const low = Math.min(...prices), high = Math.max(...prices);
  const x = (index) => 5 + (index * (width - 5 - right)) / (prices.length - 1);
  const y = (cents) =>
    high === low ? height / 2 : 7 + ((high - cents) * (height - 14)) / (high - low);
  return { low, high, x, y };
}

function line(prices, { x, y }) {
  const last = prices.length - 1;
  return [
    draw("polyline", { class: "line", points: prices.map((p, i) => `${x(i)},${y(p)}`).join(" ") }),
    draw("circle", { class: "dot", cx: x(last), cy: y(prices[last]), r: 4 }),
  ];
}

const startLine = ({ x }, height) =>
  draw("line", { class: "start", x1: x(BEFORE), x2: x(BEFORE), y1: 2, y2: height - 2 });

export function smallChart(prices) {
  const width = 104, height = 46, at = scale(prices, width, height, 7);
  return draw("svg", { class: "small", viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" },
    startLine(at, height), line(prices, at));
}
