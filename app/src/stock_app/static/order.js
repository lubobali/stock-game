// Buy or sell one stock. Nothing is sent before "Next day".

import { cashAfter, change, direction, money, most } from "./money.js";
import { make } from "./page.js";

/** Buy or sell. `save` gets the order, or null to take it back. */
function orderForm(today, draft, stock, save, back) {
  const old = draft.get(stock.slot);
  let side = old?.side ?? "buy";
  const input = make("input", {
    id: "shares", type: "text", inputmode: "numeric", autocomplete: "off", maxlength: 9,
    "aria-label": "How many shares", "aria-describedby": "you-own", placeholder: "0", value: old ? String(old.shares) : null,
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
    make("p", { class: "quiet", id: "you-own" }, "You own ", make("b", {}, sharesOf(stock))),
    says,
    make("div", { class: "pair" },
      make("button", { type: "button", class: "ghost", onclick: back }, "Back"), ok),
    old ? make("button", { type: "button", class: "plain", onclick: () => save(null) }, "Take this order back") : null);
}

const sharesOf = (stock) => `${stock.shares} ${stock.shares === 1 ? "share" : "shares"}`;

const owned = (stock) => stock.shares === 0
  ? make("p", { class: "quiet" }, "You own", make("b", {}, sharesOf(stock)))
  : make("p", { class: "quiet" }, "You own ", make("b", { class: direction(stock.profit) }, change(stock.profit)),
    make("b", {}, `${sharesOf(stock)}, ${money(stock.value)}`),
    `Average price paid ${money(stock.average_paid)}`);

/** Always at the bottom: what you own and "Trade". That opens the order. */
export function tradeBar(today, draft, stock, save) {
  const bar = make("div", { class: "trade" });
  const trade = make("button", { type: "button", class: "go", onclick: () => open() }, "Trade");
  const close = () => {
    bar.className = "trade";
    bar.replaceChildren(owned(stock), trade);
  };
  const open = () => {
    bar.className = "trade ordering";
    bar.replaceChildren(orderForm(today, draft, stock, save, () => { close(); trade.focus(); }));
    // On a phone the keyboard would jump up and hide the buttons.
    bar.querySelector(matchMedia("(pointer: fine)").matches ? "input" : "button").focus({ preventScroll: true });
  };
  if (draft.has(stock.slot)) {
    bar.className = "trade ordering";
    bar.replaceChildren(orderForm(today, draft, stock, save, close));
  } else close();
  return bar;
}
