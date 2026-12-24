"""What a job may say when it fails. The log and the email must never show a price."""

import traceback
from pathlib import Path

from stock_pipeline.ai_play import WrongMovesError
from stock_pipeline.release import WrongFilesError
from stock_pipeline.shelf import GateError

# We wrote these messages ourselves. They have only names, counts and file names.
SAFE = (GateError, WrongFilesError, WrongMovesError)


def safe_message(problem: BaseException) -> str:
    """The kind of the error and the lines of code, but not its text."""
    name = type(problem).__name__
    if isinstance(problem, SAFE):
        return f"{name}: {problem}"
    steps = traceback.extract_tb(problem.__traceback__)
    places = " > ".join(f"{Path(step.filename).name}:{step.lineno}" for step in steps[-6:])
    return f"{name} at {places}. The text is hidden, because it could show a price."
