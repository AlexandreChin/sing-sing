"""The clues of the limites cards, read against their own card at each pick or fix: a clue is where the card's detail
can be checked, so it must bear on what the detail says, on the claim's own population, and back the objection rather
than answer it. One model call, advisory: the answers come back as ⚠ lines, the author keeps the last word."""
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from agent._base import _call_with_retry
from agent.cadrage_adapt_agent import STEP_BY_NAME, _load

PROMPT = Path(__file__).parent / "prompts" / "cadrage_steps" / "clue_check.md"
CHECKED_STEPS = ("limites",)      # the logique clue is the media's landmark for the step, not a source to check


class ClueVerdict(BaseModel):
    card: int                                    # 1-based, as the author counts the cards
    on_subject: bool
    same_population: bool
    role: Literal["appuie", "répond", "hors_sujet"]
    why: str = ""


class ClueCheck(BaseModel):
    verdicts: list[ClueVerdict]


_ROLE_LABEL = {"répond": "répond à l'objection au lieu de l'appuyer", "hors_sujet": "ne permet pas de vérifier la carte"}


def _message(cards: list[dict]) -> str:
    body = "\n\n".join(f"CARTE {i}\nclaim : {c['claim']}\ndetail : {c['detail']}\nclue : {c['clue']}"
                       for i, c in enumerate(cards, 1)).replace("**", "")
    return f"{PROMPT.read_text(encoding='utf-8').strip()}\n\n{body}"


def _problems(v: ClueVerdict) -> list[str]:
    out = []
    if not v.on_subject:
        out.append("ne porte pas sur ce que dit le détail")
    if not v.same_population:
        out.append("ne vise pas la population du claim")
    if v.role in _ROLE_LABEL:
        out.append(_ROLE_LABEL[v.role])
    return out


def check_pick(steps_dir: Path, step: str, no_api: bool = False) -> list[str]:
    """⚠ lines for the clues of the picked `step`. [] when the step has no checked clue, has no pick yet, or all is well."""
    if step not in CHECKED_STEPS:
        return []
    sf, _ = _load(steps_dir, STEP_BY_NAME[step])
    if sf is None or not sf.picked or not sf.fragment:
        return []
    cards = [c for c in (sf.fragment.get(step) or {}).get("cards", []) if c.get("clue")]
    if not cards:
        return []
    def validator(data):
        parsed = ClueCheck.model_validate(data)
        return [f"card {v.card} is out of range" for v in parsed.verdicts if not 1 <= v.card <= len(cards)]
    data = _call_with_retry(_message(cards), ClueCheck.model_json_schema(), validator, no_api=no_api,
                            label=f"clue check {step}")
    lines = []
    for v in ClueCheck.model_validate(data).verdicts:
        problems = _problems(v)
        if problems:
            lines.append(f"repère de la carte {v.card} ({step}) : {' ; '.join(problems)}" + (f" — {v.why}" if v.why else ""))
    return lines
