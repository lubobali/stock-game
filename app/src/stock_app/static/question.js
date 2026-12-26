// The words of the Joker's question, and the numbers that it needs.

import { change, direction, tenths } from "./money.js";
import { make } from "./page.js";

const TIME = { today: "today", week: "this week", month: "this month", year: "in the last year" };
export const HEAD = {
  today: "Today", week: "This week", month: "This month", year: "1 year",
  calm: "Daily move", high: "Below its high", busy: "Traded today", mine: "Made you today",
};
// As the second half of "Which stock ..."
const MOST = {
  calm: { lowest: "is the calmest", highest: "moves the most on a normal day" },
  high: { lowest: "is the closest to its yearly high", highest: "is the furthest below its yearly high" },
  busy: { lowest: "is the quietest today", highest: "is the busiest today" },
  mine: { lowest: "cost you the most money today", highest: "made you the most money today" },
};

/** What the right stock did or is: "fell this week", "is the calmest". */
export function does({ number, look }) {
  if (look === "fell" || look === "rose") return `${look} ${TIME[number]}`;
  return MOST[number]?.[look] ?? `${look === "lowest" ? "fell" : "rose"} the most ${TIME[number]}`;
}

const fits = ({ look }, value) => (look === "fell" ? value < 0 : value > 0);
const isMost = ({ look }) => look === "lowest" || look === "highest";
const but = ([first, second]) => (first.look === second.look ? "and" : "but");
const strong = (clue) => make("b", {}, does(clue));

/** The question. The words that matter are bold. */
export function questionWords({ kind, clues }) {
  const [first, second] = clues;
  if (kind === "portfolio") return ["Which of your stocks ", strong(first), "?"];
  if (!second) return ["Which stock ", strong(first), "?"];
  if (isMost(second)) return ["Of the stocks that ", strong(first), ", which one ", strong(second), "?"];
  return ["Which stock ", strong(first), ` ${but(clues)} `, strong(second), "?"];
}

/** Why this stock is the right one, in one sentence. */
export function reason({ clues, numbers }, name) {
  const [first, second] = clues;
  if (!second) return `${name} ${does(first)}.`;
  if (!isMost(second)) return `${name} ${does(first)} ${but(clues)} ${does(second)}.`;
  const group = Object.values(numbers).filter(([value]) => fits(first, value)).length;
  return `${group} stocks ${does(first)}. Of these, ${name} ${does(second)}.`;
}

/** What was wrong with the answer, in two lines. The first clue that the stock misses decides. */
export function mistake({ clues, numbers, answer, given }, names) {
  const place = clues.findIndex((clue, at) => !isMost(clue) && !fits(clue, numbers[given][at]));
  const at = place < 0 ? clues.length - 1 : place;
  const clue = clues[at];
  const value = (slot) => {
    const [text, look] = shown(clue.number, numbers[slot][at]);
    return make("b", { class: look }, text);
  };
  return place < 0
    ? [[`${names[answer]} ${does(clue)}: `, value(answer)], [`${names[given]}: `, value(given)]]
    : [[`${names[given]} did not ${clue.look === "fell" ? "fall" : "rise"} ${TIME[clue.number]}: `, value(given)], [`${names[answer]} did: `, value(answer)]];
}

/** The number as the page shows it. The server asks about exactly this number. */
export function shown(number, value) {
  if (value === null) return ["No shares", "quiet"];
  if (number === "mine") return [change(value), direction(value)];
  if (number in TIME) return [tenths(value), direction(value)];
  return [`${(value / 10).toFixed(1)}${number === "busy" ? "x normal" : "%"}`, null];
}
