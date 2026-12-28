// The end of a try: passed or not, why, and what comes next. The details are in result.js.

import { explained } from "./card.js";
import { coachBox } from "./coach.js";
import { hearts } from "./hearts.js";
import { jokerSays } from "./joker.js";
import { change, money, roundMoney } from "./money.js";
import { dateText } from "./long_chart.js";
import { make } from "./page.js";
import { PLACES, moneyBox, raceTiles } from "./play.js";
import { mistake } from "./question.js";

const botsOf = (count) => (count === 4 ? "all 4 bots" : `${count} ${count === 1 ? "bot" : "bots"}`);

function finished({ race, place, beaten }) {
  const shared = race.filter((one) => one.place === place).length > 1;
  return `You finished ${PLACES[place - 1]}${shared ? ", shared" : ""}, ahead of ${beaten === 0 ? "no bot" : botsOf(beaten)}.`;
}

/** The reason in one sentence. It is on the breaking heart too. */
export const whyLost = (result, rules) => ({
  question: "Your answer to the Joker was wrong.",
  danger: `Your money fell below ${roundMoney(rules.line)}.`,
  bots: `${finished(result)} You needed ${result.bots === 4 ? "all 4" : result.bots}.`,
}[result.why]);

const honest = () => make("p", { class: "quiet center small honest" }, "Real prices from the past. Nobody can know tomorrow.");

function wrongAnswer({ question, names }) {
  return jokerSays(`It was ${names[question.answer]}`, "", make("p", {}, `You said ${names[question.given]}.`),
    question.lines ? explained(question) : mistake(question, names).map((line) => make("p", {}, line)));
}

function lostLife(result, rules, ask) {
  const { level, day, last_date: date, worst, question } = result;
  return [
    make("p", { class: "ended-on" }, make("b", {}, `Level ${level}, day ${day} of 30`), make("span", { class: "quiet" }, dateText(date))),
    make("section", { class: "card center lost", "aria-label": "You lost a life" }, make("h2", { class: "verdict" }, "You lost a life!"),
      make("div", { class: "big-hearts" }, hearts(result.hearts, rules.hearts)),
      question ? null : make("p", {}, whyLost(result, rules))),
    question ? wrongAnswer(result) : raceTiles(result.race),
    worst === null || question ? null : make("p", { class: "between worst" }, make("span", { class: "quiet" }, `Cost you the most: ${worst.name}`),
      make("b", { class: "down" }, change(worst.profit))),
    coachBox(ask),
  ];
}

/** `next` is null for an older result. Then nobody talks about the next level. */
function passed(result, rules, next) {
  return [
    moneyBox(result, result.cash, { hearts: result.hearts, rules }),
    make("section", { class: "card center", "aria-label": "Level passed" }, make("h2", { class: "verdict" }, `Level ${result.level} passed!`),
      make("p", {}, finished(result))),
    raceTiles(result.race),
    next === null ? null : jokerSays("Not bad...", "", make("p", {}, `In level ${next} you must beat `, make("b", {}, botsOf(rules.bots[next - 1])), ". New stocks, new questions!")),
  ];
}

/** Played by older rules: the numbers, and no verdict. */
const older = (result) => [
  make("section", { class: "card center", "aria-label": "Your result" }, make("p", { class: "quiet" }, "Played by older rules"),
    make("h2", { class: "verdict" }, `Level ${result.level}`), make("p", {}, make("b", {}, money(result.total)), " ", finished(result))),
  raceTiles(result.race),
];

export const verdict = (result, rules, { next, ask }) => [
  ...(result.passed === null ? older(result) : result.passed ? passed(result, rules, next) : lostLife(result, rules, ask)),
  honest(),
];
