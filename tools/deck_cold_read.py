"""The cold read of a carousel, any archetype: a model reads the rendered slides in swipe order the way a reader does, knowing
only the slides already read. For slide k it is given slides 1…k and nothing else — no plan, no source, no analysis, no earlier
review file, no later slide, no declared purpose — and says what it understood and what it had to guess. It proposes no fix: it
has neither the source nor the author's intent. Report only: writes `review/cold_read.md`, the deck is not changed."""
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from agent._base import _call_with_retry
from tools.deck_critic import _norm, clean
from tools.deck_manifest import load
from tools.deck_review_stages import StageFinding, _short, review_dir_for, title_and_lead
from tools.deck_view import SlideView, view_deck

FILE = "cold_read.md"
_PROMPT = Path(__file__).parent.parent / "agent" / "prompts" / "deck_critic" / "cold_read.md"

_CLARITY = Path(__file__).parent.parent / "agent" / "prompts" / "deck_critic" / "stage4_clarity.md"

_FIXED_SUFFIX = "_cta"    # the optimized deck's call-to-action slide: a fixed template slide, not content to be read cold

KIND_LABEL = {"terme": "terme non défini", "idee": "idée non introduite", "lien": "lien manquant",
              "phrase": "phrase vague", "question": "question sans réponse possible"}


SEVERITIES = ("bloquant", "mineur")
_KIND_ORDER = ("phrase", "lien", "question", "idee", "terme")    # within a level: what reads as empty or unconnected first, named pointers last


class Gap(BaseModel):
    quote: str
    kind: Literal["terme", "idee", "lien", "phrase", "question"]
    severity: Literal["bloquant", "mineur"]     # required: a reader that does not rank its gaps is sent back
    why: str


class SlideRead(BaseModel):
    understood: str
    gaps: list[Gap] = []


@dataclass
class ColdReadResult:
    path: Path
    count: int


def is_fixed(v: SlideView) -> bool:
    """The slide is the template's call to action: the reader is not asked about it (it is still shown as read when a later slide needs it)."""
    return Path(v.file).stem.endswith(_FIXED_SUFFIX)


def _block(v: SlideView) -> str:
    """A slide as the reader sees it: its number and its elements. No file name, no declared purpose, no manifest notes."""
    return f"SLIDE {v.n}\n{v.text()}"


def _compose(read_blocks: list[str], current_block: str, addendum: str = "") -> str:
    read = "\n\n".join(read_blocks)
    parts = [_PROMPT.read_text(encoding="utf-8") + (addendum and "\n\n" + addendum),
             "SLIDES ALREADY READ:\n" + read if read else "SLIDES ALREADY READ: (none: this is the first slide)",
             "SLIDE TO READ:\n" + current_block]
    return "\n\n---\n\n".join(parts)


def build_message(views: list[SlideView], k: int) -> str:
    """The message for the slide at position `k` (0-based): the slides up to it, never the ones after."""
    return _compose([_block(v) for v in views[:k]], _block(views[k]))


def quote_errors(gaps: list[Gap], text: str) -> list[str]:
    return [f"gaps[{i}].quote is not on the slide text: « {g.quote[:80]} » — copy it exactly"
            for i, g in enumerate(gaps) if not g.quote.strip() or _norm(g.quote) not in _norm(text)]


def read_slide(views: list[SlideView], k: int, no_api: bool) -> SlideRead:
    v = views[k]
    text = " ".join(e.text for e in v.elements)

    def validator(data):
        return quote_errors(SlideRead.model_validate(data).gaps, text)

    data = _call_with_retry(build_message(views, k), SlideRead.model_json_schema(), validator, no_api=no_api,
                            label=f"cold read slide {v.n}")
    return SlideRead.model_validate(data)


def read_text(earlier: list[str], current: str, label: str, no_api: bool) -> SlideRead:
    """The same reader for a slide given as text (blocks already numbered « SLIDE n »), not as a rendered view:
    used while a deck is still being picked, before anything is rendered."""
    def validator(data):
        return quote_errors(SlideRead.model_validate(data).gaps, current)

    data = _call_with_retry(_compose(earlier, current), SlideRead.model_json_schema(), validator, no_api=no_api,
                            label=label)
    return SlideRead.model_validate(data)


