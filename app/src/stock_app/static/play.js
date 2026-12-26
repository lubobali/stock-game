// The main screen of a level: money, the race against the AI bots, and the five stocks.

import { dateText } from "./long_chart.js";
import { dangerBar, goalLine, heartsRow } from "./hearts.js";
import { cashAfter, change, direction, money, roundMoney } from "./money.js";
import { make, tip } from "./page.js";
import { questionScreen } from "./joker.js";
import { smallPrint } from "./start.js";

export const PLACES = ["1st", "2nd", "3rd", "4th", "5th"];

function moneyBox(state, draft) {
  const { today, rules } = state;
  const cash = cashAfter(today, draft);
  return make("section", { class: today.close ? "money in-danger" : "money", "aria-label": "Your money" },
    make("p", { class: "day between" },
      make("b", {}, `Level ${today.level}, day ${today.day} of ${today.last_day}`),
      make("span", {}, make("span", { class: "quiet" }, "Today: "), make("b", { id: "date" }, dateText(today.date)))),
    heartsRow("Your game money", state),
    make("p", { class: "between" },
      make("strong", { id: "total", class: "total" }, money(today.total)),
      make("b", { class: direction(today.profit) }, change(today.profit))),
    dangerBar(today, rules),
    make("p", { class: "split" },
      make("span", {}, make("span", { class: "quiet" }, "Cash "), make("b", { id: "cash" }, money(cash))),
      make("span", {}, make("span", { class: "quiet" }, "In stocks "), make("b", { id: "in-stocks" }, money(today.total - cash)))));
}

function race(today, scores) {
  const [ask, line] = tip("The race",
    "Everybody's money at today's prices. The AI bots played this level before. They got the same clues, but no names and no dates, and they never saw anybody else's money.");
  return make("section", { "aria-label": "The race" },
    make("p", { class: "race-title quiet" }, make("span", {}, "You against the AI bots"), ask,
      make("button", { type: "button", class: "to-scores", onclick: scores }, make("span", {}, "My scores ›"))), line,
    make("ol", { class: "race" }, today.race.map(({ name, total, place }) =>
      make("li", { class: name === "You" ? "you" : null },
        make("i", {}, PLACES[place - 1]), make("b", {}, name), make("span", {}, roundMoney(total))))));
}

function ownLine(stock, order) {
  if (order) return make("span", { class: "order" }, `${order.side === "buy" ? "Buy" : "Sell"} ${order.shares} today`);
  if (stock.shares === 0) return make("span", { class: "quiet" }, "No shares");
  return make("span", {}, make("span", { class: "owned" }, `You own ${stock.shares}`), " ",
    make("span", { class: direction(stock.profit) }, change(stock.profit)));
}

/** The dollars under the price: what one share won or lost since yesterday. */
const row = (stock, order, open) =>
  make("li", {}, make("button", { type: "button", class: stock.shares > 0 ? "row own" : "row", onclick: () => open(stock) },
    make("span", { class: "name" }, make("b", {}, stock.name), ownLine(stock, order)),
    make("span", { class: "price" }, make("b", {}, money(stock.price)),
      make("span", { class: direction(stock.moved) }, change(stock.moved))),
    make("span", { class: "to-trade" }, stock.shares > 0 ? "Trade" : "Buy")));

/** The money and the goal are on every screen of a level. */
export const withMoney = (state, draft, parts) => [moneyBox(state, draft), goalLine(state.today), ...parts];

export const playScreen = (state, draft, { open, scores }, { today } = state) => withMoney(state, draft, [
  race(today, scores),
  make("p", { class: "same-stocks between" },
    make("b", {}, `Level ${today.level}: same 5 stocks all ${today.last_day} days`),
    today.practice ? make("span", { class: "quiet" }, "Practice: seen before") : null),
  make("ul", { class: "stocks", "aria-label": "The five stocks" },
    today.stocks.map((stock) => row(stock, draft.get(stock.slot), open))),
]);

function draftText({ today }, draft) {
  const missing = -cashAfter(today, draft);
  if (missing > 0) return `These orders cost ${money(missing)} more than you have. Change one of them.`;
  const count = draft.size;
  return count === 0 ? null : `${count} ${count === 1 ? "order waits" : "orders wait"} for "Next day". Not saved yet.`;
}

/** Skipping is off while orders wait, so they are never lost by accident. */
export function playButtons(state, draft, { next, skip }) {
  const { today } = state;
  const left = today.last_day - today.day;
  const text = draftText(state, draft);
  return [
    text === null ? null : make("p", { id: "draft", class: "draft" }, text),
    make("div", { class: "pair" },
      today.skip < 2 ? null : make("button", { type: "button", class: "ghost", disabled: draft.size > 0, onclick: skip }, `Skip ${today.skip} days`),
      make("button", { type: "button", class: "go", disabled: cashAfter(today, draft) < 0, onclick: next },
        left === 1 ? "Finish the level" : "Next day")),
    smallPrint(),
  ];
}
