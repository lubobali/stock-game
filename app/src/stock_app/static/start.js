// The first screen: what the game is, and one big button.

import { change } from "./money.js";
import { chip, make } from "./page.js";

const AIS = ["ChatGPT", "Claude", "Grok", "DeepSeek"];

export const SMALL_PRINT = [
  "Just a game. No real money. ", make("br"), "Past prices only. Not financial advice.",
];

const HOW = [
  "It is training on real history. You see every price since December 2016 up to today in the game, never a later one.",
  "The AI bots got the same clues, and the older prices only per week and per month. They got no names and no dates.",
  "An AI bot may still remember old prices, and so may you. Looking them up is allowed, but then you learn less.",
  "Some stocks and weeks come back in another level.",
  "It is practice. Winning here is no promise for real money.",
];

function bigButton({ today, next_level: next, finished_level: finished }, { start, goOn }) {
  if (today !== null) return make("button", { type: "button", class: "go huge", onclick: goOn }, `Continue level ${today.level}`);
  if (next !== null) return make("button", { type: "button", class: "go huge", onclick: () => start(next) }, `Play level ${next}`);
  return make("p", { class: "center" }, finished === null
    ? "No level is open right now. Please come back later."
    : "You finished all open levels. More levels come later.");
}

const scoresButton = ({ levels, profit }, open) =>
  make("button", { type: "button", class: "ghost wide", onclick: open },
    `My scores: ${change(profit)} in ${levels} finished ${levels === 1 ? "level" : "levels"}`);

export function startScreen(state, { start, goOn, scores }) {
  const finished = state.finished_level;
  return [
    finished === null ? null : make("p", { class: "done" }, `Level ${finished} is finished.`),
    make("h2", { class: "ask-you" }, "Can you beat four AI bots with $10,000 game money?"),
    make("p", { class: "quiet center" },
      "Every level: 5 real stocks for 30 days.", make("br"), "Next level: a new mix of 5, picked from 100."),
    make("p", { class: "promise center" }, "Real prices from the past, one day at a time."),
    make("ul", { class: "chips" }, AIS.map((name) => make("li", {}, chip(name), name))),
    bigButton(state, { start, goOn }),
    state.scores === null ? null : scoresButton(state.scores, scores),
    make("details", { class: "how" }, make("summary", {}, "How it works"), make("ul", {}, HOW.map((text) => make("li", {}, text)))),
    make("p", { class: "small-print" }, ...SMALL_PRINT.map((part) => part.cloneNode?.(true) ?? part), make("br"),
      "Not connected to the AI companies."),
  ];
}
