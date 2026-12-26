// Asks the server where the player is, shows the right screen, and sends the clicks.

import { breakHeart, closeWarning, noStocks, warnings } from "./alerts.js";
import { endingCard } from "./ending.js";
import { cashAfter, missingStocks } from "./money.js";
import { make } from "./page.js";
import { playButtons, playScreen } from "./play.js";
import { resultScreen, whyLost } from "./result.js";
import { scoresScreen } from "./scores.js";
import { SMALL_PRINT, startScreen } from "./start.js";
import { openStock } from "./stock.js";

const at = (id) => document.getElementById(id);
const [screen, buttons, message, dialog] = ["screen", "buttons", "message", "stock"].map(at);

let state = null;
let view = "game"; // Or "home", "result" and "scores". Only the server knows where the player is.
let draft = new Map(); // The orders of today. The server gets them with "Next day".

function tell(text, again = null) {
  message.hidden = text === null;
  message.replaceChildren(...(text === null ? [] : [text]),
    ...(again === null ? [] : [make("button", { type: "button", class: "ghost", onclick: again }, "Try again")]));
}

function change(slot, order) {
  if (order === null) draft.delete(slot);
  else draft.set(slot, order);
  show();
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
const start = () => send("start", { game: state.next_game, level: state.next_level });
/** Back to the level. The player may have gone on in another window, so it asks for the newest day. */
const goOn = async () => { await send("state"); window.scrollTo(0, 0); };

function show() {
  const { today } = state;
  if (today === null || view !== "game") {
    put("home", "at-start", startScreen(state, { start, goOn, scores: () => openScores() }), []);
    return;
  }
  const { game, level, day } = today;
  const orders = () => [...draft].map(([slot, order]) => ({ slot, ...order }));
  const open = (stock) => openStock(dialog, today, draft, stock, (order) => change(stock.slot, order));
  const ready = () => { const missing = missingStocks(today, draft, state.rules); if (missing) noStocks(today, state.rules); return !missing; };
  put("game", "at-play", playScreen(state, draft, {
    open, scores: () => openScores(), answer: (slot) => send("answer", { game, level, day, slot }),
  }), playButtons(state, draft, {
    next: () => cashAfter(today, draft) >= 0 && ready() && send("play", { game, level, day, orders: orders() }),
    skip: () => ready() && send("skip", { game, level, day }),
  }));
}

/** The big button of the result and of My scores: play on. */
function onward() {
  const { today, over, next_level: next } = state;
  if (today !== null) return make("button", { type: "button", class: "go", onclick: goOn }, `Continue level ${today.level}`);
  if (next !== null) return make("button", { type: "button", class: "go", onclick: start }, over ? "New game" : `Play level ${next}`);
  return make("button", { type: "button", class: "go", onclick: goHome }, "Home");
}

const smallPrint = () => make("p", { class: "small-print" }, ...SMALL_PRINT.map((part) => part.cloneNode?.(true) ?? part));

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
  scoresScreen(scores, { open: (level) => openResult(scores.game, level), openGame: openScores, goOn }), [make("div", { class: "pair" }, onward()), smallPrint()]));

/** `now`: this level has just ended, so its heart breaks, and the game may be over. */
const openResult = (game, level, now = false) => read(`result?${new URLSearchParams({ game, level })}`, (result) => {
  put("result", "at-scores", [now ? endingCard(state) : null, ...resultScreen(result, state.rules)],
    [make("div", { class: "pair" }, make("button", { type: "button", class: "ghost", onclick: () => openScores(game) }, "My scores"), onward()), smallPrint()]);
  if (now && result.kept === false) breakHeart(whyLost(result, state.rules), state.over);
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
    const answer = await fetch(`api/${path}`, body === null ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (answer.ok || answer.status === 409) {
      const old = state;
      const before = old?.today;
      state = await answer.json();
      const same = before?.game === state.today?.game && before?.level === state.today?.level && before?.day === state.today?.day;
      if (body !== null || !same) draft = new Map();
      if (!same) closeWarning();
      view = "game";
      show();
      if (before?.day !== state.today?.day) window.scrollTo(0, 0);
      tell(answer.ok ? null : "The game already moved on, maybe in another tab. This is where you are now.");
      if (before && state.game === before.game && state.finished_level === before.level) await openResult(before.game, before.level, true);
      else warnings(old, state);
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
