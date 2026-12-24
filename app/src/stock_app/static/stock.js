// One stock, opened: the big chart, the four clues, and buy or sell.

import { bigChart } from "./chart.js";
import { cashAfter, change, direction, money, most, percent } from "./money.js";
import { make, tip } from "./page.js";

const upOrDown = (value) => {
  const size = `${(Math.abs(value) / 100).toFixed(1)}%`;
  return size === "0.0%" ? "No change" : `${value > 0 ? "Up" : "Down"} ${size}`;
};

function activityText(value) {
  if (value === null) return "N/A";
  const times = `${(value / 100).toFixed(1)}x`;
  if (value >= 110) return `${times} busier than normal`;
  return value > 90 ? "Like a normal day" : `Quiet, ${times} of normal`;
}

const RISK = { low: "Low", medium: "Medium", high: "High" };

const CLUES = [
  ["This week", "Today's price compared with the price 5 trading days ago.",
    ({ trend }) => upOrDown(trend)],
  ["1-year low and high", "The lowest and the highest closing price of the last year, today included.",
    ({ low, high }) => `${money(low)} to ${money(high)}`],
  ["Activity", "How many shares people traded today, compared with a normal day of the 30 days before.",
    ({ activity }) => activityText(activity)],
  ["Risk", "How much the price usually moves in one day. Under 1% is low, over 2.5% is high.",
    ({ risk, risk_word: word }) => `${RISK[word]}: often moves ${(risk / 100).toFixed(1)}% a day`],
];

const clueRow = (stock, [name, text, value]) => {
  const [ask, line] = tip(name, text);
  return make("li", {},
    make("span", { class: "between" }, make("span", { class: "quiet clue" }, name, ask), make("b", {}, value(stock.clues))),
    line);
};

/** Buy or sell. `save` gets the order, or null to take it back. */
function orderForm(today, draft, stock, save) {
  const old = draft.get(stock.slot);
  let side = old?.side ?? "buy";
  const input = make("input", {
    id: "shares", type: "text", inputmode: "numeric", autocomplete: "off", maxlength: 9,
    "aria-label": "How many shares", placeholder: "0", value: old ? String(old.shares) : null,
  });
  const says = make("p", { class: "between quiet", id: "cost", "aria-live": "polite" });
  const ok = make("button", { type: "submit", class: "go" });
  const choices = ["buy", "sell"].map((which) =>
    make("button", { type: "button", "aria-pressed": "false", onclick: () => { side = which; update(); } },
      which === "buy" ? "Buy" : "Sell"));

  function update() {
    const shares = /^\d+$/.test(input.value.trim()) ? Number(input.value) : 0;
    const limit = most(today, draft, stock, side);
    const possible = shares >= 1 && shares <= limit;
    const wrong = input.value.trim() !== "" && !possible;
    choices.forEach((button, index) => {
      const chosen = (index === 0) === (side === "buy");
      button.setAttribute("aria-pressed", String(chosen));
      button.className = chosen ? "go" : "ghost";
    });
    input.setAttribute("aria-invalid", String(wrong));
    ok.disabled = !possible;
    ok.textContent = `OK, ${side} ${possible ? shares : ""} ${shares === 1 ? "share" : "shares"}`.replace("  ", " ");
    const after = new Map(draft);
    after.set(stock.slot, { side, shares: possible ? shares : 0 });
    if (wrong || limit === 0) {
      says.replaceChildren(limit === 0
        ? (side === "buy" ? "You don't have enough cash for one share." : "You have no shares to sell.")
        : `You can ${side} from 1 to ${limit} ${limit === 1 ? "share" : "shares"}.`);
    } else {
      says.replaceChildren(
        make("span", {}, side === "buy" ? "Cost " : "You get ", make("b", {}, money(possible ? shares * stock.price : 0))),
        make("span", {}, "Cash left ", make("b", {}, money(cashAfter(today, after)))));
    }
    return possible ? { side, shares } : null;
  }

  const use = (part) => () => {
    input.value = String(Math.floor(most(today, draft, stock, side) / part));
    update();
  };
  input.addEventListener("input", update);
  update();
  return make("form", { onsubmit: (event) => { event.preventDefault(); const order = update(); if (order) save(order); } },
    make("div", { class: "pair equal", role: "group", "aria-label": "Buy or sell" }, choices),
    make("div", { class: "amount" }, make("label", {}, input, " shares"),
      make("button", { type: "button", onclick: use(2) }, "Half"),
      make("button", { type: "button", onclick: use(1) }, "Max")),
    says, ok,
    old ? make("button", { type: "button", class: "plain", onclick: () => save(null) }, "Take this order back") : null);
}

const held = (stock) => stock.shares === 0
  ? make("p", { class: "quiet" }, "You have no shares")
  : make("p", { class: "quiet" }, "You have ", make("b", {}, `${stock.shares} ${stock.shares === 1 ? "share" : "shares"}`), " ",
    make("b", { class: direction(stock.profit) }, change(stock.profit)),
    make("span", { class: "paid" }, `Worth ${money(stock.value)}, average price paid ${money(stock.average_paid)}`));

export function openStock(dialog, today, draft, stock, save) {
  const read = make("p", { class: "read quiet", "aria-live": "polite" });
  const close = () => dialog.close();
  dialog.replaceChildren(
    make("p", { class: "money slim between" },
      make("span", {}, make("b", {}, `Day ${today.day}`), make("span", { class: "quiet" }, ` of ${today.last_day} · your game money`)),
      make("b", {}, money(today.total))),
    make("section", { class: "open" },
      make("div", { class: "between" }, make("h2", { id: "stock-name", tabindex: -1, autofocus: true }, stock.name),
        make("button", { type: "button", class: "close", "aria-label": "Close", onclick: close }, "✕")),
      make("p", {}, make("strong", { class: "now" }, money(stock.price)), " ",
        make("b", { class: direction(stock.change) }, percent(stock.change)), make("span", { class: "quiet" }, " today")),
      held(stock),
      bigChart(stock.name, stock.history, read), read,
      make("ul", { class: "clues" }, CLUES.map((clue) => clueRow(stock, clue))),
      orderForm(today, draft, stock, (order) => { close(); save(order); })),
    make("p", { class: "small-print" }, "You can change it until you press \"Next day\"."));
  dialog.showModal();
}
