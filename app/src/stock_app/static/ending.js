// The end of a game: no hearts left, or all levels finished with a heart left.

import { hearts } from "./hearts.js";
import { change, direction } from "./money.js";
import { make } from "./page.js";

export const joker = (size = 78) => make("img", { src: "static/joker.svg", alt: "", width: size, height: Math.round(size * 0.94) });

/** On the page after the last level, and on the home screen until a new game starts. */
export function endingCard({ over, hearts: left, rules, scores }) {
  if (over === null) return null;
  if (over === "old") return make("section", { class: "card center", "aria-label": "The end of this game" },
    make("h2", {}, "The game has new rules"), make("p", {}, "Your old games stay in My scores. Start a new game with the Joker."));
  const { levels, profit } = scores;
  const lost = over === "lost";
  return make("section", { class: `card center ending ${over}`, "aria-label": "The end of this game" },
    make("h2", { class: "sign-text" }, lost ? "Game Over" : "You survived!"),
    lost ? joker(96) : hearts(left, rules.hearts),
    make("p", {}, make("b", {}, lost ? `You lost your last heart in level ${levels}.` : `All ${levels} levels, and you still have ${left} of ${rules.hearts} hearts.`)),
    make("p", {}, make("span", { class: "quiet" }, "All levels of this game: "), make("b", { class: direction(profit) }, change(profit))),
    make("p", { class: "quiet small" }, `A new game gives you ${rules.hearts} new hearts, and levels you have not seen, as long as there are any.`));
}
