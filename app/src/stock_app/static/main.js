// Asks the server where the player is, shows the right screen, and sends the clicks.

import { breakHeart, closeWarning, warnings } from "./alerts.js";
import { extra, post } from "./asking.js";
import { behindScreen } from "./behind.js";
import { endingCard } from "./ending.js";
import { cashAfter } from "./money.js";
import { make } from "./page.js";
import { answerButton, questionScreen, rightScreen, wrongScreen } from "./joker.js";
import { playButtons, playScreen, withMoney } from "./play.js";
import { resultScreen } from "./result.js";
import { scoresScreen } from "./scores.js";
import { nextText, smallPrint, startScreen } from "./start.js";
import { openStock } from "./stock.js";
import { whyLost } from "./verdict.js";

const at = (id) => document.getElementById(id);
const [screen, buttons, message, dialog] = ["screen", "buttons", "message", "stock"].map(at);

let state = null;
let view = "home"; // Or "game", "result", "scores" and "behind". Only the server knows where the player is.
let seen = null; // The state that the player last saw in the level, for the warnings.
let draft = new Map(); // The orders of today. The server gets them with "Next day".
let chosen = null; // The stock that was tapped as the answer to the Joker.
let solved = null; // The question that was just answered, until "Now trade".

function tell(text, again = null) {
  message.hidden = text === null;
  message.replaceChildren(...(text === null ? [] : [text]),
    ...(again === null ? [] : [make("button", { type: "button", class: "ghost", onclick: again }, "Try again")]));
}

const nameOf = ({ stocks }, wanted) => stocks.find(({ slot }) => slot === wanted).name;

function change(slot, order) {
  if (order === null) draft.delete(slot);
  else draft.set(slot, order);
  show();
}

/** The focus stays on the stock, for a player with a keyboard. */
function choose(slot) {
  chosen = slot;
  show();
  screen.querySelector('.answer[aria-pressed="true"]').focus();
}

/** Puts these parts on the page. A new page starts at its top. */
function put(name, look, parts, below) {
  const moved = view !== name;
  view = name;
  document.body.className = look;
  screen.replaceChildren(...parts.filter(Boolean));
  buttons.replaceChildren(...below.filter(Boolean));
  if (moved) window.scrollTo(0, 0);
}

/** The next level, or level 1 of a new game. Only the server knows which. */
const start = () => send("start", { game: state.next_game, step: state.next_step });
/** Back to the level. The player may have gone on in another window, so it asks for the newest day. */
const goOn = async () => { await send("state"); window.scrollTo(0, 0); };

function show() {
  const { today } = state;
  if (today === null || view !== "game") {
    put("home", "at-start", startScreen(state, { start, goOn, scores: () => openScores(), behind: openBehind }), []);
    return;
  }
  const { game, step, day } = today;
  const orders = () => [...draft].map(([slot, order]) => ({ slot, ...order }));
  const open = (stock) => openStock(dialog, today, draft, stock, (order) => change(stock.slot, order));
  if (solved) {
    const trade = () => { solved = null; show(); window.scrollTo(0, 0); };
    const ask = () => extra(post("why", { game, step, day }));
    put("game", "at-play", withMoney(state, draft, solved.missed ? wrongScreen(solved, state.hearts, ask) : rightScreen(solved)),
      [make("div", { class: "pair" }, make("button", { type: "button", class: "go", onclick: trade }, "Now trade")), smallPrint()]);
    return;
  }
  if (today.question) {
    put("game", "at-play", withMoney(state, draft, questionScreen(today, chosen, choose)),
      [make("div", { class: "pair" }, answerButton(today, chosen, (slot) => send("answer", { game, step, day, slot }))), smallPrint()]);
    return;
  }
  put("game", "at-play", playScreen(state, draft, { open, scores: () => openScores() }), playButtons(state, draft, {
    next: () => cashAfter(today, draft) >= 0 && send("play", { game, step, day, orders: orders() }),
    skip: () => send("skip", { game, step, day }),
  }));
}

/** The old example of the Joker, and then the words of the AI about it. Nobody waits for them. */
async function findExample(mine, { game, step, day }) {
  const draw = () => solved === mine && view === "game" && show();
  mine.example = await extra(fetch(`api/example?${new URLSearchParams({ game, step, day })}`));
  draw();
  if (mine.example === null) return;
  mine.ai = (await extra(post("explain", { game, step, day })))?.text ?? null;
  draw();
}

