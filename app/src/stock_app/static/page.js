const dayText = document.querySelector("#day");
const bar = document.querySelector("#bar");
const button = document.querySelector("#next");
const message = document.querySelector("#message");

let game = null;

function show(newGame) {
  game = newGame;
  const over = game.day === game.last_day;
  dayText.textContent = `Day ${game.day} of ${game.last_day}`;
  bar.max = game.last_day;
  bar.value = game.day;
  button.textContent = "Next day";
  button.disabled = over;
  message.textContent = over ? "The 30 days are over." : "";
}

async function ask(path, options) {
  button.disabled = true;
  try {
    const answer = await fetch(path, options);
    if (answer.status === 401 && !sessionStorage.getItem("logging-in")) {
      // The login is over, for example after the nightly restart. A fresh page logs in again.
      sessionStorage.setItem("logging-in", "yes");
      location.reload();
      return;
    }
    // 409 means: this day was already played, for example in another tab. It brings the real day.
    if (!answer.ok && answer.status !== 409) throw new Error(`Server said ${answer.status}`);
    show(await answer.json());
    sessionStorage.removeItem("logging-in");
  } catch (error) {
    console.error(error);
    message.textContent = "No connection. Please try again.";
    button.textContent = game ? "Next day" : "Try again";
    button.disabled = false;
  }
}

function load() {
  return ask("api/game");
}

button.addEventListener("click", () => {
  if (!game) return load();
  return ask("api/next-day", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ day: game.day }),
  });
});

load();
