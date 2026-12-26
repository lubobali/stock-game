// "Help me solve it": what the numbers mean, and a question of the same kind, solved with made-up numbers.

import { make } from "./page.js";
import { HEAD, does, shown } from "./question.js";

const MEANS = {
  today: "how much the price changed since the last trading day.",
  week: "how much the price changed in the last 7 days.",
  month: "how much the price changed in the last month.",
  year: "how much the price changed in the last year.",
  calm: "how much the price goes up or down on a normal day. A small number is a calm stock.",
  high: "how far the price is below its highest price of the last year. 0% is right at the top.",
  busy: "how many shares were traded today. 1.0x is a normal day, 2.0x is twice as many.",
  mine: "your shares, times what one share won or lost today.",
};
// Made up. The first two are negative wherever a number can be.
const SIZES = {
  today: [-21, -6, 12], week: [-32, -9, 15], month: [-74, -21, 46], year: [-155, -43, 240],
  calm: [8, 14, 25], high: [10, 60, 180], busy: [6, 11, 24], mine: [-2_400, -600, 3_100],
};

/** Three made-up stocks for exactly these clues. Stock B is the answer. */
export function example(clues) {
  const [first, second] = clues;
  const fits = ({ number, look }, yes) => SIZES[number][(look === "rose") === yes ? 2 : 1];
  const [low, middle, high] = SIZES[(second ?? first).number];
  if (!second) return first.look === "lowest" ? { A: [middle], B: [low], C: [high] } : { A: [middle], B: [high], C: [low] };
  // C would win with the second number alone, but it is not in the group.
  const last = { lowest: [high, middle, low], highest: [low, high, 2 * high] }[second.look]
    ?? [fits(second, false), fits(second, true), fits(second, true)];
  return { A: [fits(first, true), last[0]], B: [fits(first, true), last[1]], C: [fits(first, false), last[2]] };
}

const step = (number, question, answer) => make("li", {}, `${number}. ${question} `, make("b", {}, answer));

export function helpBox({ clues }) {
  const [first, second] = clues;
  const rows = Object.entries(example(clues));
  const steps = second
    ? [step(1, `Which stocks ${does(first)}?`, "A and B."), step(2, `Which of these two ${does(second)}?`, "B.")]
    : [step(1, `Which stock ${does(first)}?`, "B.")];
  return make("div", { class: "helpbox" },
    clues.map(({ number }) => make("p", {}, make("b", {}, `${HEAD[number]}: `), MEANS[number])),
    make("table", {}, make("caption", {}, "An example with made-up numbers"),
      make("thead", {}, make("tr", {}, make("th", { scope: "col" }, "Stock"), clues.map(({ number }) => make("th", { scope: "col" }, HEAD[number])))),
      make("tbody", {}, rows.map(([slot, values]) => make("tr", { class: slot === "B" ? "answer" : null },
        make("th", { scope: "row" }, slot), values.map((value, place) => {
          const [text, look] = shown(clues[place].number, value);
          return make("td", { class: look }, text);
        }))))),
    make("ol", {}, steps));
}
