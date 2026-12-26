// The first screen: what the game is, and one big button.

import { endingCard } from "./ending.js";
import { goalText } from "./hearts.js";
import { change, roundMoney } from "./money.js";
import { chip, make } from "./page.js";

const AIS = ["ChatGPT", "Claude", "Grok", "DeepSeek"];

export const SMALL_PRINT = [
  "Just a game. No real money. ", make("br"), "Past prices only. Not financial advice.",
];

const how = ({ hearts, line, bots, profit, first_buy: first }) => [
  `You have ${hearts} hearts. The goal of every level: ${goalText({ bots, profit })}. If you miss it, you lose a heart.`,
  `Below ${roundMoney(line)} on any day the level ends at once, and you lose a heart. The bots have no danger line.`,
  first === 0 ? null : `No stocks, no game: on day 1 you buy stocks for at least ${roundMoney(first)}, and later you always own at least one share. The bots could wait with cash.`,
  "It is training on real history. You see every price since December 2016 up to today in the game, never a later one.",
  "The AI bots got the same clues, and the older prices only per week and per month. They got no names and no dates.",
  "An AI bot may still remember old prices, and so may you. Looking them up is allowed, but then you learn less.",
  `No hearts left: Game Over. A new game gives you ${hearts} new hearts, and levels you have not seen, as long as there are any.`,
  "Some stocks and weeks come back in another level.",
  "It is practice. Winning here is no promise for real money.",
];

function bigButton({ today, over, next_level: next }, { start, goOn }) {
  if (today !== null) return make("button", { type: "button", class: "go huge", onclick: goOn }, `Continue level ${today.level}`);
  if (next !== null) return make("button", { type: "button", class: "go huge", onclick: start }, over ? "New game" : `Play level ${next}`);
  return make("p", { class: "center" }, "No level is open right now. Please come back later.");
}

const scoresButton = (scores, open) => make("button", { type: "button", class: "ghost wide", onclick: open },
  scores === null ? "My scores" : scoresText(scores));
const scoresText = ({ levels, profit }) => (
    `My scores: ${change(profit)} in ${levels} finished ${levels === 1 ? "level" : "levels"}`);

export function startScreen(state, { start, goOn, scores }) {
  const finished = state.finished_level;
  return [
    state.over ? endingCard(state) : finished === null ? null : make("p", { class: "done" }, `Level ${finished} is finished.`),
    state.over ? bigButton(state, { start, goOn }) : null, // At once in sight
    make("h2", { class: "ask-you" }, "Can you beat four AI bots with $10,000 game money?"),
    make("p", { class: "quiet center" },
      "Every level: 5 real stocks for 30 days.", make("br"), "Next level: a new mix of 5, picked from 100."),
    make("p", { class: "promise center" }, "Real prices from the past, one day at a time."),
    make("ul", { class: "chips" }, AIS.map((name) => make("li", {}, chip(name), name))),
    state.over ? null : bigButton(state, { start, goOn }),
    state.scores === null && state.game === 1 ? null : scoresButton(state.scores, scores),
    make("details", { class: "how" }, make("summary", {}, "How it works"), make("ul", {}, how(state.rules).filter(Boolean).map((text) => make("li", {}, text)))),
    make("p", { class: "small-print" }, ...SMALL_PRINT.map((part) => part.cloneNode?.(true) ?? part), make("br"),
      "Not connected to the AI companies."),
  ];
}
