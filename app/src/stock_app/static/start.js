// The first screen: what the game is, and one big button.

import { make } from "./page.js";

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

export function startScreen(state, start) {
  const { next_level: next, finished_level: finished } = state;
  const chips = AIS.map((name, number) =>
    make("li", {}, make("span", { class: `chip shade-${number + 1}` },
      make("img", { src: `static/ai/${name.toLowerCase()}.svg`, alt: "", width: 48, height: 48 })), name));
  return [
    finished === null ? null : make("p", { class: "done" }, `Level ${finished} is finished.`),
    make("h2", { class: "ask-you" }, "Can you beat four AI bots with $10,000 game money?"),
    make("p", { class: "quiet center" },
      "Every level: 5 real stocks for 30 days.", make("br"), "Next level: a new mix of 5, picked from 100."),
    make("p", { class: "promise center" }, "Real prices from the past, one day at a time."),
    make("ul", { class: "chips" }, chips),
    next === null
      ? make("p", { class: "center" }, finished === null
        ? "No level is open right now. Please come back later."
        : "You finished all open levels. More levels come later.")
      : make("button", { type: "button", class: "go huge", onclick: () => start(next) }, `Play level ${next}`),
    make("details", { class: "how" }, make("summary", {}, "How it works"), make("ul", {}, HOW.map((text) => make("li", {}, text)))),
    make("p", { class: "small-print" }, ...SMALL_PRINT.map((part) => part.cloneNode?.(true) ?? part), make("br"),
      "Not connected to the AI companies."),
  ];
}
