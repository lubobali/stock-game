// Behind the game: the whole architecture as one picture. Few words, real numbers.

import { icon } from "./icons.js";
import { whole } from "./money.js";
import { make } from "./page.js";

const AIS = ["chatgpt", "claude", "grok", "deepseek"];

/** One box. `wire` is what happens on the way to it. */
const box = (sign, name, text, { wire = null, look = "" } = {}) => make("li", { class: `box-of ${look}` },
  wire === null ? null : make("span", { class: "wire" }, make("span", {}, wire)),
  make("div", { class: "box" }, typeof sign === "string" ? icon(sign) : sign, make("b", {}, name), make("span", { class: "box-text" }, text)));

const zone = (number, area, name, tech, boxes) => make("section", { class: `zone zone-${area}`, "aria-label": name },
  make("h3", {}, make("span", { class: "zone-number" }, number), make("span", { class: "zone-name" }, name, make("small", {}, tech))),
  make("ol", { class: "flow" }, boxes));

const link = (area, text) => make("p", { class: `link link-${area}` }, make("span", {}, text));

const logos = () => make("span", { class: "logos" },
  AIS.map((name) => make("img", { src: `static/ai/${name}.svg`, alt: "", width: 48, height: 48 })));

const ofGate = (checks, number) => checks.filter(({ gate }) => gate === number);

const pipeline = ({ files, years, lines, clean, checks }, live) => zone(1, "data", "Batch ETL pipeline · Medallion architecture", "Lakeflow Job · Spark · Delta", [
  box("files", "Stock prices", `${whole(files)} CSV files, ${years}\u00a0years`),
  box("table", "Bronze", `${whole(lines)} raw rows`, { wire: "ingest", look: "bronze" }),
  box("table", "Silver", `${whole(clean)} typed rows`, { wire: "clean", look: "silver" }),
  box("check", "Gate 1", `${ofGate(checks, 1).length} checks: is the stock data good?`, { wire: "validate", look: "gate" }),
  box("table", "Gold", live ? `${whole(live.levels)} levels` : "levels", { wire: "pass", look: "gold" }),
  box("check", "Gate 2", `${ofGate(checks, 2).length} checks: are the levels right?`, { wire: "validate", look: "gate" }),
  box("solve", "Solver", "best possible score", { wire: "pass" }),
]);

const bots = (live) => zone(2, "bots", "4 AI bots play the game", "played before you", [
  box("clock", "Prompt", "point in time, no look\u2011ahead"),
  box(logos(), "4 LLMs", "via OpenRouter", { wire: "decide" }),
  box("facts", "Decisions", live ? `${whole(live.bot_games)} games, ${whole(live.answers)} saved answers` : "saved answers", { wire: "log" }),
  box("replay", "Replay", "engine recomputes every score", { wire: "verify" }),
]);

const serving = () => zone(3, "serve", "Serving layer", "the live game", [
  box("table", "Lakebase", "Postgres + pgvector"),
  box("app", "Databricks App", "FastAPI, SSO login", { wire: "read-only prices" }),
  box("player", "Player", "beats the bots?", { wire: "HTTPS" }),
]);

const retrieval = (live) => zone(4, "rag", "The Joker finds a similar moment", "RAG", [
  box("vector", "Features", "7-dim vector"),
  box("search", "Vector search", live?.moments ? `kNN, ${whole(live.moments)} vectors` : "kNN", { wire: "query" }),
  box("model", "LLM", "gpt-oss-120b", { wire: "top 1" }),
  box("check", "Guardrails", "numbers, names, no advice", { wire: "draft", look: "gate" }),
]);

const coach = () => zone(5, "coach", "“Why did I lose?”", "grounded LLM", [
  box("facts", "Context", "facts of the lost level"),
  box("model", "LLM", "gpt-oss-120b", { wire: "prompt" }),
  box("check", "Guardrails", "numbers, names, claims", { wire: "draft", look: "gate" }),
  box("player", "Answer", "1 retry, then template", { wire: "pass" }),
]);

