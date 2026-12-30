"""Sources of the doctor's interface for the tests (step 18.5b): the scripts of `app/static/js/`, in the order
`index.html` loads them. Put end to end, they form the program the browser runs (same shared variables): a test that
looks for a function or a translation key finds it whatever its file."""

import re
from functools import cache
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"


def scripts() -> list[Path]:
    """The scripts loaded by the doctor's page, in loading order."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    return [STATIC / src.removeprefix("/static/") for src in re.findall(r'<script src="([^"]+)"></script>', html)]


@cache
def source_js() -> str:
    return "\n".join(chemin.read_text(encoding="utf-8") for chemin in scripts())