def render(deck_title: str, views: list[SlideView], reads: list[SlideRead | None]) -> str:
    """`reads` holds None for a slide that was not read (the fixed call to action)."""
    gaps = [g for r in reads if r for g in r.gaps]
    total = len(gaps)
    split = ", ".join(f"{sum(g.severity == sev for g in gaps)} {sev}s" for sev in SEVERITIES)
    out = [f"# Lecture à froid — {deck_title}",
           "Le carrousel lu dans l'ordre par un lecteur qui ne connaît ni l'article ni la suite : pour chaque slide, ce qu'il "
           "en comprend, puis ce qu'il a dû deviner. Ce fichier ne propose aucune correction et ne modifie pas le carrousel.",
           f"Écarts relevés : {total}" + (f" ({split}) — " + ", ".join(f"slide {v.n} : {len(r.gaps)}" for v, r in zip(views, reads) if r and r.gaps)
                                         if total else "")]
    for v, r in zip(views, reads):
        title, _ = title_and_lead(v)
        out += ["", f"## Slide {v.n} — {_short(title)}", ""]
        if r is None:
            out.append("Non lue : slide fixe du gabarit (appel à l'action).")
            continue
        out.append(f"Compris : {r.understood}")
        if r.gaps:
            out.append("")
        ranked = sorted(r.gaps, key=lambda g: (SEVERITIES.index(g.severity), _KIND_ORDER.index(g.kind)))   # blocking first, then by kind
        out += [f"- **{KIND_LABEL[g.kind]} · {g.severity}** — « {g.quote} » : {g.why}" for g in ranked]
    return "\n".join(out) + "\n"


def run_cold_read(target: Path, no_api: bool = False) -> ColdReadResult:
    manifest = load(target)
    views = clean(view_deck(manifest))
    todo = [k for k, v in enumerate(views) if not is_fixed(v)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        done = dict(zip(todo, pool.map(lambda k: read_slide(views, k, no_api), todo)))
    reads = [done.get(k) for k in range(len(views))]
    review_dir = review_dir_for(target)
    review_dir.mkdir(parents=True, exist_ok=True)
    path = review_dir / FILE
    path.write_text(render(manifest.title, views, reads), encoding="utf-8")
    return ColdReadResult(path, sum(len(r.gaps) for r in reads if r))


# ── stage 4 of the staged review: the same reader, a suggestion in the same turn ─────────────────────────────

class ClarityGap(Gap):
    fix: Literal["replace", "supply"]    # replace: `suggestion` is the new text; supply: it says which fact is missing
    suggestion: str


class ClarityRead(BaseModel):
    understood: str
    gaps: list[ClarityGap] = []


_PROPER = re.compile(r"(?<![.?!:«\"(\n])(?<!^)\s([A-ZÀ-Ý][\wÀ-ÿ'’-]+)")


def new_facts(suggestion: str, slide_text: str) -> list[str]:
    """A number or a proper name that the suggestion brings and the slide does not hold: a replacement text may add none."""
    hay = _norm(slide_text)
    numbers = [n for n in re.findall(r"\d+(?:[.,]\d+)?", suggestion) if n not in slide_text]
    names = [w for w in _PROPER.findall(" " + suggestion) if _norm(w) not in hay]
    return numbers + names


def clarity_errors(gaps: list[ClarityGap], text: str) -> list[str]:
    errors = quote_errors(gaps, text)
    for i, g in enumerate(gaps):
        if not g.suggestion.strip():
            errors.append(f"gaps[{i}] needs a suggestion")
        elif g.fix == "replace" and (added := new_facts(g.suggestion, text)):
            errors.append(f"gaps[{i}].suggestion adds « {', '.join(added)} », which is not on the slide: a replacement may add "
                          f"no fact: reword with what the slide holds, or set fix to supply and say which fact is missing")
    return errors


def read_clarity(views: list[SlideView], k: int, no_api: bool) -> ClarityRead:
    """One independent call for slide k: the model is given slides 1…k and nothing else (no source, plan or stage file)."""
    v = views[k]
    text = " ".join(e.text for e in v.elements)
    message = _compose([_block(x) for x in views[:k]], _block(v), _CLARITY.read_text(encoding="utf-8"))
    data = _call_with_retry(message, ClarityRead.model_json_schema(),
                            lambda d: clarity_errors(ClarityRead.model_validate(d).gaps, text), no_api=no_api,
                            label=f"stage4 slide {v.n}")
    return ClarityRead.model_validate(data)


def clarity_gaps(views: list[SlideView], no_api: bool, only: set[int] | None = None) -> list[tuple[int, ClarityGap]]:
    """Every gap the reader reports, as (slide number, gap), in slide order; the call-to-action slide is not read.
    `only` limits the reading to some slides, which are still read after all the slides before them."""
    todo = [k for k, v in enumerate(views) if not is_fixed(v) and (only is None or v.n in only)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        reads = list(pool.map(lambda k: read_clarity(views, k, no_api), todo))
    return [(views[k].n, g) for k, r in zip(todo, reads) for g in r.gaps]


def clarity_findings(views: list[SlideView], no_api: bool) -> list[StageFinding]:
    """Stage 4: the reader's gaps as findings, in slide order. A blocking gap is a problem, a minor one an improvement."""
    return [StageFinding(slides=[n], criterion="clarity", quote=g.quote,
                         severity="problem" if g.severity == "bloquant" else "improvement",
                         why=f"{KIND_LABEL[g.kind].capitalize()} : {g.why}", piste=g.suggestion)
            for n, g in clarity_gaps(views, no_api)]
