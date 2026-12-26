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

/** The most shares that are possible now. The order that is being changed doesn't count. */
export function most(today, draft, stock, side) {
  if (side === "sell") return stock.shares;
  const others = new Map(draft);
  others.delete(stock.slot);
  return Math.max(0, Math.floor(cashAfter(today, others) / stock.price));
}
