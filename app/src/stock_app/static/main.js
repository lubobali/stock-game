// Asks the server where the player is, shows the right screen, and sends the clicks.

import { cashAfter } from "./money.js";
import { make } from "./page.js";
import { playButtons, playScreen } from "./play.js";
import { startScreen } from "./start.js";
import { openStock } from "./stock.js";

const at = (id) => document.getElementById(id);
const [screen, buttons, message, dialog] = ["screen", "buttons", "message", "stock"].map(at);

let state = null;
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

function show() {
  const { today } = state;
  document.body.className = today === null ? "at-start" : "at-play";
  if (today === null) {
    screen.replaceChildren(...startScreen(state, (level) => send("start", { level })).filter(Boolean));
    buttons.replaceChildren();
    return;
  }
  const { level, day } = today;
  const orders = () => [...draft].map(([slot, order]) => ({ slot, ...order }));
  screen.replaceChildren(...playScreen(today, draft, (stock) =>
    openStock(dialog, today, draft, stock, (order) => change(stock.slot, order))));
  buttons.replaceChildren(...playButtons(today, draft, {
    next: () => cashAfter(today, draft) >= 0 && send("play", { level, day, orders: orders() }),
    skip: () => send("skip", { level, day }),
  }).filter(Boolean));
}

const lock = (locked) => {
  document.body.toggleAttribute("data-busy", locked);
  screen.inert = buttons.inert = locked;
};

/** Without a `body` it only asks where the player is. An old click gets the real state back. */
async function send(path, body = null) {
  lock(true);
  try {
    const answer = await fetch(`api/${path}`, body === null ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (answer.ok || answer.status === 409) {
      const before = state?.today;
      state = await answer.json();
      draft = new Map();
      show();
      if (before?.day !== state.today?.day) window.scrollTo(0, 0);
      tell(answer.ok ? null : "The game already moved on, maybe in another tab. This is where you are now.");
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
