// Small line icons for the architecture, drawn in the color of their box.

import { draw } from "./page.js";

const SHAPES = {
  files: ["M7 3h9l5 5v13H7z", "M16 3v5h5", "M4 7v17h13", "M11 13h6M11 17h6"],
  table: ["M4 6c0-4 20-4 20 0v16c0 4-20 4-20 0z", "M4 6c0 4 20 4 20 0", "M4 11.500c0 4 20 4 20 0", "M4 17c0 4 20 4 20 0"],
  check: ["M14 3l10 4v7c0 6-4 9.500-10 12C8 23.500 4 20 4 14V7z", "M9 14l4 4 7-8"],
  solve: ["M4 24V4", "M4 24h20", "M7 19l5-6 4 3 7-10", "M18 6h5v5"],
  clock: ["M14 4a10 10 0 1 0 .01 0", "M14 8v6l4 3"],
  replay: ["M5 14a9 9 0 1 0 3-6.700", "M5 4v5h5", "M12 10.500l6 3.500-6 3.500z"],
  app: ["M3 5h22v18H3z", "M3 10h22", "M6 7.500h.01M9 7.500h.01", "M11 14l-3 2.500 3 2.500M17 14l3 2.500-3 2.500"],
  player: ["M14 4a5 5 0 1 0 .01 0", "M4 25c0-11 20-11 20 0"],
  vector: ["M4 24V5M4 24h20", "M4 24L18 8", "M13 8h5v5", "M9 10h.01M22 17h.01M13 5h.01M19 20h.01"],
  search: ["M12 4a8 8 0 1 0 .01 0", "M18 18l6 6", "M9 12h.01M13 10h.01M14 14h.01"],
  model: ["M8 8h12v12H8z", "M12 12h4v4h-4z", "M11 8V4M17 8V4M11 24v-4M17 24v-4M8 11H4M8 17H4M24 11h-4M24 17h-4"],
  facts: ["M6 3h16v22H6z", "M10 9h8M10 14h8M10 19h5"],
};

export const icon = (name) => draw("svg", { class: "icon", viewBox: "0 0 28 28", "aria-hidden": "true" },
  SHAPES[name].map((d) => draw("path", { d })));
