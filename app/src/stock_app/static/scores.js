// My scores: the score now, against each bot, level by level, and every stock.

import { change, direction, percent } from "./money.js";
import { chip, make, tip } from "./page.js";
import { PLACES } from "./play.js";
import { stockList } from "./stock_list.js";

const what = (finished, playing) => {
  if (!playing) return finished ? "All levels of this game together" : "You have no score yet";
  return finished ? `Total so far · all levels, with level ${playing.level} now` : `Total so far · Level ${playing.level}, day ${playing.day} of 30`;
};

function total({ profit, average, levels, playing, game, games }) {
  return make("section", { class: "money", "aria-label": "All levels of this game" },
    make("p", { class: "day between" }, make("h2", {}, games.length > 1 || game > 1 ? `My scores: game ${game}` : "My scores"),
      make("span", { class: "quiet" }, `${levels.length} ${levels.length === 1 ? "level" : "levels"} finished`)),
    make("p", { class: "quiet" }, what(levels.length > 0, playing)),
    make("p", { class: "between wrap" }, make("strong", { id: "all", class: `total ${direction(profit)}` }, change(profit)),
      average === null ? null : make("b", { class: direction(average) }, `${percent(average)} per finished level`)),
    playing && playing.last_day !== null ? make("p", {}, make("span", { class: "quiet" }, "Last day "),
      make("b", { id: "last-day", class: direction(playing.last_day) }, change(playing.last_day))) : null,
    playing && make("p", {}, `${levels.length > 0 ? `Level ${playing.level}: ` : ""}${PLACES[playing.place - 1]} of 5 against the AI bots`));
}

const bot = ({ name, won, tied }, count) => make("li", {}, chip(name), make("span", {}, name),
  make("b", {}, `${won} of ${count}`), tied > 0 ? make("span", { class: "quiet" }, `${tied} tied`) : null);

const row = ({ level, practice, profit, place, beaten }, open) =>
  make("li", {}, make("button", { type: "button", class: "level", onclick: () => open(level) },
    make("b", {}, `Level ${level}`, practice ? make("small", { class: "quiet" }, " practice") : null), make("b", { class: direction(profit) }, change(profit)),
    make("span", {}, PLACES[place - 1]), make("span", { class: "quiet" }, `beat ${beaten} of 4`), make("span", { "aria-hidden": "true" }, "›")));

const END = { lost: "Game Over", won: "Survived", old: "Older rules" };

/** All games, the newest first. A tap opens its scores above. */
function allGames({ game: shown, games, best }, open) {
  if (games.length === 0 || (games.length === 1 && games[0].game === shown)) return [];
  return [make("h3", { class: "list-title" }, "My games"),
    make("ul", { class: "levels games" }, games.map(({ game, levels, kept, profit, over }) =>
      make("li", {}, make("button", { type: "button", class: game === shown ? "level now-open" : "level", "aria-current": game === shown ? "true" : null, onclick: () => open(game) },
        make("b", {}, `Game ${game}`, game === best ? make("small", {}, " best") : null), make("b", { class: direction(profit) }, change(profit)),
        make("span", {}, over === "old" ? `${levels} ${levels === 1 ? "level" : "levels"}` : levels === 0 ? "Just started" : `${kept} of ${levels} goals`), make("span", { class: "quiet" }, END[over] ?? "Open"), make("span", { "aria-hidden": "true" }, "›")))))];
}

export function scoresScreen(scores, { open, openGame, goOn }) {
  const { levels, bots, stocks, playing } = scores;
  const [ask, line] = tip("Average per level", "Every level starts with a new $10,000. We add up the percent of all finished levels and divide by their number.");
  const now = playing && make("li", {}, make("button", { type: "button", class: "level now-open", onclick: goOn },
    make("b", {}, `Level ${playing.level}`), make("span", {}, `Day ${playing.day} of 30`), make("b", { class: direction(playing.profit) }, change(playing.profit)), make("b", {}, "Continue"), make("span", { "aria-hidden": "true" }, "›")));
  if (levels.length === 0) return [total(scores), ...allGames(scores, openGame)]; // The big number is the open level.
  return [
    total(scores),
    ...allGames(scores, openGame),
    make("h3", { class: "list-title" }, "Levels I won against each bot"),
    make("ul", { class: "bots" }, bots.map((one) => bot(one, levels.length))),
    make("h3", { class: "list-title" }, "Every level", ask), line,
    make("ul", { class: "levels" }, levels.map((one) => row(one, open)), now),
    make("h3", { class: "list-title" }, "My stocks"),
    stocks.length === 0 ? make("p", { class: "quiet" }, "No trades in finished levels yet.") : stockList(stocks),
    stocks.length === 0 ? null : make("p", { class: "quiet small" }, "All stocks from my finished levels. Shares kept to the end count at the price of day 30."),
  ];
}
