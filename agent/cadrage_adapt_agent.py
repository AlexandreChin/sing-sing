"""Adapt agent for the CADRAGE & LOGIQUE carousel (9 slides, the article made visible).

A guided cascade: first the axe (the arbitrage the deck leads to, never rendered),
then in slide order what the article says (resume), its reasoning (logique), one
moment quoted word for word (moment), its solution (solution), the limits of that
solution (limites), the levers that go beyond it (leviers), the arbitrage left to
the reader with the premise it rests on (boussole), then the hook; `writing`
finishes with the caption, without pausing. Every content slide ends on a reflex
(a lens, a question, where to look on the slide). Each step proposes options with a reason and a ★, the author picks,
edits or asks for others (`choose`), and a pick feeds the later steps. Steps
are cached in `<format>/adapt_steps/` with a stamp of the inputs and the
earlier picks.

An option's fields are flat strings so that `choose --edit ID.field=TEXT` and
`fix` can rewrite any of them: a figure, a lever, a note are one line each,
their parts separated by « | » (see `to_fragment`).

Same guided semantics as `agent/carousel_steps` (which is bound to the 9-slide
deck), kept as a slim module of its own; the generic pieces are imported.
"""
import copy
import json
import re
import string
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, create_model

from agent._base import _call_with_retry, _j, medium_directive
from agent.carousel_steps.steps import Option
from agent.carousel_steps.store import digest, log_choice, stamp_for
from agent.instagram_carousel_adapt_agent import _full_analysis_context, _plain, _stems
from agent.lenses import CANONICAL_LENSES
from agent.tells import load_hard_tells
from models.cadrage_presentation import CadragePresentation
from models.full_analysis import ArticleFullAnalysis
from tools.plan_review import parse_table

_PROMPTS = Path(__file__).parent / "prompts" / "cadrage_steps"


class ChoiceError(ValueError):
    """A choice, a request for more options or a fix that cannot be applied."""


class AwaitingChoice(Exception):
    def __init__(self, step: str):
        super().__init__(step)
        self.step = step


class AwaitingPlan(Exception):
    """The plan was just written: the author reads and corrects it before any slide is written."""
    def __init__(self, path: Path):
        super().__init__(str(path))
        self.path = path


# ── Option models and the step table ────────────────────────────────────────

class AxeOption(BaseModel):
    title: str       # « A ou B »: the arbitrage, in neutral words of equal weight
    variable: str    # the one variable being set, which the article's solution and the later levers do not both set
    position1: str   # the speaker's way
    position2: str   # the opposite setting
    thesis: str      # the speaker's thesis, in his frame
    premise: str     # what the thesis takes for granted, which the last slide questions (empty = none)


class ResumeOption(BaseModel):
    title: str
    lead: str
    row1: str    # « libellé | texte »: the constat
    row2: str    # the explanation
    row3: str    # the solution
    row4: str    # what is at stake
    lens: str
    question: str
    here: str


class LogiqueOption(BaseModel):
    title: str
    lead: str
    card1: str   # « tag | claim | clue »: the starting point
    card2: str   # why
    card3: str   # what follows
    lens: str
    question: str
    here: str


class MomentOption(BaseModel):
    title: str
    lead: str
    quote: str     # verbatim from the source, `**x**` on the key words
    reading: str
    lens: str
    question: str
    here: str


class SolutionOption(BaseModel):
    title: str
    lead: str
    row1: str    # « libellé | texte »
    row2: str
    row3: str
    row4: str
    row5: str    # optional
    lens: str
    question: str
    here: str


class LimitesOption(BaseModel):
    title: str
    lead: str
    card1: str   # « claim | detail | clue »
    card2: str
    lens: str
    question: str
    here: str


class LeviersOption(BaseModel):
    title: str
    lead: str
    lever1: str  # « titre | détail »
    lever2: str
    lever3: str
    lever1_note: str   # optional « source | texte » or « remarque | texte »; one note on the three levers at most
    lever2_note: str
    lever3_note: str
    lens: str
    question: str
    here: str


class BoussoleOption(BaseModel):
    title: str
    lead: str
    pole1: str
    pole2: str
    question1: str
    pro1: str
    con1: str
    question2: str
    pro2: str
    con2: str
    premise_title: str     # « Et pourquoi donc **partager** ? » (empty = no premise block)
    premise_text: str
    premise_reading: str   # optional pointers to read, `*x*` in italics
    premise_label: str     # optional: the line above the title (empty = « La question qui départage vraiment »)


class HookOption(BaseModel):
    title: str          # the author's central claim, word for word (no « »: the renderer adds them)
    signature: str      # who said it
    article_title: str
    article_ref: str    # publisher · publication · date
    tagline: str        # two lines, `\n` between, the second with the gold bold


class WritingCopy(BaseModel):
    caption: str


@dataclass(frozen=True)
class Step:
    n: int
    name: str
    option_model: type[BaseModel] | None     # None for writing
    text_field: str                           # the field that names an option
    analysis_slice: int
    offered: tuple[int, int] = (3, 4)         # options per generation


STEPS: tuple[Step, ...] = (
    Step(1, "axe", AxeOption, "title", 3),
    Step(2, "resume", ResumeOption, "title", 3),
    Step(3, "logique", LogiqueOption, "title", 3),
    Step(4, "moment", MomentOption, "title", 3),
    Step(5, "solution", SolutionOption, "title", 3),
    Step(6, "limites", LimitesOption, "title", 3),
    Step(7, "leviers", LeviersOption, "title", 3),
    Step(8, "boussole", BoussoleOption, "title", 3),
    Step(9, "hook", HookOption, "title", 3),
    Step(10, "writing", None, "", 3, (1, 1)),
)
STEP_BY_NAME: dict[str, Step] = {s.name: s for s in STEPS}
STEP_NAMES = [s.name for s in STEPS[:-1]]


class StepFile(BaseModel):
    step: str
    options: list[Option] = Field(default_factory=list)
    rejected: list[Option] = Field(default_factory=list)
    recommended: list[str] = Field(default_factory=list)
    picked: list[str] = Field(default_factory=list)   # empty = awaiting a choice
    fragment: dict = Field(default_factory=dict)
    remarks: list[str] = Field(default_factory=list)


# ── Files ───────────────────────────────────────────────────────────────────

def _path(steps_dir: Path, step: Step) -> Path:
    return steps_dir / f"{step.n}_{step.name}.json"


def _load(steps_dir: Path, step: Step) -> tuple[StepFile | None, str]:
    path = _path(steps_dir, step)
    if not path.exists():
        return None, ""
    stamp = path.with_suffix(".sha256")
    return (StepFile.model_validate_json(path.read_text(encoding="utf-8")),
            stamp.read_text().strip() if stamp.exists() else "")


def _save(steps_dir: Path, sf: StepFile, stamp: str) -> None:
    step = STEP_BY_NAME[sf.step]
    steps_dir.mkdir(parents=True, exist_ok=True)
    _path(steps_dir, step).write_text(sf.model_dump_json(indent=2), encoding="utf-8")
    _path(steps_dir, step).with_suffix(".sha256").write_text(stamp)


def _retire(steps_dir: Path, step: Step, stamp: str) -> None:
    dest = steps_dir / f"stale_{(stamp or 'unstamped')[:8]}"
    for p in (_path(steps_dir, step), _path(steps_dir, step).with_suffix(".sha256")):
        if p.exists():
            dest.mkdir(parents=True, exist_ok=True)
            p.replace(dest / p.name)


