// The first screen: what the game is, and one big button.

import { endingCard } from "./ending.js";
import { change, roundMoney, whole } from "./money.js";
import { chip, make } from "./page.js";

const AIS = ["ChatGPT", "Claude", "Grok", "DeepSeek"];

/** Below the buttons of every screen. The home screen says it completely. */
export const smallPrint = () => make("p", { class: "small-print" }, "Just a game. No real money. Not financial advice.");

const how = ({ hearts, line, bots }) => [
  "Every level is 30 days with a new $10,000.",
  `On day 30 you must be ahead of so many bots: ${bots.map((count, place) => `${count} in level ${place + 1}`).join(", ")}. The same money is not ahead.`,
  "On day 4, 11 and 21 the Joker asks one question about your 5 stocks. One stock is right.",
  `You have ${hearts} lives. A wrong answer costs one, but you keep your stocks and the level goes on.`,
  `You also lose one with less than ${roundMoney(line)} on any day, or with too few bots behind you on day 30. Then you play the same level again, with other stocks and a new $10,000. The danger line does not stop the bots.`,
  `Pass ${bots.length} levels and you win.`,
  "It is training on real history. You see every price since December 2016 up to today in the game, never a later one.",
  "The AI bots got the same clues, and the older prices only per week and per month. They got no names and no dates.",
  "An AI bot may still remember old prices, and so may you. Looking them up is allowed, but then you learn less.",
  `No lives left: Game Over. A new game gives you ${hearts} new lives, and stocks you have not seen, as long as there are any.`,
  "Some stocks and weeks come back in another level.",
  "It is practice. Winning here is no promise for real money.",
];

/** After a lost life it is the same level again. */
export const nextText = ({ over, again, next_level: next }) => (
  over ? "New game" : again ? `Try level ${next} again` : `Play level ${next}`);

function bigButton(state, { start, goOn }) {
  const { today, next_level: next } = state;
  if (today !== null) return make("button", { type: "button", class: "go huge", onclick: goOn }, `Continue level ${today.level}`);
  if (next !== null) return make("button", { type: "button", class: "go huge", onclick: start }, nextText(state));
  return make("p", { class: "center" }, "No level is open right now. Please come back later.");
}

const scoresButton = (scores, open) => make("button", { type: "button", class: "ghost wide", onclick: open },
  scores === null ? "My scores" : scoresText(scores));
const scoresText = ({ tries, profit }) => `My scores: ${change(profit)} in ${tries} ${tries === 1 ? "try" : "tries"}`;

const fact = (number, text) => make("li", {}, make("b", {}, whole(number)), " ", make("span", {}, text));

/** Counted from the saved answers of the bots, so nothing here is written by hand. */
const reallyPlayed = ({ bot_games: games, answers }) => make("section", { class: "really", "aria-label": "The bots already played" },
  make("h3", {}, "The bots already played"),
  make("ul", {}, fact(games, "full 30-day games"), fact(answers, "real AI answers"), fact(0, "made-up scores")),
  make("p", {}, "Every answer is saved. Now it is your turn."));

export function startScreen(state, { start, goOn, scores, behind }) {
  const ending = endingCard(state);
  return [
    ending ?? (state.over || state.scores === null || state.today !== null ? null : make("p", { class: "done" }, `${state.scores.passed} of ${state.rules.bots.length} levels passed.`)),
    ending ? bigButton(state, { start, goOn }) : null, // At once in sight
    make("h2", { class: "ask-you" }, "Can you beat four AI bots with $10,000 game money?"),
    make("p", { class: "quiet center" },
      `${state.rules.bots.length} levels, ${state.rules.hearts} lives.`, make("br"), "Every level: 5 real stocks for 30 days."),
    make("p", { class: "promise center" },
      ...(state.stocks ? [make("b", { class: "how-many" }, `${state.stocks} real US stocks in the game`)] : []), "Real prices from the past, one day at a time."),
    make("ul", { class: "chips" }, AIS.map((name) => make("li", {}, chip(name), name))),
    ending ? null : bigButton(state, { start, goOn }),
    state.answers ? reallyPlayed(state) : null,
    state.scores === null && state.game === 1 ? null : scoresButton(state.scores, scores),
    make("button", { type: "button", class: "ghost wide", onclick: behind }, "Behind the game"),
    make("details", { class: "how" }, make("summary", {}, "How it works"), make("ul", {}, how(state.rules).filter(Boolean).map((text) => make("li", {}, text)))),
    make("p", { class: "small-print" }, "Just a game. No real money. ", make("br"),
      "Past prices only. Not financial advice. ", make("br"), "Not connected to the AI companies."),
  ];
}