/** The big button of the result and of My scores: play on. */
function onward() {
  const { today, next_level: next } = state;
  if (today !== null) return make("button", { type: "button", class: "go", onclick: goOn }, `Continue level ${today.level}`);
  if (next !== null) return make("button", { type: "button", class: "go", onclick: start }, nextText(state));
  return make("button", { type: "button", class: "go", onclick: goHome }, "Home");
}

/** A page that only reads. If it does not load, the player stays here and can try again. */
async function read(path, draw) {
  lock(true);
  try {
    const answer = await fetch(`api/${path}`);
    if (!answer.ok) throw new Error(`status ${answer.status}`);
    draw(await answer.json());
    tell(null);
  } catch {
    tell("This page did not load. Your saved days are safe.", () => read(path, draw));
  } finally {
    lock(false);
  }
}

const openScores = (game = null) => read(game === null ? "scores" : `scores?game=${game}`, (scores) => put("scores", "at-scores",
  scoresScreen(scores, { open: (step) => openResult(scores.game, step), openGame: openScores, goOn }), [make("div", { class: "pair" }, onward()), smallPrint()]));

const openBehind = () => read("behind", (all) => put("behind", "at-behind", behindScreen(all), [make("div", { class: "pair" }, onward()), smallPrint()]));

/** `now`: this try has just ended, so a heart breaks, and the game may be over. */
const openResult = (game, step, now = false) => read(`result?${new URLSearchParams({ game, step })}`, (result) => {
  put("result", "at-scores", [now ? endingCard(state) : null, ...resultScreen(result, state.rules, {
    next: now && !state.over ? state.next_level : null, ask: () => extra(post("coach", { game, step })),
  })],
    [make("div", { class: "pair" }, make("button", { type: "button", class: "ghost", onclick: () => openScores(game) }, "My scores"), onward()), smallPrint()]);
  if (now && result.passed === false) breakHeart(whyLost(result, state.rules), state.over);
});

function goHome() {
  if (state === null) return;
  view = "home";
  tell(null);
  show();
  window.scrollTo(0, 0);
}
at("home").addEventListener("click", goHome);

const lock = (locked) => {
  document.body.toggleAttribute("data-busy", locked);
  screen.inert = buttons.inert = locked;
};

/** Without a `body` it only asks where the player is. An old click gets the real state back.

    Orders that wait stay only if nothing was sent and the day is still the same. */
async function send(path, body = null) {
  lock(true);
  try {
    const answer = await (body === null ? fetch(`api/${path}`) : post(path, body));
    if (answer.ok || answer.status === 409) {
      const old = state;
      const before = old?.today;
      state = await answer.json();
      const same = before?.game === state.today?.game && before?.step === state.today?.step && before?.day === state.today?.day;
      if (body !== null || !same) draft = new Map();
      if (!same) closeWarning();
      chosen = null;
      solved = answer.ok && path === "answer" && state.today ? {
        question: before.question, name: nameOf(before, body.slot), told: state.today.solved,
        missed: state.today.missed, names: Object.fromEntries(before.stocks.map(({ slot, name }) => [slot, name])),
      } : null;
      view = old === null ? "home" : "game"; // The link opens the home page.
      show();
      if (old === null) return tell(null);
      const last = seen;
      seen = state;
      if (solved && !solved.missed) findExample(solved, before);
      if (before?.day !== state.today?.day || path === "answer") window.scrollTo(0, 0);
      tell(answer.ok ? null : "The game already moved on, maybe in another tab. This is where you are now.");
      if (before && state.game === before.game && state.finished_step === before.step) await openResult(before.game, before.step, true);
      else if (solved?.missed) breakHeart("Your answer to the Joker was wrong.", null);
      else warnings(last, state);
    } else if (answer.status === 422) {
      const { message: why } = await answer.json();
      tell(why ?? "This is not possible. Nothing was saved.");
    } else if (answer.status === 401) {
      tell("Please log in again.", () => window.location.reload());
    } else {
      throw new Error(`status ${answer.status}`);
    }
  } catch {
    // Maybe it was saved and only the answer got lost, so we ask where the player is.
    tell("No answer from the game. Your saved days are safe.", () => send("state"));
  } finally {
    lock(false);
  }
}

send("state");

// The light bulbs of the sign: always a whole number of them, so the last one never sits on the first.
const line = document.querySelector(".bulbs rect");
new ResizeObserver(() => {
  const length = line.getTotalLength();
  if (length) line.style.strokeDasharray = `0 ${length / Math.round(length / 18)}`;
}).observe(document.getElementById("sign"));
