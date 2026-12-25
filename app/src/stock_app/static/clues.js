// The three clues of a stock. Each has one line that says what it can tell you, never what to do.

import { money } from "./money.js";
import { make } from "./page.js";

function yearClue({ low, high }, price) {
  if (low === high) return ["Price in the last year", "Flat", "The price was the same for the whole last year."];
  const place = ((price - low) / (high - low)) * 100;
  const [word, third] = place < 100 / 3 ? ["Near the low", "lower"]
    : place > 200 / 3 ? ["Near the high", "upper"]
      : ["In the middle", "middle"];
  const text = `Today's price is in the ${third} third between the low and the high. This does not say why. Press MAX to see the long story.`;
  const dot = make("i");
  dot.style.left = `${place}%`;
  return ["Price in the last year", word, text,
    make("div", { class: "bar", "aria-hidden": "true" }, dot),
    make("p", { class: "ends between" }, make("span", {}, `Low ${money(low)}`), make("span", {}, `High ${money(high)}`))];
}

function activityText(value) {
  if (value === null) return "N/A";
  const times = `${(value / 100).toFixed(1)}x`;
  if (value >= 110) return `${times} busier than normal`;
  return value > 90 ? "Like a normal day" : `Quiet, ${times} of normal`;
}

const RISK = { low: "Low", medium: "Medium", high: "High" };

export const clueList = ({ clues, price }) =>
  make("ul", { class: "clues" }, [
    yearClue(clues, price),
    ["Activity", activityText(clues.activity), "A very busy day often means big news. The price can jump up or down."],
    ["Risk", `${RISK[clues.risk_word]}: moves ${(clues.risk / 100).toFixed(1)}% a day`, "Bigger moves can win more money, but also lose more."],
  ].map(([name, value, text, ...picture]) =>
    make("li", {}, make("p", { class: "between" }, make("span", {}, name), make("b", {}, value)), picture,
      make("p", { class: "tells" }, text))));
