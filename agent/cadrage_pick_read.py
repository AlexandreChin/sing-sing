"""The cold reader, run on one cadrage slide as the author picks, edits or fixes it: the slide's text comes from its
step's fields (no render), the reader is given only the slides written before it and nothing else (no plan, no source).
Advisory: the gaps come back as ⚠ lines under the pick, the author keeps the last word and nothing blocks."""
from pathlib import Path

from agent.cadrage_adapt_agent import STEP_BY_NAME, STEPS, _load
from tools.deck_cold_read import SEVERITIES, KIND_LABEL, _KIND_ORDER, read_text

# slide number of each content step (the hook is slide 1, written last; the axe and the caption are not slides)
SLIDE_OF = {"hook": 1, "resume": 2, "logique": 3, "moment": 4, "solution": 5, "limites": 6, "leviers": 7, "boussole": 8}


def _strings(node) -> list[str]:
    if isinstance(node, str):
        return [node.replace("**", "").strip()] if node.strip() else []
    if isinstance(node, dict):
        return [t for v in node.values() for t in _strings(v)]
    if isinstance(node, list):
        return [t for v in node for t in _strings(v)]
    return []


def slide_block(n: int, fragment: dict) -> str:
    """A slide as the reader sees it: « SLIDE n » and the lines of its fragment, in field order."""
    return f"SLIDE {n}\n" + "\n".join(t for t in _strings(fragment) if len(t) > 1)


def read_pick(steps_dir: Path, step: str, no_api: bool = False) -> list[str]:
    """⚠ lines for the picked option of `step`, read after the slides that come before it. [] when the step is
    not a slide, has no pick yet, or the reader finds nothing."""
    n = SLIDE_OF.get(step)
    if n is None:
        return []
    sf, _ = _load(steps_dir, STEP_BY_NAME[step])
    if sf is None or not sf.picked or not sf.fragment:
        return []
    earlier = []
    for s in sorted((s for s in STEPS if SLIDE_OF.get(s.name, 99) < n), key=lambda s: SLIDE_OF[s.name]):
        other, _ = _load(steps_dir, s)
        if other is not None and other.picked and other.fragment:
            earlier.append(slide_block(SLIDE_OF[s.name], other.fragment))
    current = slide_block(n, sf.fragment)
    read = read_text(earlier, current, f"cold read {step}", no_api)
    ranked = sorted(read.gaps, key=lambda g: (SEVERITIES.index(g.severity), _KIND_ORDER.index(g.kind)))
    return [f"lecture à froid, slide {n} ({step}) — {KIND_LABEL[g.kind]} · {g.severity} : « {g.quote} » : {g.why}"
            for g in ranked]
