// "Why did I lose?": the player asks, and the Joker looks at the game and answers.

import { joker } from "./ending.js";
import { make } from "./page.js";

const STEPS = { look_at_trades: "Looked at your game", find_similar_example: "Searched the old examples" };
export const CHECKED = "Written by AI. Our code checked every number.";

/** `ask` brings the answer, or null. Everything else on the page works while the Joker thinks. */
export function coachBox(ask, question = "Why did I lose?") {
  const answer = make("div", { class: "answered", "aria-live": "polite" });
  const button = make("button", {
    type: "button", class: "bubble mine", onclick: async () => {
      button.disabled = true;
      answer.replaceChildren(make("p", { class: "quiet" }, "The Joker looks at your game..."));
      const found = await ask();
      if (found === null) {
        button.disabled = false;
        answer.replaceChildren(make("p", { class: "quiet" }, "No answer now. Please ask again."));
        return;
      }
      answer.replaceChildren(
        make("ul", { class: "steps quiet" }, found.steps.map((step) => make("li", {}, make("b", { class: "up" }, "✓ "), STEPS[step]))),
        make("div", { class: "says-it" }, joker(44), make("div", { class: "bubble" }, make("p", {}, found.text),
          found.tip ? make("p", { class: "tip" }, make("b", {}, "Tip: "), found.tip) : null,
          found.ai ? make("p", { class: "quiet small" }, CHECKED) : null)));
      answer.scrollIntoView({ block: "center" });
    },
  }, question);
  return make("section", { class: "coach", "aria-label": "The coach" }, button, answer);
}
