// The three clues of a stock. Each has one line that says what it can tell you, never what to do.

import { money } from "./money.js";
import { make } from "./page.js";

function yearClue({ low, high }, price) {
  const text = "Near the low can mean a cheap price, or a company in trouble. Press MAX to see the long story.";
  if (low === high) return ["Price in the last year", "Flat", text];
  const place = ((price - low) / (high - low)) * 100;
  const dot = make("i");
  dot.style.left = `${place}%`;
  return ["Price in the last year", place < 33 ? "Near the low" : place > 67 ? "Near the high" : "In the middle", text,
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