_LEGACY = ("constat", "these", "angle_mort", "depassement", "boussole", "hook", "writing")   # numbered 1…7 before the axe
_SEVEN = ("1_axe", "2_constat", "3_these", "4_angle_mort", "5_depassement", "6_boussole", "7_hook", "8_writing")   # the 7-slide cascade


def _retire_legacy(steps_dir: Path) -> None:
    """Move aside the step files of a folder written by an older cascade: before the axe
    (1_constat … 7_writing) to `stale_legacy/`, the seven-slide one (2_constat … 8_writing) to
    `stale_v1/`. Their numbers and fields now mean other steps; the deck is rewritten from the axe."""
    if (steps_dir / "1_constat.json").exists():
        dest = steps_dir / "stale_legacy"
        dest.mkdir(exist_ok=True)
        for n, name in enumerate(_LEGACY, 1):
            for p in steps_dir.glob(f"{n}_{name}.*"):
                p.replace(dest / p.name)
    if (steps_dir / "2_constat.json").exists():
        dest = steps_dir / "stale_v1"
        dest.mkdir(exist_ok=True)
        for stem in _SEVEN:
            for p in steps_dir.glob(f"{stem}.*"):
                p.replace(dest / p.name)


def base_inputs(full: ArticleFullAnalysis, article_text: str | None) -> str:
    return digest(full.model_dump_json(), (article_text or "").strip())


# ── Rules ───────────────────────────────────────────────────────────────────
# Hard: a generated option repairs itself; on the author's own pick they come
# back as warnings. Flags are advisory.
# Every cap is in characters (`**` and `*` not counted), the longest text of the validated deck plus a margin;
# `tests/test_cadrage_v2.py` renders every field at its cap and refuses an overflow. A prompt never types a number:
# it writes `{{cap:step.field}}` (see `prompt_caps`).

_REFLEX_CAPS = {"question": 58, "here": 68}      # one line each, on the reflex box
# (step, field) → cap; a field of several parts « a | b | c » has one cap per part in _PART_CAPS instead
_CAPS: dict[tuple[str, str], int] = {
    ("axe", "title"): 60, ("axe", "variable"): 60, ("axe", "position1"): 40, ("axe", "position2"): 40,
    ("axe", "thesis"): 100, ("axe", "premise"): 70,
    ("resume", "title"): 30, ("resume", "lead"): 91,
    ("logique", "title"): 20, ("logique", "lead"): 60,
    ("moment", "title"): 32, ("moment", "lead"): 76, ("moment", "quote"): 190, ("moment", "reading"): 115,
    ("solution", "title"): 30, ("solution", "lead"): 72,
    ("limites", "title"): 28, ("limites", "lead"): 120,
    ("leviers", "title"): 22, ("leviers", "lead"): 68,
    ("boussole", "title"): 50, ("boussole", "lead"): 68, ("boussole", "pole1"): 24, ("boussole", "pole2"): 24,
    ("boussole", "question1"): 18, ("boussole", "question2"): 18,
    ("boussole", "pro1"): 62, ("boussole", "con1"): 62, ("boussole", "pro2"): 62, ("boussole", "con2"): 62,
    ("boussole", "premise_title"): 28, ("boussole", "premise_text"): 171, ("boussole", "premise_reading"): 190, ("boussole", "premise_label"): 38,
    ("hook", "title"): 84, ("hook", "signature"): 52, ("hook", "article_title"): 84, ("hook", "article_ref"): 42,
    ("hook", "tagline"): 54,
}
for _step in ("resume", "logique", "solution", "limites", "leviers"):
    _CAPS[(_step, "question")] = _REFLEX_CAPS["question"]
    _CAPS[(_step, "here")] = _REFLEX_CAPS["here"]
_CAPS[("moment", "question")] = 62      # the moment slide has the room: its box may take a line more
_CAPS[("moment", "here")] = 112
# the slides with room under their content may take a longer line (the reflex box grows a line upward)
_CAPS[("resume", "here")] = _CAPS[("solution", "here")] = 76

# « a | b | c » fields: (step, field without its digit) → one cap per part
_PART_CAPS: dict[tuple[str, str], tuple[int, ...]] = {
    ("resume", "row"): (18, 106), ("solution", "row"): (22, 78),
    ("logique", "card"): (18, 80, 74), ("limites", "card"): (58, 92, 115),
    ("leviers", "lever"): (28, 80), ("leviers", "lever_note"): (6, 50),
}
_PART_NAMES = {("resume", "row"): ("label", "text"), ("solution", "row"): ("label", "text"),
               ("logique", "card"): ("tag", "claim", "clue"), ("limites", "card"): ("claim", "detail", "clue"),
               ("leviers", "lever"): ("title", "detail")}
# the layout's room, in lines: a line holds about 54 characters of a claim or a detail, 58 of a clue. The two limits
# cards together run to 6 lines of claims and details and 4 of clues at most (the approved deck: 6 and 3, one short
# card and one tall); a solution of five rows has at most three rows that run to two lines (a text of more than 50
# characters, or a label of more than 14).
_LIMITES_LINES = (6, 4)          # (claims and details, clues)
_LIMITES_PER_LINE = (54, 58)
_LONG_ROW = 50
_LONG_LABEL = 14
_LONG_ROWS_OF_FIVE = 3
_CAPTION_WORDS = (100, 190)
_ACCUSING = re.compile(r"\b(biais|manipulation|manipul\w+|mensonges?|trompeu\w+|fallacieu\w+|sophismes?)\b", re.I)
_WE = re.compile(r"\b(nous|notre|nos|on a lu)\b", re.I)    # the deck speaks of « l'article », never of « nous »
_HASHTAG = re.compile(r"#\w+")
_QUOTED = re.compile(r"«[^»]*»")
_LENSES = {l["name"] for l in CANONICAL_LENSES.values()} | {"Qui agit"}
_CONTENT = ("resume", "logique", "moment", "solution", "limites", "leviers")    # the steps that end on a reflex
_REQUIRED = {"axe": ("title", "variable", "position1", "position2", "thesis"),
             "resume": ("title", "lead", "row1", "row2", "row3", "row4"),
             "logique": ("title", "lead", "card1", "card2", "card3"),
             "moment": ("title", "lead", "quote", "reading"),
             "solution": ("title", "lead", "row1", "row2", "row3", "row4"),
             "limites": ("title", "lead", "card1", "card2"),
             "leviers": ("title", "lead", "lever1", "lever2", "lever3"),
             "boussole": ("title", "lead", "pole1", "pole2", "question1", "pro1", "con1", "question2", "pro2", "con2"),
             "hook": ("title", "signature", "article_title", "tagline")}
for _step in _CONTENT:
    _REQUIRED[_step] = _REQUIRED[_step] + ("lens", "question", "here")
