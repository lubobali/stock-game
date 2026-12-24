// Small helpers to build the page. Text always goes in as text, never as HTML.

const SVG = "http://www.w3.org/2000/svg";

function fill(node, attributes, children) {
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value !== null) node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((child) => child !== null));
  return node;
}

export const make = (tag, attributes = {}, ...children) =>
  fill(document.createElement(tag), attributes, children);
export const draw = (tag, attributes = {}, ...children) =>
  fill(document.createElementNS(SVG, tag), attributes, children);

let tips = 0;

/** A "?" that opens one line of explanation. Returns the button and the line. */
export function tip(name, text) {
  const id = `tip-${++tips}`;
  const line = make("p", { id, class: "tip", hidden: true }, text);
  const button = make("button", {
    type: "button", class: "ask", "aria-label": `What is "${name}"?`,
    "aria-expanded": "false", "aria-controls": id,
    onclick: () => {
      line.hidden = !line.hidden;
      button.setAttribute("aria-expanded", String(!line.hidden));
    },
  }, make("span", {}, "?"));
  return [button, line];
}
