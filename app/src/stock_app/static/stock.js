// One stock, opened: every price up to today, the three clues, and buy or sell.

import { clueList } from "./clues.js";
import { dateText, longChart } from "./long_chart.js";
import { money } from "./money.js";
import { tradeBar } from "./order.js";
import { make } from "./page.js";

/** The server sends only the prices up to today of the game. */
async function getHistory({ game, level, day }, { slot }) {
  const answer = await fetch(`api/history?${new URLSearchParams({ game, level, day, slot })}`);
  if (!answer.ok) throw new Error(`status ${answer.status}`);
  return answer.json();
}

/** The chart comes a moment later. Everything else works without it. */
function chartPart(today, stock, price) {
  const line = make("p", { class: "moved" });
  const place = make("div", { class: "chart-place" });
  let chart = null;
  async function load() {
    place.replaceChildren(make("p", { class: "quiet center waiting" }, "Loading the prices..."));
    try {
      const history = await getHistory(today, stock);
      if (!place.isConnected) return; // Closed already.
      chart = longChart(stock.name, history, price, line);
      place.replaceChildren(...chart.parts);
      chart.show();
    } catch (problem) {
      console.warn("no chart:", problem);
      chart = null;
      place.replaceChildren(make("div", { class: "waiting center" }, make("p", {}, "The chart did not load. You can still trade."),
        make("button", { type: "button", class: "ghost", onclick: load }, "Try again")));
    }
  }
  return { parts: [line, place], load, remove: () => chart?.remove() };
}

const chartMaker = () => make("p", { class: "maker quiet center" }, "Small bars: how many shares people traded. Charts by ",
  make("a", { href: "https://www.tradingview.com/", target: "_blank", rel: "noopener" }, "TradingView"));

export function openStock(dialog, today, draft, stock, save) {
  const price = make("strong", { class: "now" }, money(stock.price));
  const chart = chartPart(today, stock, price);
  dialog.replaceChildren(
    make("p", { class: "when between" },
      make("span", {}, make("b", {}, `Level ${today.level}, day ${today.day} of ${today.last_day}`),
        make("span", {}, make("span", { class: "quiet" }, "Today: "), make("b", {}, dateText(today.date)))),
      make("span", {}, make("span", { class: "quiet" }, "Your game money"), make("b", {}, money(today.total)))),
    make("section", { class: "open" },
      make("div", { class: "past" },
        make("div", { class: "between" }, make("h2", { id: "stock-name", tabindex: -1, autofocus: true }, stock.name),
          make("button", { type: "button", class: "close", "aria-label": "Close", onclick: () => dialog.close() }, "✕")),
        make("p", {}, price), chart.parts, chartMaker()),
      make("div", { class: "now-what" },
        make("h3", {}, "Clues: what they can tell you"), clueList(stock)),
      tradeBar(today, draft, stock, (order) => { dialog.close(); save(order); })));
  dialog.addEventListener("close", chart.remove, { once: true });
  dialog.showModal();
  chart.load();
}
