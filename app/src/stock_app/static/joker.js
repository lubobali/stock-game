// The Joker's question, and what he says after the right answer.

import { joker } from "./ending.js";
import { exampleCard } from "./example.js";
import { helpBox } from "./help.js";
import { money } from "./money.js";
import { make } from "./page.js";
import { HEAD, questionWords, reason, shown } from "./question.js";

let helping = false; // It stays open while a stock is chosen, and closes with the next question.

export const jokerSays = (title, look, ...parts) => make("section", { class: `card says ${look}`, "aria-label": title },
  joker(58), make("div", {}, make("h2", {}, title), ...parts));

function helper(question) {
  const box = helpBox(question);
  box.id = "help";
  box.hidden = !helping;
  const button = make("button", {
    type: "button", class: "help", "aria-expanded": String(helping), "aria-controls": "help",
    onclick: () => {
      helping = !helping;
      box.hidden = !helping;
      button.setAttribute("aria-expanded", String(helping));
    },
  }, "💡 Help me solve it");
  return [button, box];
}

const cell = ({ number }, value) => {
  const [text, look] = shown(number, value);
  return make("span", { class: "number" }, make("small", { class: "quiet" }, HEAD[number]), make("b", { class: look }, text));
};

/** A tap only chooses. The button below sends the answer, so a wrong tap costs nothing. */
export const questionScreen = ({ stocks, question }, chosen, choose) => [
  make("section", { class: "card says asks-you", "aria-label": "The Joker's question" }, joker(58),
    make("div", {}, make("h2", {}, "The Joker asks"), make("p", { class: "question" }, questionWords(question))), helper(question)),
  make("p", { class: "tap-one" }, "Tap your answer. A wrong one costs a life."),
  make("ul", { class: "stocks", "aria-label": "Your answer" }, stocks.map(({ slot, name, price }) => make("li", {},
    make("button", { type: "button", class: "row answer", "aria-pressed": String(slot === chosen), onclick: () => choose(slot) },
      make("b", { class: "name" }, name), question.clues.map((clue, place) => cell(clue, question.numbers[slot][place])),
      make("b", { class: "price" }, money(price)))))),
];

export const answerButton = ({ stocks }, chosen, send) => make("button", {
  type: "button", class: "go gold", disabled: chosen === null, onclick: () => { helping = false; send(chosen); },
}, chosen === null ? "Tap a stock to answer" : `Answer: ${stocks.find(({ slot }) => slot === chosen).name}`);

export const rightScreen = ({ question, name, example, ai }) => [
  jokerSays(`Right! It is ${name}.`, "right", make("p", {}, reason(question, name))),
  exampleCard(example, ai),
];
