// What a player did with each stock. The result page and My scores both use it.

import { change, direction, whole } from "./money.js";
import { make } from "./page.js";

const times = (count, one, more) => `${whole(count)} ${count === 1 ? one : more}`;

function story({ trades, bought, sold, left }) {
  if (trades === 0) return "Not traded";
  const end = left > 0 ? `, kept ${whole(left)} to the end` : "";
  return `${times(trades, "trade", "trades")}: bought ${whole(bought)}, sold ${whole(sold)}${end}`;
}

export const stockList = (stocks) =>
  make("ul", { class: "card traded", "aria-label": "Stocks" }, stocks.map((stock) =>
    make("li", {},
      make("p", { class: "between" }, make("b", {}, stock.name),
        make("b", { class: direction(stock.profit) }, change(stock.profit))),
      make("p", { class: "quiet small" }, story(stock),
        stock.levels > 1 ? ` (${stock.levels} levels)` : null))));
