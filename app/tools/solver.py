"""Answers the Joker like a player: only with the question and the numbers that the page gets."""


def solve(question: dict) -> str:
    left = {slot: row for slot, row in question["numbers"].items() if None not in row}
    for place, clue in enumerate(question["clues"]):
        numbers = {slot: row[place] for slot, row in left.items()}
        good = {
            "fell": lambda number, _: number < 0,
            "rose": lambda number, _: number > 0,
            "lowest": lambda number, all_: number == min(all_),
            "highest": lambda number, all_: number == max(all_),
        }[clue["look"]]
        left = {slot: left[slot] for slot in left if good(numbers[slot], numbers.values())}
    [answer] = left
    return answer
