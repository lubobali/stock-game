// The result of one finished level: your place, the best possible result, and your five stocks.

import { dateText } from "./long_chart.js";
import { hearts } from "./hearts.js";
import { change, direction, money, roundMoney } from "./money.js";
import { chip, make, part, tip } from "./page.js";
import { PLACES } from "./play.js";
import { numberLine, questionWords } from "./question.js";
import { stockList } from "./stock_list.js";

function heading(result) {
  const shared = result.race.filter(({ place }) => place === result.place).length > 1;
  return make("section", { class: "card center", "aria-label": "Your result" },
    make("p", { class: "quiet" }, result.stopped ? `Level ${result.level} was stopped on day ${result.day}` : `Level ${result.level} is finished`),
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
  if (possible < 100) return "less than 1% of the best profit";
  if (possible > 9_900 && possible < 10_000) return "over 99% of the best profit";
  return `${Math.round(possible / 100)}% of the best profit`;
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

export const whyLost = (result, rules) => ({
  question: "Your answer to the Joker was wrong.",
  danger: `Your money fell below ${roundMoney(rules.line)}.`,
  bots: `You were ahead of ${result.beaten}. You needed ${result.bots}.`,
}[result.why]);

const fact = (label, ...value) => make("p", { class: "between fact" }, make("span", { class: "quiet" }, label), make("b", {}, value));

/** The question again, with the right answer and with mine. */
const missed = (question, names) => make("section", { class: "card", "aria-label": "Why you lost a life" },
  make("p", {}, make("b", {}, questionWords(question))),
  [["Right answer", question.answer], ["Your answer", question.given]].map(([label, slot]) => make("div", { class: "fact" },
    make("p", { class: "between" }, make("span", { class: "quiet" }, label), make("b", {}, names[slot])),
    numberLine(question.clues, question.numbers[slot]))));

/** Was the goal reached? If not, what happened and which stock cost the most. */
function aboutHearts(result, rules) {
  if (result.passed === null) return []; // Played by older rules
  const left = make("div", { class: "big-hearts" }, hearts(result.hearts, rules.hearts));
  if (result.passed) return [make("section", { class: "card center" }, left, make("h2", { class: "verdict" }, `Level ${result.level} passed!`),
    make("p", {}, `You finished ${PLACES[result.place - 1]}, ahead of ${result.beaten} ${result.beaten === 1 ? "bot" : "bots"}.`))];
  const total = make("span", { class: direction(result.profit) }, money(result.total));
  if (result.question) return [
    make("section", { class: "card center lost" }, left, make("h2", { class: "verdict" }, "You lost a life"),
      make("p", {}, make("b", {}, whyLost(result, rules)))),
    missed(result.question, result.names),
  ];
  return [
    make("section", { class: "card center lost" }, left, make("h2", { class: "verdict" }, "You lost a life"),
      make("p", {}, make("b", {}, whyLost(result, rules)))),
    make("section", { class: "card", "aria-label": "Why you lost a life" },
      fact(`Day ${result.day}, your money`, total),
      result.why === "danger" ? fact("Danger line", money(rules.line)) : fact("Bots you needed to beat", String(result.bots)),
      fact("Bots you were ahead of", String(result.beaten)),
      result.worst === null ? null : fact(`Cost you the most: ${result.worst.name}`, make("span", { class: "down" }, change(result.worst.profit)))),
  ];
}

export function resultScreen(result, rules) {
  const [ask, line] = tip("Won or lost",
    "What you got for your sold shares, plus what your last shares were worth on the last day, minus what you paid.");
  return [
    ...aboutHearts(result, rules),
    heading(result),
    best(result),
    make("ol", { class: "runners", "aria-label": "The race" }, result.race.map(runner)),
    make("p", { class: "quiet small" }, `To compare: do nothing ${money(result.do_nothing)}, random orders ${money(result.random)}. One level is mostly luck.`),
    waits(result.race),
    make("h3", { class: "list-title" }, "Your 5 stocks", ask), line,
    stockList(result.stocks),
  ];
}
