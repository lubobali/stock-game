"""One name of a style belongs to one file. The files that come later would change the first one."""

import re
from collections import defaultdict
from pathlib import Path

STATIC = Path(__file__).parent.parent / "src/stock_app/static"
# `.name { ... }` alone. `.place .name` is safe, because it changes the name only in its own place.
ALONE = re.compile(r"(?:^|[},])\s*\.([a-z][\w-]*)\s*(?=[,{])")
# The game money is one part of the screen, and hearts.css gives it the place for the hearts.
ON_PURPOSE = {"money", "total", "race-title"}


def test_no_two_files_style_the_same_name() -> None:
    found = defaultdict(set)
    for file in STATIC.glob("*.css"):
        text = re.sub(r"/\*.*?\*/", "", file.read_text(), flags=re.S)
        text = re.sub(r"@media[^{]*\{", "}", text)
        for name in ALONE.findall(text):
            found[name].add(file.name)
    assert {name for name, files in found.items() if len(files) > 1} == ON_PURPOSE
