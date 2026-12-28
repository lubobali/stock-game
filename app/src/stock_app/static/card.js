// One of the ten new questions: the words, the numbers of each stock, and a chart without a name.
// The server sends finished numbers. This file only shows them.

import { joker } from "./ending.js";
import { formChart } from "./form_chart.js";
import { change, direction, money, tenths, whole } from "./money.js";
import { make } from "./page.js";

/** The text between ** and ** is bold. */
const words = (text) => text.split("**").map((part, place) => (place % 2 ? make("b", {}, part) : part));

const arrows = (steps) => [
  make("span", { class: "only-spoken" }, steps.map((step) => (step > 0 ? "up" : "down")).join(", ")),
  make("span", { class: "arrows", "aria-hidden": "true" }, steps.map((step) =>
    make("i", { class: direction(step) }, step > 0 ? "▲" : "▼"))),
];

const LOOKS = {
  price: (cents) => money(cents),
  gain: (cents) => make("span", { class: direction(cents) }, change(cents)),
  percent: (value) => make("span", { class: direction(value) }, tenths(value)),
  size: (value) => `${(value / 10).toFixed(1)}%`,
  shares: (count) => whole(count),
  steps: arrows,
};

const cell = ({ title, look }, value) => make("span", { class: `cell is-${look}` },
  make("small", { class: "quiet" }, title, " "), make("b", {}, LOOKS[look](value)));

export const cardQuestion = ({ name, question, hint, chart }) =>
  make("section", { class: "card says asks-you on-card", "aria-label": "The Joker's question" }, joker(58),
    make("div", {}, make("h2", {}, name), make("p", { class: "question" }, words(question))),
    chart ? formChart(chart) : null,
    make("p", { class: "rule" }, make("span", { "aria-hidden": "true" }, "💡 "), hint));

/** Only the stocks on the card: a question about your money has only your stocks. */
export const cardAnswers = ({ stocks, question: { columns, cells } }, chosen, choose) =>
  make("ul", { class: "stocks", "aria-label": "Your answer" }, stocks.filter(({ slot }) => slot in cells).map(({ slot, name }) => make("li", {},
    make("button", { type: "button", class: "row answer on-card", "aria-pressed": String(slot === chosen), onclick: () => choose(slot) },
      make("b", { class: "name" }, name),
      columns.length === 0 ? null : make("span", { class: `cells of-${columns.length}` }, columns.map((column, place) => cell(column, cells[slot][place])))))));

/** After the answer: the numbers behind it, and what the name on the card means. */
export const explained = ({ lines, term }) => [
  ...lines.map((line) => make("p", {}, line)),
  make("p", { class: "term" }, words(term)),
];
