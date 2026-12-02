"""The wording the author does not want in a deck: regexes with the reason and a plain way to say it
(`agent/prompts/deck_critic/ai_tells.yml`). The review reads them all as advisory findings; generation also
refuses the entries marked `hard: true` (a recurring formula, copied from deck to deck)."""
import re
from pathlib import Path

import yaml

TELLS_PATH = Path(__file__).parent / "prompts" / "deck_critic" / "ai_tells.yml"


def load_tells(path: Path = TELLS_PATH) -> list[tuple[re.Pattern, str, str]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = []
    for entry in [*data.get("phrases", []), *data.get("structures", [])]:
        if not entry.get("pattern") or not entry.get("why"):
            raise ValueError(f"{path.name}: every entry needs a pattern and a why: {entry}")
        out.append((re.compile(entry["pattern"], re.I), entry["why"], entry.get("hint", "")))
    return out


def load_hard_tells(path: Path = TELLS_PATH) -> list[tuple[re.Pattern, str]]:
    """The entries marked `hard: true`: (pattern, why). A generated option that uses one is repaired."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [(re.compile(e["pattern"], re.I), e["why"])
            for e in [*data.get("phrases", []), *data.get("structures", [])] if e.get("hard")]
