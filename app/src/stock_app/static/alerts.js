// What jumps up when it gets dangerous, and the heart that breaks. One tap closes it.
// The same words are always on the page too, so nobody needs the movement.

import { joker } from "./ending.js";
import { heart, goalText } from "./hearts.js";
import { money, roundMoney } from "./money.js";
import { make } from "./page.js";

const DAYS_LEFT = 5;
let last = 0;

const place = document.getElementById("alerts");

/** A new day closes the warning of the old one, because its numbers are not true any more. */
export function closeWarning() {
  last += 1;
  place.replaceChildren();
}

/** `next` comes after it, also if it was closed with a tap. */
function show(milliseconds, look, parts, next = null) {
  const mine = ++last;
  const close = () => {
    if (mine !== last) return;
    closeWarning();
    next?.();
  };
  place.replaceChildren(make("div", { class: look, onclick: close }, parts));
  const pop = place.querySelector(".pop");
  // Just above the buttons, wherever they are on this screen.
  if (pop) pop.style.bottom = `${window.innerHeight - document.getElementById("buttons").getBoundingClientRect().top + 12}px`;
  setTimeout(close, milliseconds);
}

const warn = (look, title, text) => show(5_000, `warning ${look}`, [make("i", { class: "edge" }),
  make("div", { class: "pop" }, joker(), make("p", {}, make("b", {}, title), text))]);

/** After a click. `before` is null if the page was just opened. Only the most important warning comes. */
export function warnings(before, { today, hearts, rules }) {
  if (today === null) return;
  const same = before?.today?.game === today.game && before.today.level === today.level;
  const left = (day) => today.last_day - day;
  if (today.close && !(same && before.today.close)) {
    warn("red", `⚠ Danger! Only ${money(today.left)} left`, `Below ${roundMoney(rules.line)} this level is over and you lose a heart.`);
  } else if (same && left(today.day) <= DAYS_LEFT && left(before.today.day) > DAYS_LEFT && !today.goal) {
    warn("yellow", `Only ${left(today.day)} days left`, `You are not at the goal yet: ${goalText(rules)}.`);
  } else if (!same && today.day === 1 && hearts === 1) {
    warn("red", "This is your last heart!", "Lose it, and the game is over. Think twice.");
  }
}

export const noStocks = ({ day }, { first_buy: first }) => warn("yellow", "No stocks, no game!",
  day === 1 ? `Buy stocks for at least ${roundMoney(first)} first. You can't win with cash.`
    : "You need at least one share to go on. You can't win with cash.");

const gameOver = () => show(6_000, "breaking game-over", [make("div", { class: "laugh" }, joker(190)),
  make("p", { class: "over" }, "Game", make("br"), "Over"),
  make("p", { class: "quote" }, "“Ha ha! The market got you this time.”")]);

/** With the last heart the game is over too. */
export function breakHeart(why, over) {
  show(3_800, "breaking", [heart("whole"), heart("half left"), heart("half right"),
    make("p", { class: "say" }, "You lost a heart", make("small", {}, why))], over === "lost" ? gameOver : null);
}