const governance = ({ tasks, minutes }) => make("section", { class: "zone zone-under", "aria-label": "Governance & DataOps" },
  make("h3", {}, make("span", { class: "zone-number" }, 6), "Governance & DataOps"),
  make("ul", { class: "under" },
    [["Unity Catalog", "private schema, least privilege"], ["Lakeflow Jobs", `${tasks} tasks, ${minutes} min`],
      ["Asset Bundle", "infrastructure as code"], ["Atomic publish", "idempotent, one transaction"]]
      .map(([name, text]) => make("li", {}, make("b", {}, name), make("span", {}, text)))));

/** Bad data runs to its gate, and the wire behind the gate is cut. */
function stopped(checks, number, name, [bad, planted], [sign, next, after]) {
  const mine = ofGate(checks, number), caught = mine.filter(({ broken }) => broken > 0);
  return [
    make("ol", { class: "flow", "aria-label": name },
      box("files", bad, planted, { look: "bad" }),
      box("check", `Gate ${number}`, `${caught.length} of ${mine.length} caught it`, { wire: "validate", look: "gate from-bad" }),
      box(sign, next, after, { wire: "blocked", look: "cut" })),
    make("ul", { class: "shields", "aria-label": `Checks of gate ${number}` }, caught.map(({ short }) => make("li", {}, icon("check"), short)))];
}

const quality = ({ checks }) => make("section", { class: "proof", "aria-label": "Data quality testing" },
  make("h3", {}, "Data quality testing"),
  make("p", {}, make("strong", {}, `${checks.filter(({ broken }) => broken > 0).length} of ${checks.length}`), " checks caught the bad data I planted in a test copy."),
  stopped(checks, 1, "Bad prices stop before gold", ["Bad prices", "a mistake for every check"], ["table", "Gold", "never built"]),
  stopped(checks, 2, "Bad levels stop before the game", ["Bad levels", "a stock that doesn’t exist"], ["app", "Game", "got nothing bad"]));

function evalRun({ games, shown, untrue }, place) {
  const line = make("i", {});
  line.style.width = `${(100 * shown) / games}%`;
  return make("li", {}, make("b", {}, `Run ${place + 1}`), make("span", { class: "meter" }, line),
    make("span", {}, `${shown}/${games} passed guardrails`),
    make("b", { class: untrue ? "down" : "up" }, `${untrue} ${untrue === 1 ? "hallucination" : "hallucinations"}`));
}

const evals = ({ coach: runs }) => make("section", { class: "proof", "aria-label": "LLM evals" },
  make("h3", {}, "LLM evals"),
  make("p", {}, make("strong", {}, whole(runs.reduce((sum, { games }) => sum + games, 0))), " test cases, locked before each run. ", make("b", {}, "All runs published.")),
  make("ul", { class: "runs" }, runs.map(evalRun)),
  make("p", { class: "quiet" }, "Run 4 is a new version for wrong Joker answers."));

export function behindScreen({ pipeline: saved, live }) {
  return [
    make("h2", { class: "ask-you" }, "Behind the game"),
    make("p", { class: "built-on" }, make("img", { src: "static/ai/databricks.svg", alt: "", width: 48, height: 48 }), make("b", {}, "Databricks"), " · How I built it"),
    make("div", { class: "map" },
      pipeline(saved, live), link("publish", "publish"),
      bots(live), link("scores", "publish"), serving(), link("ask", "context"),
      make("div", { class: "ai" }, retrieval(live), coach()),
      governance(saved)),
    make("div", { class: "proofs" }, quality(saved), evals(saved)),
    make("p", { class: "small-print" }, `Last pipeline run ${saved.last_run}. Pipeline numbers measured ${saved.measured}, the others counted live.`),
    make("p", { class: "small-print" }, "Charts: TradingView Lightweight Charts™, Copyright (c) 2026 ",
      make("a", { href: "https://www.tradingview.com/", target: "_blank", rel: "noopener noreferrer" }, "TradingView, Inc."),
      " The logos belong to their owners. They don't support or check this game."),
  ];
}
