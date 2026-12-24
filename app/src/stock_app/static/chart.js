// A line of prices: the 30 days before the level, then the played days. It ends today.

import { draw } from "./page.js";
import { money, roundMoney } from "./money.js";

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

const dayName = (index) => (index < BEFORE ? `${BEFORE - index} days before day 1` : `Day ${index - BEFORE + 1}`);

/** With prices on the side. Touch it, or use the arrow keys, to read every day. */
export function bigChart(name, prices, output) {
  const width = 330, height = 128, under = 16, at = scale(prices, width, height, 56), last = prices.length - 1;
  const mark = draw("circle", { class: "mark", r: 5, visibility: "hidden" });
  const show = (index) => {
    chosen = Math.max(0, Math.min(last, index));
    mark.setAttribute("cx", at.x(chosen));
    mark.setAttribute("cy", at.y(prices[chosen]));
    mark.setAttribute("visibility", "visible");
    output.textContent = `${dayName(chosen)}: ${money(prices[chosen])}`;
  };
  let chosen = last;
  const levels = [...new Set([at.high, Math.round((at.high + at.low) / 2), at.low])];
  const touch = (event) => {
    const box = svg.getBoundingClientRect();
    show(Math.round((((event.clientX - box.left) / box.width) * width - 5) / (at.x(1) - at.x(0))));
  };
  const keys = { ArrowLeft: () => chosen - 1, ArrowRight: () => chosen + 1, Home: () => 0, End: () => last };
  const svg = draw("svg", {
    class: "big", viewBox: `0 0 ${width} ${height + under}`, tabindex: 0, role: "img",
    "aria-label": `${name}: from ${money(prices[0])} to ${money(prices[last])}. Use the arrow keys to read every day.`,
    onpointerdown: touch, onpointermove: touch,
    onkeydown: (event) => {
      if (!(event.key in keys)) return;
      event.preventDefault();
      show(keys[event.key]());
    },
  },
    levels.map((cents) => [
      draw("line", { class: "grid", x1: 5, x2: width - 56, y1: at.y(cents), y2: at.y(cents) }),
      draw("text", { x: width - 48, y: at.y(cents) + 4 }, roundMoney(cents)),
    ]).flat(),
    startLine(at, height),
    draw("text", { x: at.x(BEFORE), y: height + 11, "text-anchor": "middle" }, "Day 1"),
    line(prices, at), mark);
  return svg;
}
