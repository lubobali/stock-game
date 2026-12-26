// The small extras of the game, like the old example and the coach. The game never needs them.

export const post = (path, body) => fetch(`api/${path}`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

/** The answer, or null. */
export async function extra(asking) {
  try {
    const answer = await asking;
    return answer.ok ? await answer.json() : null;
  } catch {
    return null;
  }
}