# the fields a speaker's own words fill: a quotation, so « nous » and the like are not ours there
_VERBATIM = {("hook", "title"), ("moment", "quote")}
_BOLD = re.compile(r"\*\*|(?<!\*)\*(?!\*)")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", re.sub(r"[^\w']+", " ", s)).strip()


def _plain_len(s: str) -> int:
    return len(_BOLD.sub("", s))


def _words(s: str) -> int:
    return len(re.sub(r"\*\*", "", s).split())


def _parts(value: str, n: int) -> list[str]:
    """`value` cut at « | » into `n` trimmed parts, the last one keeping any further bar."""
    parts = [p.strip() for p in value.split("|", n - 1)]
    return parts + [""] * (n - len(parts))


def _in_source(quote: str, article: str) -> bool:
    """A quotation is in the text word for word; an ellipsis (« … », « [...] ») lets its pieces stand apart."""
    text = _norm(article)
    pieces = [p for p in re.split(r"\s*(?:\[\s*(?:…|\.\.\.)\s*\]|…|\.\.\.)\s*", _BOLD.sub("", quote)) if _norm(p)]
    return bool(pieces) and all(_norm(p) in text for p in pieces)


# the lines that must lead to the axe: (step, field)
_AXIS_FIELDS = (("resume", "title"), ("logique", "lead"), ("moment", "reading"), ("solution", "lead"),
                ("limites", "lead"), ("leviers", "lead"), ("boussole", "title"))   # not the hook: its title is the author's own sentence


def _axis_flags(step: str, fields: dict[str, Any], fragments: dict[str, dict]) -> list[str]:
    """Advisory: a line that shares no key word with the axe is written for something else."""
    axe = fragments.get("axe", {}).get("axe")
    if not axe:
        return []
    stems = set().union(*(_stems(_plain(axe.get(k, ""))) for k in ("title", "variable", "position1", "position2", "thesis")))
    return [f"{step}.{name} shares no key word with the axis (« {axe.get('variable', '')} »)"
            for s, name in _AXIS_FIELDS if s == step and str(fields.get(name, "")).strip()
            and not _stems(_plain(fields[name])) & stems]


def _reflexes(fragments: dict[str, dict], before: str) -> list[tuple[str, dict]]:
    """The reflex of each content slide before `before`, in order (the step itself may already be in `fragments`)."""
    earlier = _CONTENT[:_CONTENT.index(before)] if before in _CONTENT else ()
    return [(s, fragments[s][s]["reflex"]) for s in earlier if s in fragments and fragments[s].get(s, {}).get("reflex")]


def _reflex_flags(step: str, fields: dict[str, Any], fragments: dict[str, dict]) -> list[str]:
    """Advisory: a reflex that repeats an earlier one (the same question, or a lens already used on two slides)."""
    if step not in _CONTENT:
        return []
    flags, earlier = [], _reflexes(fragments, step)
    q = _stems(_plain(str(fields.get("question", ""))))
    for s, r in earlier:
        other = _stems(_plain(r.get("question", "")))
        if q and other and len(q & other) / min(len(q), len(other)) >= 0.7:
            flags.append(f"{step}.question repeats the reflex of {s} (« {r.get('question', '')} ») — each slide asks something else")
    if fields.get("lens") and sum(r.get("lens") == fields["lens"] for _, r in earlier) >= 2:
        flags.append(f"{step}.lens ({fields['lens']}) is already the lens of two slides — vary the lens")
    return flags


_CONCLUDES = re.compile(r"\b(donc|prouve|prouvent|démontre\w*|confirme\w*|c'est la preuve|on voit que)\b", re.I)


def _clue_flags(step: str, fields: dict[str, Any]) -> list[str]:
    """Advisory: a clue is a landmark (a date, an example, an organisation), never a conclusion; two clues of a slide differ."""
    flags, clues = [], []
    for name, value in fields.items():
        key = re.sub(r"\d+$", "", name)
        if (step, key) in (("logique", "card"), ("limites", "card")) and str(value).strip():
            clue = _parts(value, 3)[2]
            clues.append((name, clue))
            if _CONCLUDES.search(clue):
                flags.append(f"{step}.{name}: the clue reads as a conclusion — give a landmark (a date, an example, an organisation)")
    for i, (a, ca) in enumerate(clues):
        for b, cb in clues[i + 1:]:
            sa, sb = _stems(_plain(ca)), _stems(_plain(cb))
            if sa and sb and len(sa & sb) / min(len(sa), len(sb)) >= 0.8:
                flags.append(f"{step}: the clues of {a} and {b} say the same thing")
    flags += _limites_clue_flags(step, fields)
    return flags


_NARROWING = re.compile(r"service public|fonction publique|agents? publics?|élèves|étudiants|secteur (?:public|privé)|salariés du privé", re.I)


def _limites_clue_flags(step: str, fields: dict[str, Any]) -> list[str]:
    """Advisory, no model: the clue of a limites card is where its detail can be checked. It shares at least one word
    with the claim or the detail (else it is a landmark of the same theme, not of this card), and it brings no
    restricting word (public service, pupils…) that the claim does not carry (else it checks a narrower claim)."""
    flags = []
    if step != "limites":
        return flags
    for name, value in fields.items():
        if re.sub(r"\d+$", "", name) != "card" or not str(value).strip():
            continue
        claim, detail, clue = _parts(value, 3)
        if not clue:
            continue
        card = _plain(f"{claim} {detail}")
        if not (_stems(_plain(clue)) - _STRUCTURAL) & (_stems(card) - _STRUCTURAL):
            flags.append(f"{step}.{name}: the clue shares no word with the claim or the detail — it must let one check what "
                         f"the detail says, not name a source of the same theme")
        narrow = {m.group(0).lower() for m in _NARROWING.finditer(_plain(clue))} - {m.group(0).lower() for m in _NARROWING.finditer(card)}
        if narrow:
            flags.append(f"{step}.{name}: the clue is narrower than the claim (« {', '.join(sorted(narrow))} », which the card does not say) "
                         f"— same population as the claim")
    return flags


def _note_error(step: str, name: str, value: str) -> str | None:
    kind, _, text = value.partition("|")
    if kind.strip().lower() not in ("source", "remarque") or not text.strip():
        return f"{step}.{name} must read « source | texte » or « remarque | texte »"
    return None


_HARD_TELLS = load_hard_tells()     # the author's recurring formulas (ai_tells.yml, `hard: true`)
_VERBATIM = {("moment", "quote"), ("hook", "title")}   # the media's own words: no wording rule applies
_REFERENCE = re.compile(r"\b(?:carte|cartes|slide|slides|étape|étapes|bloc|blocs)\s+(?:n°\s*)?\d", re.I)
_LEVER_LIMIT = re.compile(r"\bmais\b|[;.]\s*(?:dépend|suppose|exige|demande|prend|pèse)\b", re.I)
_STRUCTURAL = {"const", "expli", "solut", "enjeu", "artic", "slide", "carte", "ligne", "texte", "lectu", "choix", "vérif"}   # words of every slide
_GENERIC_TAGS = {"le mécanisme", "ce qui en découle", "pourquoi", "le point de départ", "le risque", "la cause",
                 "le constat", "la conséquence", "le choix"}


def _outside_quotes(text: str) -> str:
    return re.sub(r"«[^»]*»", lambda m: " " * len(m.group()), text)


def field_errors(step: str, fields: dict[str, Any], fragments: dict[str, dict],
                 article: str | None) -> tuple[list[str], list[str]]:
    """(hard, flags) on one step's fields, given the earlier fragments."""
    hard, flags = [], []
    for name, value in fields.items():
        if not isinstance(value, str):
            continue
        if (cap := _CAPS.get((step, name))) is not None and _plain_len(value) > cap:
            hard.append(f"{step}.{name} is {_plain_len(value)} characters (max {cap})")
        if (step, name) not in _VERBATIM:
            if (m := _REFERENCE.search(value)):
                hard.append(f"{step}.{name} cites a card, step or slide by its number (« {m.group()} »): say it with the words of the slide")
            for pattern, why in _HARD_TELLS:
                if (m := pattern.search(_outside_quotes(value))):
                    hard.append(f"{step}.{name} uses « {m.group()} »: {why}")
        key = re.sub(r"\d+(_note)?$", r"\1", name)      # « lever2_note » → « lever_note »
        parts = _PART_CAPS.get((step, key))
        if parts and value.strip():
            for i, (part, cap_n) in enumerate(zip(_parts(value, len(parts)), parts), 1):
                if _plain_len(part) > cap_n:
                    hard.append(f"{step}.{name}: part {i} is {_plain_len(part)} characters (max {cap_n})")
        if (step, name) not in _VERBATIM:
            if (m := _ACCUSING.search(_QUOTED.sub("", value))):
                hard.append(f"{step}.{name} uses an accusing word « {m.group(0)} » — the carousel gives tools, not verdicts")
            if (m := _WE.search(_QUOTED.sub("", value))) and step != "writing":
                hard.append(f"{step}.{name} says « {m.group(0)} » — the deck speaks of the article, never of « nous »")
    for name in _REQUIRED.get(step, ()):
        if not str(fields.get(name, "")).strip():
            hard.append(f"{step}.{name} is empty")
    if step == "axe" and fields.get("position1") and _norm(fields["position1"]) == _norm(fields.get("position2", "")):
        hard.append("axe.position2 repeats position1 — two identical positions are no arbitrage")
    # the multi-part fields
    for name, value in fields.items():
        if not isinstance(value, str) or not value.strip():
            continue
        key = re.sub(r"\d+$", "", name)
        if (step, key) in _PART_NAMES:
            n = len(_PART_NAMES[(step, key)])
            if not all(_parts(value, n)):
                hard.append(f"{step}.{name} must read « {' | '.join(_PART_NAMES[(step, key)])} »")
    if step == "limites":
        cards = [_parts(fields[n], 3) for n in ("card1", "card2") if str(fields.get(n, "")).strip()]
        n = lambda text, per: -(-_plain_len(text) // per)   # noqa: E731
        body = sum(n(c[0], _LIMITES_PER_LINE[0]) + n(c[1], _LIMITES_PER_LINE[0]) for c in cards)
        clues = sum(n(c[2], _LIMITES_PER_LINE[1]) for c in cards)
        if body > _LIMITES_LINES[0] or clues > _LIMITES_LINES[1]:
            hard.append(f"limites: the two cards run to about {body} lines of claims and details (max {_LIMITES_LINES[0]}) "
                        f"and {clues} of clues (max {_LIMITES_LINES[1]}): the slide has no room")
    if step == "solution":
        rows = [_parts(fields[n], 2) for n in ("row1", "row2", "row3", "row4", "row5") if str(fields.get(n, "")).strip()]
        if len(rows) == 5 and sum(_plain_len(t) > _LONG_ROW or _plain_len(lab) > _LONG_LABEL for lab, t in rows) > _LONG_ROWS_OF_FIVE:
            hard.append(f"solution: with five rows, at most {_LONG_ROWS_OF_FIVE} may run to two lines "
                        f"(a text over {_LONG_ROW} characters, or a label over {_LONG_LABEL}): the slide has no room")
    if step == "leviers":
        for n in ("lever1", "lever2", "lever3"):
            if str(fields.get(n, "")).strip() and (m := _LEVER_LIMIT.search(_parts(fields[n], 2)[1] if len(_parts(fields[n], 2)) > 1 else "")):
                hard.append(f"leviers.{n}: the detail says how the lever acts, never its limit (« {m.group().strip()} »): the limits are slide 6's")
        notes = [n for n in ("lever1_note", "lever2_note", "lever3_note") if str(fields.get(n, "")).strip()]
        for n in notes:
            if (e := _note_error(step, n, fields[n])):
                hard.append(e)
        if len(notes) > 1:
            hard.append("leviers: one note at most under the three levers")
    if step == "logique":
        for n in ("card1", "card2", "card3"):
            tag = _plain(_parts(str(fields.get(n, "")), 3)[0]).strip().lower() if str(fields.get(n, "")).strip() else ""
            if tag in _GENERIC_TAGS:
                flags.append(f"logique.{n}: the tag « {tag} » is a generic role, not what the card says")
    if step in _CONTENT:
        lens = str(fields.get("lens", "")).strip()
        if lens and lens not in _LENSES:
            hard.append(f"{step}.lens must be one of {', '.join(sorted(_LENSES))}")
        if str(fields.get("question", "")).strip() and not fields["question"].strip().endswith("?"):
            hard.append(f"{step}.question must end with « ? »")
        if step == "resume" and str(fields.get("lens", "")).strip() == "Fait ou opinion":
            hard.append("resume.lens « Fait ou opinion » fits any summary: ask where to check the slide's most precise claim (« Sources » or « Chiffres »)")
        body = _stems(_plain(" ".join(str(v) for k, v in fields.items()
                                      if isinstance(v, str) and k not in ("lens", "question", "here")))) - _STRUCTURAL
        asked = _stems(_plain(f"{fields.get('question', '')} {fields.get('here', '')}")) - _STRUCTURAL
        if str(fields.get("question", "")).strip() and str(fields.get("here", "")).strip() and not asked & body:
            hard.append(f"{step}: the reflex names nothing precise from the slide (a figure, a term, a name it holds): it is generic")
        qs = _stems(_plain(str(fields.get("question", "")))) - _STRUCTURAL
        if len(qs) >= 3 and len(qs & body) / len(qs) >= 0.8:
            flags.append(f"{step}.question restates what the slide already says: ask about what it does not show")
        here = str(fields.get("here", "")).strip()
        if here and not here[0].isupper():
            hard.append(f"{step}.here must start with a capital letter — it is a sentence of its own, the slide prints no prefix")
    if step == "moment" and article and fields.get("quote") and not _in_source(fields["quote"], article):
        hard.append("moment.quote is not in the source word for word")
    if step == "hook":
        if article and fields.get("title") and not _in_source(fields["title"], article):
            hard.append("hook.title is not in the source word for word — it is the author's own claim")
        if str(fields.get("tagline", "")).strip() and "\n" not in fields["tagline"]:
            hard.append("hook.tagline must be on two lines (a line break between)")
        if str(fields.get("tagline", "")).strip() and "\n" in fields["tagline"]:
            first = fields["tagline"].split("\n")[0]
            if first.count(",") >= 2:
                hard.append("hook.tagline: the first line is a list of words — write a phrase with a verb that says what the reader gets")
        flat = lambda s: re.sub(r"[«»\"'’\s]+", " ", _plain(str(s))).strip().lower()   # noqa: E731
        if fields.get("article_title") and fields.get("title") and flat(fields["article_title"]) == flat(fields["title"]):
            hard.append("hook.article_title repeats the hook title — say what the source is (an interview, a column…) and with whom")
    if step == "boussole":
        given = [str(fields.get(n, "")).strip() for n in ("premise_title", "premise_text")]
        if any(given) and not all(given):
            hard.append("boussole.premise_title and premise_text go together (both, or neither)")
        for extra in ("premise_reading", "premise_label"):
            if str(fields.get(extra, "")).strip() and not all(given):
                hard.append(f"boussole.{extra} needs the premise block")
    if step == "writing":
        tags = _HASHTAG.findall(fields.get("caption", ""))
        if len(tags) != 4:
            hard.append(f"writing.caption has {len(tags)} hashtag(s), must have 4")
        if not _CAPTION_WORDS[0] <= _words(fields.get("caption", "")) <= _CAPTION_WORDS[1]:
            hard.append(f"writing.caption is {_words(fields.get('caption', ''))} words (aim for about 150)")
    return hard, flags + _axis_flags(step, fields, fragments) + _reflex_flags(step, fields, fragments) + _clue_flags(step, fields)


_NOT_BODY = {"title", "lens", "question", "here", "reason"}     # the label and the reflex are not what an option says
_SIMILAR = 0.4      # calibrated on the Aeon deck: two options sharing whole rows scored 0.55, unrelated ones stayed under 0.3


def _body_stems(fields: dict[str, Any]) -> set[str]:
    return _stems(_plain(" ".join(v for k, v in fields.items() if isinstance(v, str) and k not in _NOT_BODY)))


def similar_option_flags(options: list[Option]) -> None:
    """Advisory: two options of one step that repeat much of each other's wording (the key words of their bodies mostly
    overlap) are close to one option twice; each names the other so the author can ask for another angle. It catches
    shared lines, not a paraphrase of the same idea."""
    stems = {o.id: _body_stems(o.fields) for o in options}
    for i, a in enumerate(options):
        for b in options[i + 1:]:
            sa, sb = stems[a.id], stems[b.id]
            if sa and sb and len(sa & sb) / len(sa | sb) >= _SIMILAR:
                a.flags.append(f"repeats much of option {b.id} — ask for another angle, not another wording")
                b.flags.append(f"repeats much of option {a.id} — ask for another angle, not another wording")


def prompt_caps() -> dict[str, int]:
    """Every cap a prompt may quote, by name (« {{cap:resume.row.text}} »): the prompts never write the numbers,
    so they cannot drift from the rules the options are checked against."""
    caps = {f"{s}.{f}": n for (s, f), n in _CAPS.items()} | {"limites.cards.lines": _LIMITES_LINES[0], "limites.cards.clue_lines": _LIMITES_LINES[1],
                                                           "solution.row.long": _LONG_ROW}
    for (s, f), parts in _PART_CAPS.items():
        for i, n in enumerate(parts):
            names = _PART_NAMES.get((s, f), ("kind", "text"))
            caps[f"{s}.{f}.{names[i]}"] = n
    return caps


_CAP = re.compile(r"\{\{cap:([\w.]+)\}\}")


def fill_caps(text: str) -> str:
    caps = prompt_caps()
    return _CAP.sub(lambda m: str(caps[m.group(1)]), text)


# ── Fragments and assembly ──────────────────────────────────────────────────

def _note_of(value: str) -> dict | None:
    value = str(value).strip()
    if not value:
        return None
    kind, _, text = value.partition("|")
    return {"kind": "remark" if kind.strip().lower().startswith("rem") else "source", "text": text.strip() or kind.strip()}


def _reflex_of(f: dict) -> dict:
    return {"lens": f.get("lens", ""), "question": f.get("question", ""), "here": f.get("here", "")}


def _rows(f: dict, names: tuple[str, ...]) -> list[dict]:
    out = []
    for name in names:
        if str(f.get(name, "")).strip():
            label, text = _parts(f[name], 2)
            out.append({"label": label, "text": text})
    return out


def to_fragment(step: Step, option: Option) -> dict:
    f = option.fields
    head = {"title": f.get("title", ""), "lead": f.get("lead", "")}
    if step.name == "axe":
        return {"axe": {k: f.get(k, "") for k in ("title", "variable", "position1", "position2", "thesis", "premise")}}
    if step.name == "resume":
        return {"resume": head | {"rows": _rows(f, ("row1", "row2", "row3", "row4")), "reflex": _reflex_of(f)}}
    if step.name == "logique":
        cards = []
        for name in ("card1", "card2", "card3"):
            if str(f.get(name, "")).strip():
                tag, claim, clue = _parts(f[name], 3)
                cards.append({"tag": tag, "claim": claim, "clue": clue})
        return {"logique": head | {"cards": cards, "reflex": _reflex_of(f)}}
    if step.name == "moment":
        return {"moment": {"title": f.get("title", ""), "lead": f.get("lead", ""), "quote": f.get("quote", ""), "reading": f.get("reading", ""),
                           "reflex": _reflex_of(f)}}
    if step.name == "solution":
        return {"solution": head | {"rows": _rows(f, ("row1", "row2", "row3", "row4", "row5")), "reflex": _reflex_of(f)}}
    if step.name == "limites":
        cards = []
        for name in ("card1", "card2"):
            if str(f.get(name, "")).strip():
                claim, detail, clue = _parts(f[name], 3)
                cards.append({"claim": claim, "detail": detail, "clue": clue})
        return {"limites": head | {"cards": cards, "reflex": _reflex_of(f)}}
    if step.name == "leviers":
        levers = []
        for i in (1, 2, 3):
            if str(f.get(f"lever{i}", "")).strip():
                title, detail = _parts(f[f"lever{i}"], 2)
                lever = {"title": title, "detail": detail}
                if (note := _note_of(f.get(f"lever{i}_note", ""))):
                    lever["note"] = note
                levers.append(lever)
        return {"leviers": head | {"levers": levers, "reflex": _reflex_of(f)}}
    if step.name == "boussole":
        options = [{"question": f.get(f"question{i}", ""), "pro": f.get(f"pro{i}", ""), "con": f.get(f"con{i}", "")}
                   for i in (1, 2) if str(f.get(f"question{i}", "")).strip()]
        b = head | {"pole1": f.get("pole1", ""), "pole2": f.get("pole2", ""), "options": options}
        if str(f.get("premise_title", "")).strip():
            b["premise"] = {"title": f["premise_title"], "text": f.get("premise_text", ""),
                            "reading": f.get("premise_reading", ""), "label": f.get("premise_label", "")}
        return {"boussole": b}
    if step.name == "hook":
        return {"hook": {k: f.get(k, "") for k in ("title", "signature", "article_title", "article_ref", "tagline")}}
    return {"caption": f.get("caption", "")}


def _merge(into: dict, frag: dict) -> None:
    for k, v in frag.items():
        if isinstance(v, dict) and isinstance(into.get(k), dict):
            _merge(into[k], v)
        else:
            into[k] = v


def assemble(fragments: dict[str, dict]) -> dict:
    deck: dict = {}
    for step in STEPS:
        if step.name in fragments:
            _merge(deck, copy.deepcopy(fragments[step.name]))
    return deck


# ── Generating a step ───────────────────────────────────────────────────────

def _response_model(step: Step):
    if step.option_model is None:
        return WritingCopy
    proposal = create_model(f"{step.name.title()}Proposal", __base__=step.option_model, reason=(str, ...))
    return create_model(f"{step.name.title()}Response", options=(list[proposal], ...), recommended=(list[int], ...))


def _prompt(step: Step) -> str:
    body = fill_caps((_PROMPTS / f"{step.n}_{step.name}.md").read_text(encoding="utf-8"))
    if step.option_model is None:
        return body
    return (_PROMPTS / "0_options.md").read_text(encoding="utf-8") + "\n" + body


def examples_for(step: Step) -> str:
    """The author's past decisions for this step (`examples/<n>_<step>.md`), "" when there are none."""
    path = _PROMPTS / "examples" / f"{step.n}_{step.name}.md"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _to_options(proposals: list, rejected: list[Option]) -> list[Option]:
    used = {o.id for o in rejected}
    out = []
    for p in proposals:
        oid = next(c for c in string.ascii_lowercase if c not in used)
        used.add(oid)
        out.append(Option(id=oid, slot="a", reason=p.reason, fields=p.model_dump(mode="json", exclude={"reason"})))
    return out


def _message(step: Step, full: ArticleFullAnalysis, fragments: dict, article_text: str | None,
             rejected: list[Option], remarks: list[str]) -> str:
    parts = [_full_analysis_context(full, step.analysis_slice)]
    if article_text:
        parts.append(f"MÉDIA (transcription ou texte) :\n{article_text.strip()}")
    plan = (fragments.get("plan") or {}).get("text")
    chosen = {k: v for k, v in fragments.items() if k != "plan"}
    if chosen:
        parts.append(f"CHOIX FIXÉS (ne les réécris pas) :\n{_j(chosen)}")
    if plan:
        parts.append(f"PLAN (fixé par l'auteur : écris POUR la ligne de ta slide) :\n{plan.strip()}")
    parts += [fill_caps((_PROMPTS / "0_shared.md").read_text(encoding="utf-8")), _prompt(step)]
    if step.option_model is not None and (examples := examples_for(step)):
        parts.append(f"EXEMPLES (décisions passées de l'auteur) :\n{examples}")
    if rejected:
        parts.append(f"DÉJÀ PROPOSÉES ET ÉCARTÉES :\n{_j([o.fields for o in rejected])}")
    if remarks:
        parts.append("REMARQUES DE L'AUTEUR :\n" + "\n".join(f"- {r}" for r in remarks))
    if (directive := medium_directive(full.article_metadata.medium)):
        parts.append(directive)
    return "\n\n---\n\n".join(parts)


# ── The plan ────────────────────────────────────────────────────────────────
# One page written once the axe is picked and before any slide: what each slide is for. The author edits it by hand;
# the pipeline only passes its text on (no parser). The few checks below only let a generated plan repair itself.

class PlanCopy(BaseModel):
    plan: str


_PLAN_LABELS = ("Promesse", "Thèse", "Question finale", "Dans le cadre")


def plan_errors(text: str) -> list[str]:
    """What a generated plan must have to be worth the author's time: its four labelled lines, the question ending
    in « ? » within the slide-8 title's cap, and one table row for each of slides 1 to 8."""
    errors = []
    for label in _PLAN_LABELS:
        if not re.search(rf"^{label} : \S", text, re.M):
            errors.append(f"plan: the line « {label} : … » is missing")
    if (q := re.search(r"^Question finale : (.+)$", text, re.M)):
        question = q.group(1).strip()
        if not question.endswith("?"):
            errors.append("plan: « Question finale » must end in « ? »")
        if _plain_len(question) > (cap := _CAPS[("boussole", "title")]):
            errors.append(f"plan: « Question finale » is {_plain_len(question)} characters (max {cap})")
    rows = re.findall(r"^\|\s*(\d+)\s*\|", text, re.M)
    if rows != [str(n) for n in range(1, 9)]:
        errors.append(f"plan: the table must have one row for each of slides 1 to 8, in order (found {rows})")
    table = parse_table(text)
    for col in ("Titre", "Lead"):
        if not any(h.lower() == col.lower() for h in table.header):
            errors.append(f"plan: the table needs a « {col} » column (a draft title and lead for each slide)")
    if table.header and len(table.rows) != len(rows):
        errors.append("plan: every row of the table needs one cell per column (use « — » for none)")
    return errors


def generate_plan(full: ArticleFullAnalysis, fragments: dict[str, dict], article_text: str | None,
                  no_api: bool) -> str:
    """One model call for the deck's plan, from the analysis, the media and the picked axe. Returns the Markdown;
    an answer still breaking `plan_errors` after the retries raises."""
    parts = [_full_analysis_context(full, 3)]
    if article_text:
        parts.append(f"MÉDIA (transcription ou texte) :\n{article_text.strip()}")
    parts.append(f"CHOIX FIXÉS (ne les réécris pas) :\n{_j(fragments)}")
    parts += [fill_caps((_PROMPTS / "0_shared.md").read_text(encoding="utf-8")),
              fill_caps((_PROMPTS / "plan.md").read_text(encoding="utf-8"))]
    if (directive := medium_directive(full.article_metadata.medium)):
        parts.append(directive)
    data = _call_with_retry("\n\n---\n\n".join(parts), PlanCopy.model_json_schema(),
                            validator=lambda d: plan_errors(PlanCopy.model_validate(d).plan),
                            no_api=no_api, label="plan")
    return PlanCopy.model_validate(data).plan.strip() + "\n"


def plan_path(steps_dir: Path) -> Path:
    return steps_dir.parent / "plan.md"


def read_plan(steps_dir: Path | None) -> str | None:
    """The author's plan, or None when there is none yet (or it is empty)."""
    if steps_dir is None:
        return None
    path = plan_path(steps_dir)
    text = path.read_text(encoding="utf-8").strip() if path.exists() else ""
    return text or None


def _ensure_plan(full, fragments: dict[str, dict], article_text: str | None, no_api: bool,
                 steps_dir: Path | None) -> str:
    """The plan every step after the axe is written for. With none on disk, write it and stop: it is the author's
    file, in guided and in unattended runs alike. With no folder to keep it in, it is generated and used."""
    if (plan := read_plan(steps_dir)):
        return plan
    print("Adaptation cadrage — le plan…", file=sys.stderr, flush=True)
    text = generate_plan(full, {"axe": fragments["axe"]}, article_text, no_api)
    if steps_dir is None:
        return text
    plan_path(steps_dir).write_text(text, encoding="utf-8")
    try:
        print(f"Revue du plan : {review_the_plan(steps_dir, article_text, no_api)}", file=sys.stderr, flush=True)
    except Exception as e:    # advisory: the plan is written, the author can still read and correct it
        print(f"  ⚠  la revue du plan a échoué : {e}", file=sys.stderr)
    raise AwaitingPlan(plan_path(steps_dir))


# ── The review of the plan ──────────────────────────────────────────────────
# The generic review (`tools/plan_review.py`) reads the axe and the plan as text; what is specific to this deck goes in
# as extra rules. It writes `review/plan_review.md` beside the plan and applies nothing: the author keeps, edits or
# deletes each finding, then `plan-review --apply`. A failure is reported, never raised.

PLAN_REVIEW_RULES = """\
- The last slide is the reader's choice between the axe's two positions. Its title is the plan's final question: it states both positions in neutral words of equal weight and ends in « ? ». A final question that favours one position, or a last slide that settles the choice, is a finding.
- Slides up to the fifth stay within what the source says; the sixth and the seventh rest on general knowledge and lead to the last slide's question. A slide marked « hors cadre » must not report its ideas as the source's.
- The axe's premise is meant to settle between the two positions: do not flag that it does. Flag it only if it is stated as a fact when it is only the speaker's claim.
- The first slide's title is a sentence of the source chosen at a later step: leave it out of the review.
"""


def _axe_items(steps_dir: Path) -> list[tuple[str, str]]:
    sf, _ = _load(steps_dir, STEP_BY_NAME["axe"])
    axe = (sf.fragment or {}).get("axe", {}) if sf is not None else {}
    return [(k, str(v)) for k, v in axe.items() if str(v).strip()]


def review_the_plan(steps_dir: Path, article_text: str | None, no_api: bool) -> Path:
    """Review the plan on disk against the picked axe and write the report beside it."""
    from tools.plan_review import run_review, write_review
    plan = read_plan(steps_dir)
    if plan is None:
        raise ChoiceError(f"no plan to review: run `produce` to write {plan_path(steps_dir)}")
    axe = _axe_items(steps_dir)
    review = run_review(plan, axe, article_text, PLAN_REVIEW_RULES, no_api)
    title = plan.splitlines()[0].removeprefix("# Plan — ").strip() if plan.strip() else "plan"
    return write_review(plan_path(steps_dir), review, plan, axe, title, axe_fix_prefix="fix axe.")


def _stamp(base: str, before: list[dict], plan: str | None) -> str:
    """A step's stamp: the inputs, the earlier picks, and the plan (every step after the axe depends on it)."""
    return stamp_for(base, before + ([{"plan": plan}] if plan else []))


def _failed(step: Step, steps_dir: Path | None, data, errors: list[str]) -> RuntimeError:
    where = ""
    if steps_dir is not None:
        steps_dir.mkdir(parents=True, exist_ok=True)
        path = steps_dir / f"{step.n}_{step.name}.failed.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        where = f" (raw answer saved to {path})"
    return RuntimeError(f"step {step.n} ({step.name}): the model's answer is still invalid after the retries"
                        f"{where}:\n" + "\n".join(f"- {e}" for e in errors))


CLARIFY = False     # `--clarify`: the cold reader reads each generated option and sends an unclear one back once (agent/cadrage_option_clarity.py)


def generate(step: Step, full: ArticleFullAnalysis, fragments: dict[str, dict], article_text: str | None,
             no_api: bool, rejected: list[Option] = [], remarks: list[str] = [],
             steps_dir: Path | None = None) -> StepFile:
    """One model call for `step`'s options (writing: its copy), checked against the
    rules. Nothing is picked. An answer still breaking a hard rule after the
    retries raises RuntimeError."""
    model = _response_model(step)
    message = _message(step, full, fragments, article_text, rejected, remarks)
    if step.option_model is None:
        def check_writing(d):
            return field_errors(step.name, WritingCopy.model_validate(d).model_dump(), fragments, article_text)[0]
        data = _call_with_retry(message, model.model_json_schema(), validator=check_writing,
                                no_api=no_api, label=step.name)
        try:
            fields = WritingCopy.model_validate(data).model_dump()
        except ValidationError as exc:
            raise _failed(step, steps_dir, data, [str(exc)]) from None
        return StepFile(step=step.name, options=[Option(id="a", slot="a", reason="", fields=fields)],
                        recommended=["a"], rejected=rejected, remarks=remarks)

    lo, hi = step.offered

    def validator(data):
        resp = model.model_validate(data)
        errors = []
        if not lo <= len(resp.options) <= hi:
            errors.append(f"options: {len(resp.options)} option(s), must have {lo}–{hi}")
        if len(resp.recommended) != 1 or not 0 <= resp.recommended[0] < len(resp.options):
            errors.append("recommended: exactly one valid index")
        for k, o in enumerate(resp.options):
            errors += [f"options[{k}]: {e}" for e in
                       field_errors(step.name, o.model_dump(exclude={"reason"}), fragments, article_text)[0]]
        return errors

    data = _call_with_retry(message, model.model_json_schema(), validator=validator, no_api=no_api, label=step.name)
    try:
        resp = model.model_validate(data)
    except ValidationError as exc:
        raise _failed(step, steps_dir, data, [str(exc)]) from None
    options = _to_options(resp.options, rejected)
    if not options or len(resp.recommended) != 1 or not 0 <= resp.recommended[0] < len(options):
        raise _failed(step, steps_dir, data, ["no option, or no valid recommended index"])
    if CLARIFY:
        from agent.cadrage_option_clarity import clarify
        if (n := clarify(step, options, fragments, article_text, no_api)):
            print(f"  clarté : {n} option(s) réécrite(s) pour combler un écart de lecture", file=sys.stderr)
    for o in options:
        o.flags = field_errors(step.name, o.fields, fragments, article_text)[1]
    similar_option_flags(options)
    return StepFile(step=step.name, options=options, rejected=rejected,
                    recommended=[options[resp.recommended[0]].id], remarks=remarks)


# ── Showing a step ──────────────────────────────────────────────────────────

def format_options(step: Step, sf: StepFile) -> str:
    lines = [f"[{step.name}]"]
    for o in sf.options:
        name = o.fields.get(step.text_field, "")
        lines.append(f"{o.id} — {name}" + (" ★" if o.id in sf.recommended else ""))
        lines += [f"   · {k} : {v}" for k, v in o.fields.items() if k != step.text_field]
        lines.append(f"   ↳ {o.reason}")
        lines += [f"   ⚠ {flag}" for flag in o.flags]
    return "\n".join(lines)


# ── The run ─────────────────────────────────────────────────────────────────

def _pick(step: Step, sf: StepFile, picks: list[str]) -> None:
    sf.picked = list(picks)
    sf.fragment = to_fragment(step, next(o for o in sf.options if o.id == picks[0]))


def pending_step(steps_dir: Path) -> str | None:
    for s in STEPS[:-1]:
        sf, _ = _load(steps_dir, s)
        if sf is not None and not sf.picked:
            return s.name
    return None


def _run(full, no_api, article_text, steps_dir, stop_after, guided) -> CadragePresentation | None:
    if steps_dir is not None:
        _retire_legacy(steps_dir)
    base = base_inputs(full, article_text)
    fragments: dict[str, dict] = {}
    plan: str | None = None
    for step in STEPS:
        if step.name != "axe" and plan is None:
            plan = _ensure_plan(full, fragments, article_text, no_api, steps_dir)
            fragments["plan"] = {"text": plan}
        stamp = _stamp(base, [fragments[s.name] for s in STEPS if s.n < step.n], plan)
        sf, saved = _load(steps_dir, step) if steps_dir is not None else (None, "")
        tag = f"Adaptation cadrage — étape {step.n}/{len(STEPS)} ({step.name})"
        if sf is None or saved != stamp:
            if sf is not None:
                _retire(steps_dir, step, saved)
            print(f"{tag}…", file=sys.stderr, flush=True)
            sf = generate(step, full, fragments, article_text, no_api, steps_dir=steps_dir)
            if not guided or step.option_model is None:    # writing offers no choice
                _pick(step, sf, sf.recommended)
        else:
            print(f"{tag} : {_path(steps_dir, step)} réutilisé", file=sys.stderr, flush=True)
            if not sf.picked and not guided:
                _pick(step, sf, sf.recommended)
            elif sf.picked and not sf.fragment:
                _pick(step, sf, sf.picked)
        if steps_dir is not None:
            _save(steps_dir, sf, stamp)
        if not sf.picked:
            print(format_options(step, sf))
            raise AwaitingChoice(step.name)
        fragments[step.name] = sf.fragment
        hard, flags = field_errors(step.name, next(o for o in sf.options if o.id == sf.picked[0]).fields,
                                   fragments, article_text)
        for e in hard + flags:
            print(f"  ⚠  {e}", file=sys.stderr)
        if step.name == stop_after:
            return None
    return CadragePresentation.model_validate(assemble(fragments))


def adapt(full: ArticleFullAnalysis, no_api: bool = False, article_text: str | None = None,
          steps_dir: Path | None = None, stop_after: str | None = None,
          guided: bool = False) -> CadragePresentation | None:
    """The deck, step by step. Unattended, each step takes its recommended pick;
    guided, the run stops at the first step with no pick and prints its options.
    Returns None when it stops (`stop_after` reached, or a choice awaited)."""
    try:
        return _run(full, no_api, article_text, steps_dir, stop_after, guided)
    except AwaitingChoice as e:
        print(f"Awaiting a choice at step {STEP_BY_NAME[e.step].n} ({e.step})", file=sys.stderr)
        return None
    except AwaitingPlan as e:
        print(f"Awaiting the plan: read and correct {e.path}, then rerun the same command", file=sys.stderr)
        if (review := e.path.parent / "review" / "plan_review.md").exists():
            print(f"  its review is in {review}: delete a finding to refuse it, then "
                  f"`python main.py plan-review {e.path.parent} --apply`", file=sys.stderr)
        return None


# ── Choosing, asking for more, fixing ───────────────────────────────────────

def _earlier(full, steps_dir: Path, step: Step, article_text: str | None) -> tuple[dict, StepFile, str]:
    fragments: dict[str, dict] = {}
    for s in STEPS:
        if s.n >= step.n:
            break
        sf, _ = _load(steps_dir, s)
        if sf is None or not sf.picked:
            raise ChoiceError(f"{s.name} has no pick: run `produce --guided` to reach step {step.n} ({step.name})")
        fragments[s.name] = sf.fragment
    plan = read_plan(steps_dir) if step.n > 1 else None
    if step.n > 1:
        if plan is None:
            raise ChoiceError(f"no plan: run `produce` to write {plan_path(steps_dir)} before step {step.n} ({step.name})")
        fragments["plan"] = {"text": plan}
    sf, saved = _load(steps_dir, step)
    stamp = _stamp(base_inputs(full, article_text), [fragments[s.name] for s in STEPS if s.n < step.n], plan)
    if sf is None or saved != stamp:
        raise ChoiceError(f"step {step.n} ({step.name}) is missing or stale: run `produce --guided` to regenerate it")
    return fragments, sf, stamp


def choose(full, steps_dir: Path, step: str, picks: list[str], edits: dict[str, str],
           reason: str = "", article_text: str | None = None) -> list[str]:
    """Keep `picks[0]` at `step`, with the author's rewrites (`ID` or `ID.field` → text).
    Only the pick itself blocks; hard-rule failures come back as warnings."""
    st = STEP_BY_NAME.get(step)
    if st is None or st.option_model is None:
        raise ChoiceError(f"{step!r} offers no options — steps: {', '.join(STEP_NAMES)}")
    fragments, sf, stamp = _earlier(full, steps_dir, st, article_text)
    by_id = {o.id: o for o in sf.options}
    valid = list(st.option_model.model_fields)
    for key in edits:
        oid, _, field = key.partition(".")
        if oid not in by_id:
            raise ChoiceError(f"{step}: unknown option {oid!r}")
        if field and field not in valid:
            raise ChoiceError(f"{step}: unknown field {field!r} — the options have {', '.join(valid)}")
    if len(picks) != 1 or picks[0] not in by_id:
        raise ChoiceError(f"{step}: keep exactly one of {', '.join(by_id)}")
    offered = [{"id": o.id, "text": o.fields.get(st.text_field, "")} for o in sf.options]
    for key, text in edits.items():
        oid, _, field = key.partition(".")
        by_id[oid].fields[field or st.text_field] = text
        by_id[oid].edited = True
    _pick(st, sf, picks)
    chosen = by_id[picks[0]]
    hard, chosen.flags = field_errors(step, chosen.fields, fragments, article_text)
    _save(steps_dir, sf, stamp)
    log_choice(steps_dir.parent, {"step": step, "event": "pick", "offered": offered,
                                  "picked": picks, "edits": edits, "reason": reason})
    return hard


def more(full, steps_dir: Path, step: str, remark: str = "", article_text: str | None = None,
         no_api: bool = False) -> StepFile:
    """Set the options aside and generate others, told what was rejected and why."""
    st = STEP_BY_NAME.get(step)
    if st is None or st.option_model is None:
        raise ChoiceError(f"{step!r} offers no options — steps: {', '.join(STEP_NAMES)}")
    fragments, sf, stamp = _earlier(full, steps_dir, st, article_text)
    remarks = sf.remarks + ([remark] if remark else [])
    new = generate(st, full, fragments, article_text, no_api, rejected=sf.rejected + sf.options,
                   remarks=remarks, steps_dir=steps_dir)
    _save(steps_dir, new, stamp)
    log_choice(steps_dir.parent, {"step": step, "event": "more", "remark": remark})
    return new


# deck field → (owning step, option field): « <step>.<option field> », and the caption
_FIELD_OWNER = {f"{st.name}.{name}": (st.name, name)
                for st in STEPS if st.option_model is not None for name in st.option_model.model_fields}
_FIELD_OWNER["caption"] = ("writing", "caption")


def fix(full, steps_dir: Path, field: str, text: str, article_text: str | None = None) -> str:
    """Overwrite one field of the picked option of the step that owns it (« <step>.<field> »,
    or `caption`), and rebuild that step's fragment. Nothing is regenerated: the later
    steps are re-stamped."""
    if field not in _FIELD_OWNER:
        raise ChoiceError(f"{field!r} is not a deck field — fields: {', '.join(_FIELD_OWNER)}")
    owner_name, option_field = _FIELD_OWNER[field]
    owner = STEP_BY_NAME[owner_name]
    sf, stamp = _load(steps_dir, owner)
    if sf is None or not sf.fragment:
        raise ChoiceError(f"{owner_name} has no fragment to fix: run `produce` first")
    picked = next(o for o in sf.options if o.id == sf.picked[0])
    before, picked.fields[option_field] = picked.fields.get(option_field, ""), text
    picked.edited = True
    sf.fragment = to_fragment(owner, picked)
    _save(steps_dir, sf, stamp)
    base = base_inputs(full, article_text)
    fragments = [_load(steps_dir, s)[0].fragment if _load(steps_dir, s)[0] else None for s in STEPS]
    for s in STEPS:
        if s.n > owner.n and _path(steps_dir, s).exists():
            before_frags = fragments[:s.n - 1]
            if None in before_frags:
                break
            _path(steps_dir, s).with_suffix(".sha256").write_text(_stamp(base, before_frags, read_plan(steps_dir)))
    log_choice(steps_dir.parent, {"step": owner_name, "event": "fix", "field": field,
                                  "before": before, "after": text})
    return owner_name
