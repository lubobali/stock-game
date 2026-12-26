// The chart of an old example: the days before it, a line on its day, and the days after it.

import { draw } from "./page.js";

const WIDTH = 320, HEIGHT = 84;

/** The day of the example is in the middle of the prices. */
export function exampleChart(prices) {
  const low = Math.min(...prices), high = Math.max(...prices), last = prices.length - 1;
  const x = (index) => 6 + (index * (WIDTH - 12)) / last;
  const y = (cents) => (high === low ? HEIGHT / 2 : 8 + ((high - cents) * (HEIGHT - 16)) / (high - low));
  const middle = x(last / 2);
  return draw("svg", { class: "old", viewBox: `0 0 ${WIDTH} ${HEIGHT}`, "aria-hidden": "true" },
    draw("line", { class: "start", x1: middle, x2: middle, y1: 2, y2: HEIGHT - 2 }),
    draw("polyline", { class: "line", points: prices.map((cents, index) => `${x(index)},${y(cents)}`).join(" ") }),
    draw("circle", { class: "dot", cx: x(last), cy: y(prices[last]), r: 4 }));
}
