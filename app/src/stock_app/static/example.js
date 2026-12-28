// After a right answer: a similar moment from the past, and what happened next.

import { exampleChart } from "./chart.js";
import { CHECKED } from "./coach.js";
import { direction, tenths } from "./money.js";
import { make } from "./page.js";

const month = new Intl.DateTimeFormat("en-US", { month: "long", year: "numeric", timeZone: "UTC" });

const card = (...parts) => make("section", { class: "card similar", "aria-label": "From the past" }, ...parts,
  make("p", {}, make("b", {}, "This time it can go differently."), " You decide what to buy."));

/** The text of the AI, or our own. While the AI writes, there is a short line. */
const words = (own, ai) => ai === undefined ? [make("p", { class: "quiet" }, "The Joker writes...")]
  : ai === null ? [make("p", {}, own)]
  : [make("p", {}, ai), make("p", { class: "quiet small" }, CHECKED)];

/** `example` is undefined while it is on its way, and null if nothing is similar. `ai` too. */
export function exampleCard(example, ai) {
  if (example === undefined) return card(make("p", { class: "quiet" }, "I look for a similar moment in the past..."));
  if (example === null) return card(make("p", {}, "I found no moment in the past that looked like this one."));
  const { name, date, after, prices, text } = example;
  return card(
    make("h2", {}, "This looked similar in the past"),
    make("div", { class: "old-one" },
      make("p", { class: "between wrap" }, make("b", {}, `${name}, ${month.format(new Date(date))}`),
        make("b", { class: direction(after) }, `${tenths(after)} in 10 days`)),
      exampleChart(prices),
      make("p", { class: "between quiet small" }, make("span", {}, "10 days before"), make("span", {}, "That day"), make("span", {}, "10 days after"))),
    words(text, ai));
}
