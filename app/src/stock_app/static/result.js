// The result of one finished level: your place, the best possible result, and your five stocks.

import { dateText } from "./long_chart.js";
import { change, direction, money } from "./money.js";
import { chip, make, part, tip } from "./page.js";
import { PLACES } from "./play.js";
import { stockList } from "./stock_list.js";

function heading(result) {
  const shared = result.race.filter(({ place }) => place === result.place).length > 1;
  return make("section", { class: "card center", "aria-label": "Your result" },
    make("p", { class: "quiet" }, `Level ${result.level} is finished`),
    make("h2", { class: "place" }, `You are ${PLACES[result.place - 1]} of ${result.race.length}${shared ? ", shared" : ""}`),
    make("p", {}, make("b", { class: direction(result.profit) }, change(result.profit)), " ",
      make("span", { class: "quiet" }, `You beat ${result.beaten} of ${result.race.length - 1} AI bots`)),
    make("p", { class: "quiet dates" }, `${dateText(result.first_date)} to ${dateText(result.last_date)}`));
}

const best = (result) => make("section", { class: "card best", "aria-label": "The best possible result" },
  make("p", { class: "between" }, make("b", {}, "The best possible result"), make("strong", {}, money(result.best))),
  part(1),
  make("p", { class: "quiet" }, "The perfect buys and sells on every day. Nobody can really play like this: you would have to know tomorrow."));

function howGood({ profit, possible }) {
  if (profit < 0) return "lost money";
  if (possible === null) return "no profit";
  return possible < 100 ? "less than 1% of the best profit" : `${Math.round(possible / 100)}% of the best profit`;
}

const runner = (one) =>
  make("li", { class: one.name === "You" ? "card runner you" : "card runner" },
    make("b", { class: "quiet" }, PLACES[one.place - 1]),
    one.name === "You" ? make("span", { class: "me", "aria-hidden": "true" }, "YOU") : chip(one.name),
    make("div", {},
      make("p", { class: "between" }, make("b", {}, one.name), make("b", {}, money(one.total))),
      part((one.possible ?? 0) / 10_000),
      make("p", { class: "between small" }, make("span", { class: direction(one.profit) }, change(one.profit)),
        make("span", { class: "quiet" }, howGood(one)))));

function mistakes(race) {
  const found = race.filter((one) => one.mistakes > 0);
  if (found.length === 0) return null;
  return make("p", { class: "quiet small" }, "Answers that broke a rule, so the bot had to wait that day: ",
    `${found.map((one) => `${one.name} ${one.mistakes}`).join(", ")}.`);
}

export function resultScreen(result) {
  const [ask, line] = tip("Won or lost",
    "What you got for your sold shares, plus what your last shares were worth on day 30, minus what you paid.");
  return [
    heading(result),
    best(result),
    make("ol", { class: "runners", "aria-label": "The race" }, result.race.map(runner)),
    make("p", { class: "quiet small" }, `To compare: do nothing ${money(result.do_nothing)}, random orders ${money(result.random)}. One level is mostly luck.`),
    mistakes(result.race),
    make("h3", { class: "list-title" }, "Your 5 stocks", ask), line,
    stockList(result.stocks),
  ];
}
