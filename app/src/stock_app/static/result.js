// The page after a try: the verdict, and below it everything about the level.

import { dateText } from "./long_chart.js";
import { change, direction, money } from "./money.js";
import { chip, make, part, tip } from "./page.js";
import { PLACES } from "./play.js";
import { stockList } from "./stock_list.js";
import { verdict } from "./verdict.js";

const best = (result) => make("section", { class: "card best", "aria-label": "The best possible result" },
  make("p", { class: "between" }, make("b", {}, "The best possible result"), make("strong", {}, money(result.best))),
  part(1),
  make("p", { class: "quiet" }, "The perfect buys and sells on every day. Nobody can really play like this: you would have to know tomorrow."));

/** A level that was stopped has no best result to compare with. */
function howGood({ profit, possible }, stopped) {
  if (profit < 0) return "lost money";
  if (stopped) return profit > 0 ? null : "no profit";
  if (possible === null) return "no profit";
  if (possible < 100) return "less than 1% of the best profit";
  if (possible > 9_900 && possible < 10_000) return "over 99% of the best profit";
  return `${Math.round(possible / 100)}% of the best profit`;
}

const runner = (one, stopped) =>
  make("li", { class: one.name === "You" ? "card runner you" : "card runner" },
    make("b", { class: "quiet" }, PLACES[one.place - 1]),
    one.name === "You" ? make("span", { class: "me", "aria-hidden": "true" }, "YOU") : chip(one.name),
    make("div", {},
      make("p", { class: "between" }, make("b", {}, one.name), make("b", {}, money(one.total))),
      stopped ? null : part((one.possible ?? 0) / 10_000),
      make("p", { class: "between small" }, make("span", { class: direction(one.profit) }, change(one.profit)),
        make("span", { class: "quiet" }, howGood(one, stopped)))));

const WHY = {
  "too long": "its answer was too long and was cut off",
  refused: "it did not want to answer",
  "wrong form": "its answer had the wrong form",
  "against the rules": "its orders were against the rules",
};

/** The days when a bot did nothing because we could not use its answer. */
function waits(race) {
  const lines = race.flatMap((one) => Object.entries(one.waits).map(([reason, days]) =>
    make("li", {}, `${one.name} waited on ${days} ${days === 1 ? "day" : "days"}, because ${WHY[reason] ?? "its answer could not be used"}.`)));
  return lines.length === 0 ? null : make("ul", { class: "quiet small waits" }, lines);
}

/** `next` is the level that comes now, or null for an older result. `ask` brings the coach. */
export function resultScreen(result, rules, { next, ask }) {
  const [about, line] = tip("Won or lost",
    "What you got for your sold shares, plus what your last shares were worth on the last day, minus what you paid.");
  return [
    ...verdict(result, rules, { next, ask }),
    make("details", { class: "more" }, make("summary", {}, "More about this level"),
      make("p", { class: "quiet center" }, `${dateText(result.first_date)} to ${dateText(result.last_date)}`),
      result.stopped ? null : best(result),
      make("ol", { class: "runners", "aria-label": "The race" }, result.race.map((one) => runner(one, result.stopped))),
      make("p", { class: "quiet small" }, `To compare: do nothing ${money(result.do_nothing)}, random orders ${money(result.random)}. One level is mostly luck.`),
      waits(result.race),
      make("h3", { class: "list-title" }, "Your 5 stocks", about), line,
      stockList(result.stocks)),
  ];
}
