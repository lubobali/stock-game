// The Joker's question, and what he says after the answer.

import { cardAnswers, cardQuestion, explained } from "./card.js";
import { coachBox } from "./coach.js";
import { joker } from "./ending.js";
import { exampleCard } from "./example.js";
import { helpBox } from "./help.js";
import { money } from "./money.js";
import { make } from "./page.js";
import { HEAD, mistake, questionWords, reason, shown } from "./question.js";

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

const tapOne = () => make("p", { class: "tap-one" }, "Tap your answer. A wrong one costs a life.");

/** A tap only chooses. The button below sends the answer, so a wrong tap costs nothing. */
export const questionScreen = (today, chosen, choose) => (today.question.cells
  ? [cardQuestion(today.question), tapOne(), cardAnswers(today, chosen, choose)]
  : hintsScreen(today, chosen, choose));

const hintsScreen = ({ stocks, question }, chosen, choose) => [
  make("section", { class: "card says asks-you", "aria-label": "The Joker's question" }, joker(58),
    make("div", {}, make("h2", {}, "The Joker asks"), make("p", { class: "question" }, questionWords(question))), helper(question)),
  tapOne(),
  make("ul", { class: "stocks", "aria-label": "Your answer" }, stocks.map(({ slot, name, price }) => make("li", {},
    make("button", { type: "button", class: "row answer", "aria-pressed": String(slot === chosen), onclick: () => choose(slot) },
      make("b", { class: "name" }, name), question.clues.map((clue, place) => cell(clue, question.numbers[slot][place])),
      make("b", { class: "price" }, money(price)))))),
];

export const answerButton = ({ stocks }, chosen, send) => make("button", {
  type: "button", class: "go gold", disabled: chosen === null, onclick: () => { helping = false; send(chosen); },
}, chosen === null ? "Tap a stock to answer" : `Answer: ${stocks.find(({ slot }) => slot === chosen).name}`);

/** `told` is the explanation of a card. The older question explains itself. */
export const rightScreen = ({ question, name, told, example, ai }) => [
  jokerSays(`Right! It is ${name}.`, "right", ...(told ? explained(told) : [make("p", {}, reason(question, name))])),
  exampleCard(example, ai),
];

export const wrongAnswer = (missed, names) => jokerSays(`It was ${names[missed.answer]}`, "",
  make("p", {}, `You said ${names[missed.given]}.`),
  missed.lines ? explained(missed) : mistake(missed, names).map((line) => make("p", {}, line)));

/** After a wrong answer, if there is still a life. `left`: so many. `ask` brings the coach. */
export const wrongScreen = ({ missed, names }, left, ask) => [
  make("p", { class: "life-gone center" }, make("b", {}, `You lost a life. ${left === 1 ? "This is your last one!" : `You have ${left} left.`}`),
    make("br"), "You keep your stocks, and the level goes on."),
  wrongAnswer(missed, names),
  coachBox(ask, "Why was it wrong?"),
];
