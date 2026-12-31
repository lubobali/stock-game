// The answer to the Joker that is on its way. The tab remembers it, also after a reload, so a lost
// connection doesn't hide the explanation. It is only for the page: the game itself saves the answer.

const NAME = "answer";

/** Before it is sent. A browser may forbid to remember something, and then only the explanation is lost. */
export function remember({ game, step, day, question }, slot) {
  try {
    sessionStorage.setItem(NAME, JSON.stringify({ game, step, day, question, slot }));
  } catch { /* The game works without it. */ }
}

export function forget() {
  try {
    sessionStorage.removeItem(NAME);
  } catch { /* See above. */ }
}

/** The explanation of the answer that was sent, if the game has it and it is still the same day. */
export function explanation(today) {
  let sent = null;
  try {
    sent = JSON.parse(sessionStorage.getItem(NAME));
  } catch { /* See above. */ }
  const same = sent && today && !today.question && ["game", "step", "day"].every((key) => sent[key] === today[key]);
  if (!same) return null;
  const names = Object.fromEntries(today.stocks.map(({ slot, name }) => [slot, name]));
  return { question: sent.question, name: names[sent.slot], told: today.solved, missed: today.missed, names };
}
