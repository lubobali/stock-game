// The neon hearts, and how far the danger line is.

import { money, roundMoney } from "./money.js";
import { draw, make, part, tip } from "./page.js";

const SHAPE = "M50 90C22 68 7 51 7 32 7 17 18 7 31 7c8 0 15 4 19 11C54 11 61 7 69 7c13 0 24 10 24 25 0 19-15 36-43 58z";
const FULL_BAR = 100_000; // $1,000 above the line fills the bar, so a level starts in the middle.

export const heart = (look = "") => draw("svg", { class: `heart ${look}`, viewBox: "0 0 100 96", "aria-hidden": "true" },
  draw("path", { class: "glass", d: SHAPE }), draw("path", { class: "tube", d: SHAPE }));

export const hearts = (left, all) =>
  make("span", { class: "hearts", role: "img", "aria-label": `${left} of ${all} hearts` },
    Array.from({ length: all }, (_, number) => heart(number < left ? "" : "gone")));

export const goalText = ({ bots, profit }) => `end with at least ${roundMoney(profit)} profit, or beat at least ${bots} AI bots`;

/** The hearts beside a "?" that explains the rules. Returns the row and the explanation. */
export function heartsRow(label, { hearts: left, rules }) {
  const [ask, line] = tip("Hearts",
    `The goal of every level: ${goalText(rules)}. If you miss it, you lose a heart. Below ${roundMoney(rules.line)} on any day the level ends at once, and that costs a heart too. The bots have no danger line.`);
  return [make("p", { class: "quiet between with-hearts" }, make("span", { class: "asks" }, label, ask), hearts(left, rules.hearts)), line];
}

export function dangerBar({ left, close }, { line }) {
  return make("div", { class: close ? "danger near" : "danger" },
    make("p", { class: "between" },
      close ? make("b", { class: "down" }, `⚠ Danger: only ${money(left)} left`)
        : make("span", {}, make("b", {}, money(left)), " ", make("span", { class: "quiet" }, "above the danger line")),
      make("span", { class: "quiet" }, roundMoney(line))),
    part(left / FULL_BAR));
}
