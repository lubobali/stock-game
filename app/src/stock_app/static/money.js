// Money is in whole cents, percents are in hundredths. This file only shows and adds them up.
// The server plays the orders again and decides.

const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const short = new Intl.NumberFormat("en-US", {
  style: "currency", currency: "USD", maximumFractionDigits: 0,
});

export const money = (cents) => dollars.format(cents / 100);
export const whole = (count) => new Intl.NumberFormat("en-US").format(count);
export const roundMoney = (cents) => short.format(cents / 100);

// An arrow and a sign, so nobody needs to see the color.
const signed = (value, text) =>
  value > 0 ? `▲ +${text}` : value < 0 ? `▼ −${text}` : text;
export const change = (cents) => signed(cents, money(Math.abs(cents)));
export const percent = (hundredths) =>
  signed(hundredths, `${(Math.abs(hundredths) / 100).toFixed(2)}%`);
/** Tenths of a percent, for the questions of the Joker. */
export const tenths = (value) => signed(value, `${(Math.abs(value) / 10).toFixed(1)}%`);
export const direction = (value) => (value > 0 ? "up" : value < 0 ? "down" : "same");

// `draft` has one order for a stock at most: slot -> { side, shares }

const cost = (stock, order) =>
  order === undefined ? 0 : (order.side === "buy" ? 1 : -1) * order.shares * stock.price;

/** Cash after all orders of today. Sells count first, so their money can be used. */
export const cashAfter = (today, draft) =>
  today.stocks.reduce((cash, stock) => cash - cost(stock, draft.get(stock.slot)), today.cash);

/** No stocks, no next day. What is missing: money to spend on day 1, later one share. Or null. */
export function missingStocks(today, draft, { first_buy: first }) {
  if (first === 0) return null;
  const after = (stock) => stock.shares + (draft.get(stock.slot)?.shares ?? 0) * (draft.get(stock.slot)?.side === "sell" ? -1 : 1);
  if (today.stocks.every((stock) => after(stock) === 0)) return { bought: 0 };
  const bought = today.cash - cashAfter(today, draft);
  return today.day === 1 && bought < first ? { bought } : null;
}

/** The most shares that are possible now. The order that is being changed doesn't count. */
export function most(today, draft, stock, side) {
  if (side === "sell") return stock.shares;
  const others = new Map(draft);
  others.delete(stock.slot);
  return Math.max(0, Math.floor(cashAfter(today, others) / stock.price));
}
