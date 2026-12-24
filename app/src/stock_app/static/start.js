// The first screen: what the game is, and one big button.

import { make } from "./page.js";

const AIS = ["ChatGPT", "Claude", "Grok", "DeepSeek"];

export const SMALL_PRINT = [
  "Just a game. No real money. ", make("br"), "Past prices only. Not financial advice.",
];

export function startScreen(state, start) {
  const { next_level: next, finished_level: finished } = state;
  const chips = AIS.map((name, number) =>
    make("li", {}, make("span", { class: `chip shade-${number + 1}` },
      make("img", { src: `static/ai/${name.toLowerCase()}.svg`, alt: "", width: 48, height: 48 })), name));
  return [
    finished === null ? null : make("p", { class: "done" }, `Level ${finished} is finished.`),
    make("h2", { class: "ask-you" }, "Can you beat four AIs with $10,000 game money?"),
    make("p", { class: "quiet center" },
      "Trade 5 real stocks for 30 days.", make("br"), "Every level brings a new mix from 100 stocks."),
    make("p", { class: "promise center" }, "Nobody sees tomorrow. Not even the AIs."),
    make("ul", { class: "chips" }, chips),
    next === null
      ? make("p", { class: "center" }, finished === null
        ? "No level is open right now. Please come back later."
        : "You finished all open levels. More levels come later.")
      : make("button", { type: "button", class: "go huge", onclick: () => start(next) }, `Play level ${next}`),
    make("p", { class: "small-print" }, ...SMALL_PRINT.map((part) => part.cloneNode?.(true) ?? part), make("br"),
      "Not connected to the AI companies."),
  ];
}
