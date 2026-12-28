// The neon hearts, and how far the danger line is.

import { money, roundMoney } from "./money.js";
import { draw, make, part, tip } from "./page.js";

const SHAPE = "M50 90C22 68 7 51 7 32 7 17 18 7 31 7c8 0 15 4 19 11C54 11 61 7 69 7c13 0 24 10 24 25 0 19-15 36-43 58z";
const FULL_BAR = 25_000; // $250 above the line fills the bar. With more it isn't shown.

export const heart = (look = "") => draw("svg", { class: `heart ${look}`, viewBox: "0 0 100 96", "aria-hidden": "true" },
  draw("path", { class: "glass", d: SHAPE }), draw("path", { class: "tube", d: SHAPE }));

export const hearts = (left, all) =>
  make("span", { class: "lives", role: "img", "aria-label": `${left} of ${all} lives` }, make("b", {}, "LIVES"),
    make("span", { class: "hearts" }, Array.from({ length: all }, (_, number) => heart(number < left ? "" : "gone"))));

export const goalText = (bots) => (bots === 4 ? "be ahead of all 4 bots on day 30" : `be ahead of ${bots} ${bots === 1 ? "bot" : "bots"} on day 30`);

/** The goal of this level, and how many bots are behind me today. On day 1 all have the same money. */
export const goalLine = ({ bots, beaten, day }) => make("p", { class: beaten >= bots ? "goalline ok" : "goalline" },
  make("b", {}, `🎯 Goal: ${goalText(bots)}`), day === 1 ? null : make("span", {}, `You: ${beaten}${beaten >= bots ? " ✓" : ""}`));

/** The hearts beside a "?" that explains the rules. Returns the row and the explanation. */
export function heartsRow(label, { hearts: left, rules }) {
  const [ask, line] = tip("Lives",
    `A wrong answer to the Joker costs a life, and the level goes on. Less than ${roundMoney(rules.line)} on any day, or too few bots behind you on day 30, costs a life too, and you play the level again. The same money is not ahead. The danger line does not stop the bots.`);
  return [make("p", { class: "quiet between with-hearts" }, make("span", { class: "asks" }, label, ask), hearts(left, rules.hearts)), line];
}

/** Only when it is close. Then the player sees how much is left. */
export const dangerBar = ({ left, close }, { line }) => (close
  ? make("div", { class: "danger near" },
    make("p", { class: "between" }, make("b", { class: "down" }, `⚠ Danger: only ${money(left)} left`),
      make("span", { class: "quiet" }, `${roundMoney(line)} is the danger line`)),
    part(left / FULL_BAR))
  : null);
