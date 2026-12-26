// The Joker's question: the words, the numbers that it needs, and one button for each stock.

import { joker } from "./ending.js";
import { change, direction, tenths } from "./money.js";
import { make } from "./page.js";

const TIME = { today: "today", week: "this week", month: "this month", year: "in the last year" };
const HEAD = {
  today: "Today", week: "1 week", month: "1 month", year: "1 year",
  calm: "Moves a day", high: "Below its high", busy: "Shares traded", mine: "Made you today",
};
// As the second half of "Which stock ..."
const MOST = {
  calm: { lowest: "is the calmest", highest: "moves the most on a normal day" },
  high: { lowest: "is the closest to its yearly high", highest: "is the furthest below its yearly high" },
  busy: { lowest: "is the quietest today", highest: "is the busiest today" },
  mine: { lowest: "cost you the most money today", highest: "made you the most money today" },
};

function does({ number, look }) {
  if (look === "fell" || look === "rose") return `${look} ${TIME[number]}`;
  return MOST[number]?.[look] ?? `${look === "lowest" ? "fell" : "rose"} the most ${TIME[number]}`;
}

export function questionText({ kind, clues: [first, second] }) {
  if (kind === "portfolio") return `Which of your stocks ${does(first)}?`;
  if (!second) return `Which stock ${does(first)}?`;
  if (second.look === "lowest" || second.look === "highest") return `Of the stocks that ${does(first)}, which one ${does(second)}?`;
  return `Which stock ${does(first)} ${first.look === second.look ? "and" : "but"} ${does(second)}?`;
}

/** The number as the page shows it. The server asks about exactly this number. */
function shown(number, value) {
  if (value === null) return [number === "mine" ? "No shares" : "No number", "quiet"];
  if (number === "mine") return [change(value), direction(value)];
  if (number in TIME) return [tenths(value), direction(value)];
  return [`${(value / 10).toFixed(1)}${number === "busy" ? "x normal" : "%"}`, null];
}

export const numberLine = (clues, values) => make("span", { class: "asked-numbers" }, clues.map(({ number }, place) => {
  const [text, look] = shown(number, values[place]);
  return make("span", {}, make("small", { class: "quiet" }, `${HEAD[number]} `), make("b", { class: look }, text));
}));

/** Until the answer nothing else can be done on this day. */
export const questionBox = ({ stocks, question }, answer) => make("section", { class: "card askjoker", "aria-label": "The Joker's question" },
  make("p", { class: "between" }, make("b", { class: "sign-text" }, "The Joker asks"), joker(48)),
  make("h2", {}, questionText(question)),
  make("p", { class: "quiet small" }, "One stock is right. Wrong costs a heart. It says nothing about who will win."),
  make("ul", { class: "answers" }, stocks.map(({ slot, name }) => make("li", {},
    make("button", { type: "button", class: "ghost wide", onclick: () => answer(slot) }, make("b", {}, name), numberLine(question.clues, question.numbers[slot]))))));
