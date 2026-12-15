"""The staged review of a carousel, any archetype: four stages from the whole deck down to the wording, each writing an
editable Markdown file in `review/` (keep a suggestion to accept it, delete it to reject it, rewrite its « Suggestion » to
modify it). A stage is given the files of the earlier stages exactly as the author left them: there is no parser and no
decision log. Report only: nothing in the deck is changed."""
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from agent._base import _call_with_retry
from tools.deck_critic import (_LABEL, _LEAD_GAP, Finding, _norm, _outline, _slide_block, advisory_findings, clean,
                               hard_rule_findings)
from tools.deck_manifest import load
from tools.deck_view import SlideView, view_deck

MAX_FINDINGS = 7
_PROMPTS = Path(__file__).parent.parent / "agent" / "prompts" / "deck_critic"


class StageError(ValueError):
    pass


@dataclass(frozen=True)
class Stage:
    n: int
    slug: str
    title: str
    shape: Literal["structure", "passage"]    # structure: about slides and their arrangement; passage: quotes a passage
    per_slide: bool
    prompt: str
    cap: int = MAX_FINDINGS    # most findings the file may hold
    slide_cap: int = 0         # per-slide stages: most findings one slide may hold (0 = only the file cap)
    sections: bool = False     # the file shows the problems first, then the optional improvements


STAGES: dict[int, Stage] = {s.n: s for s in (
    Stage(1, "goal", "Objectif", "structure", False, "stage1_goal.md", cap=3),
    Stage(2, "flow", "Enchaînement", "structure", False, "stage2_flow.md"),
    Stage(3, "content", "Contenu des slides", "passage", True, "stage3_content.md", slide_cap=3, sections=True),
    Stage(4, "wording", "Formulation", "passage", True, "stage4_wording.md"),
)}


def filename(stage: Stage, previous: bool = False) -> str:
    return f"{stage.n}_{stage.slug}{'.previous' if previous else ''}.md"


class StageFinding(BaseModel):
    slides: list[int] = []
    criterion: str = ""
    severity: Literal["problem", "improvement"] = "improvement"
    constat: str = ""
    quote: str = ""
    why: str
    piste: str = ""
    target: str = ""      # stage 1: promesse, fil or arrivee; stage 2: slide:N (edit a slide) or after:N (add one)
    proposal: str = ""    # stages 1–2: that element's line, rewritten (the whole fix, no alternative)
    gap: int | None = None    # stage 3: the number of the cold-read gap this finding corrects (its severity and criterion come from it)


class Plan(BaseModel):
    """The deck's goal as stage 1 reads it from the slides: what it promises, the question it follows, where it leaves the reader."""
    promesse: str = ""
    fil: str = ""
    arrivee: str = ""


class SlideRole(BaseModel):
    """Stage 2's reading of one slide from its title and subtitle: what it contributes to the story the titles tell."""
    n: int
    title: str = ""
    text: str = ""


class StageOutput(BaseModel):
    plan: Plan = Plan()
    story: str = ""
    slides: list[SlideRole] = []
    findings: list[StageFinding] = []


def select(model: list[StageFinding], fixed: list[StageFinding], cap: int = MAX_FINDINGS) -> list[StageFinding]:
    """The model's findings, problems first, cut at `cap`; the deterministic ones fill what is left."""
    ranked = sorted(model, key=lambda f: f.severity != "problem")
    ranked = ranked[:cap]
    return ranked + fixed[:cap - len(ranked)]


def from_rule(f: Finding) -> StageFinding:
    return StageFinding(slides=[f.slide] if f.slide else [], criterion=f.criterion, severity=f.severity,
                        quote=f.quote, why=f.why, piste=f.suggestion or f.why)


def _short(title: str, limit: int = 40) -> str:
    """A slide's title as a label in a heading: some titles are a whole sentence."""
    return title if len(title) <= limit else title[:limit - 1].rstrip() + "…"


def _where(slides: list[int], titles: dict[int, str] | None = None) -> str:
    name = lambda n: f"{n} ({titles[n]})" if titles and titles.get(n) else str(n)
    if not slides:
        return "deck"
    if len(slides) == 1:
        return f"slide {name(slides[0])}"
    if len(slides) == 2 and slides[1] == slides[0] + 1:
        return f"slides {name(slides[0])} → {name(slides[1])}"
    return "slides " + ", ".join(name(n) for n in slides)


def render(stage: Stage, deck_title: str, findings: list[StageFinding], plan: Plan | None = None,
           story: str = "", slides: list[SlideRole] | None = None, titles: dict[int, str] | None = None) -> str:
    head = [f"# Relecture — étape {stage.n} · {stage.title}        {deck_title}", ""]
    if stage.n == 1:
        return _render_plan(head, findings, plan or Plan())
    if stage.n == 2:
        return _render_flow(head, findings, story, slides or [])
    out = head[:1] + ["Gardez, supprimez ou réécrivez chaque suggestion ; puis lancez l'étape suivante.", ""]
    if not findings:
        out += ["Aucun constat.", ""]

    def block(i: int, f: StageFinding, level: str) -> list[str]:
        label = _LABEL.get(f.criterion, f.criterion)
        lines = [f"{level} {stage.n}.{i} — {_where(f.slides, titles)} · {'à corriger' if f.severity == 'problem' else 'à améliorer'}"
                 + (f" ({label})" if label else "")]
        if f.quote:
            lines.append(f"« {f.quote} »")
        return lines + [f"Pourquoi : {f.why}", f"Suggestion : {f.piste}", ""]

    if not stage.sections:
        for i, f in enumerate(findings, 1):
            out += block(i, f, "##")
        return "\n".join(out).rstrip() + "\n"
    problems = [f for f in findings if f.severity == "problem"]
    improvements = [f for f in findings if f.severity != "problem"]
    out += ["Par slide : " + _tally(findings, titles), ""]
    if problems:
        out += ["## À corriger", ""]
        for i, f in enumerate(problems, 1):
            out += block(i, f, "###")
    if improvements:
        out += ["## Améliorations facultatives", "",
                "À lire après les corrections ; supprimez toute la section si vous n'en voulez pas : un constat laissé ici est "
                "compté comme accepté par les étapes suivantes.", ""]
        for i, f in enumerate(improvements, len(problems) + 1):
            out += block(i, f, "###")
    return "\n".join(out).rstrip() + "\n"


def _tally(findings: list[StageFinding], titles: dict[int, str] | None) -> str:
    """One line: for each slide that has findings, how many are to fix and how many are optional."""
    parts = []
    for n in sorted({k for f in findings for k in f.slides}):
        mine = [f for f in findings if n in f.slides]
        bad = sum(f.severity == "problem" for f in mine)
        label = f"slide {n} ({titles[n]})" if titles and titles.get(n) else f"slide {n}"
        parts.append(f"{label} : " + ", ".join(x for x in (f"{bad} à corriger" if bad else "", f"{len(mine) - bad} à améliorer"
                                                              if len(mine) - bad else "") if x))
    return " · ".join(parts) or "aucun constat"


def _element(text: str, f: StageFinding | None) -> list[str]:
    """An element of the plan: its line, and under it the proposed line and why, when there is a finding."""
    if not f:
        return [text, ""]
    return [f"Actuel : {text}", f"Suggestion : {f.proposal}", f"Pourquoi : {f.why}", ""]


def _render_plan(head: list[str], findings: list[StageFinding], plan: Plan) -> str:
    """Stage 1's file: the deck's goal in three elements, a suggestion under each one that needs it."""
    by = {f.target: f for f in findings}
    out = head + ["Ce que le carrousel cherche à faire, tel qu'il ressort des slides. Cette étape fixe la cible : elle ne modifie pas "
                  "le carrousel, l'étape suivante relève les écarts entre les slides et cette cible. Sous un élément à revoir : "
                  "gardez la ligne « Suggestion » pour l'adopter, supprimez-la pour garder l'actuelle, réécrivez-la pour "
                  "l'ajuster ; puis lancez l'étape suivante.", ""]
    for key, title, text in (("promesse", "Promesse", plan.promesse), ("fil", "Fil", plan.fil),
                             ("arrivee", "Arrivée", plan.arrivee)):
        out += [f"## {title}", ""] + _element(text, by.get(key))
    return "\n".join(out).rstrip() + "\n"


def _render_flow(head: list[str], findings: list[StageFinding], story: str, slides: list[SlideRole]) -> str:
    """Stage 2's file: the story the titles tell, then every slide with its role and, where needed, one suggestion."""
    by = {f.target: f for f in findings}
    out = head + ["Les titres et sous-titres lus de la première à la dernière slide. Sous une slide à revoir : gardez la ligne "
                  "« Suggestion » pour l'adopter, supprimez-la pour garder la slide telle quelle, réécrivez-la pour l'ajuster ; "
                  "puis lancez l'étape suivante.", "",
                  "## Histoire racontée par les titres", "", story.strip() or "(non écrite)", "", "## Slide par slide", ""]
    for r in slides:
        f = by.get(f"slide:{r.n}")
        out += [f"### {r.n}. {r.title}".rstrip(". "), ""] + ([f"Actuel : {r.text}", ""] if not f else _element(r.text, f))
        added = by.get(f"after:{r.n}")
        if added:
            out += [f"### Nouvelle slide après la slide {r.n} ({r.title})", "",
                    f"Suggestion : {added.proposal}", f"Pourquoi : {added.why}", ""]
    return "\n".join(out).rstrip() + "\n"


def goal_errors(plan: Plan, texts: dict[int, str]) -> list[str]:
    """The promise and the arrival start from a line of the deck, quoted word for word: that is what makes a suggestion
    a replacement the author can paste."""
    hay = _norm(" ".join(texts.values()))
    errors = []
    for key in ("promesse", "arrivee"):
        quoted = re.findall(r"«\s*(.+?)\s*»", getattr(plan, key))
        if not any(_norm(q) in hay for q in quoted if q.strip()):
            errors.append(f"plan.{key} must quote, between « », a line of the deck word for word, then its place")
    return errors


def slide_errors(slides: list[SlideRole], slide_numbers: list[int]) -> list[str]:
    """Stage 2 reads every slide: one entry each, in order."""
    got = [r.n for r in slides]
    return [] if got == slide_numbers else [f"slides must hold one entry per slide, in order: {slide_numbers}, got {got}"]


def target_errors(findings: list[StageFinding], slide_numbers: list[int], n: int) -> list[str]:
    """A finding names one element, once, and proposes the line that replaces it. Stage 1: the goal's three elements;
    stage 2: a slide to edit (`slide:N`) or to add after slide N (`after:N`)."""
    valid = ({"promesse", "fil", "arrivee"} if n == 1
             else {f"slide:{k}" for k in slide_numbers} | {f"after:{k}" for k in slide_numbers})
    errors, seen = [], set()
    for i, f in enumerate(findings):
        if f.target not in valid:
            errors.append(f"findings[{i}].target « {f.target} » must be one of: {', '.join(sorted(valid))}")
        elif f.target in seen:
            errors.append(f"findings[{i}].target « {f.target} » is already taken: one finding per element")
        seen.add(f.target)
        if not f.proposal.strip():
            errors.append(f"findings[{i}] needs a proposal: the line rewritten")
    return errors


# ── what a stage is given ───────────────────────────────────────────────────

_CONTEXT_HEAD = ("CE QUE L'AUTEUR A DÉCIDÉ JUSQU'ICI (les fichiers des étapes précédentes, tels qu'il les a laissés ; "
                 "un constat absent a été écarté ; un texte qu'il a ajouté ou réécrit est une décision) :")


def earlier_context(review_dir: Path, n: int) -> str:
    """The files of the stages before `n`, as they are on disk. Stage 1 has none; a missing file of stage n-1 is refused."""
    if n == 1:
        return ""
    prev = review_dir / filename(STAGES[n - 1])
    if not prev.exists():
        raise StageError(f"{prev} does not exist: run `python main.py review <deck> --stage {n - 1}` first")
    parts = [_CONTEXT_HEAD]
    for k in range(1, n):
        f = review_dir / filename(STAGES[k])
        if f.exists():
            parts.append(f"FICHIER {f.name}\n{f.read_text(encoding='utf-8')}")
    return "\n\n".join(parts)


def title_and_lead(v: SlideView) -> tuple[str, str]:
    """A slide's title and the line right under it (its subtitle), empty when there is none."""
    title = next((e for e in v.elements if e.role == "title"), v.elements[0] if v.elements else None)
    if title is None:
        return "", ""
    i = v.elements.index(title)
    nxt = v.elements[i + 1] if i + 1 < len(v.elements) else None
    lead = nxt.text if nxt and nxt.role == "text" and 0 <= nxt.top - title.bottom <= _LEAD_GAP else ""
    return title.text, lead


def titles_block(views: list[SlideView]) -> str:
    out = []
    for v in views:
        title, lead = title_and_lead(v)
        out.append(f"{v.n}. {title}" + (f" — {lead}" if lead else "") + (f"\n   But : {v.purpose}" if v.purpose else ""))
    return "\n".join(out)


_UNIT = r"(?:%|€|milliards?|millions?|Md€|M€|points?|ans)(?![a-zà-ÿ])"
_FIGURE = re.compile(rf"\d+(?:[\u00a0\u202f ]\d{{3}})*(?:[.,]\d+)?(?:[\u00a0\u202f ]?{_UNIT})?")


def figures_table(views: list[SlideView]) -> str:
    """Every figure written in the deck and the slides it is on: no model, so a slide can be checked against the others."""
    seen: dict[str, list[int]] = {}
    for v in views:
        for e in v.elements:
            for m in _FIGURE.finditer(e.text):
                raw = re.sub(r"[\u00a0\u202f\s]+", " ", m.group(0)).strip(" .,")
                if not re.search(_UNIT, raw) and len(re.sub(r"\D", "", raw)) < 3 and "," not in raw:
                    continue                                           # a card number, a rank: not a figure
                if v.n not in seen.setdefault(raw, []):
                    seen[raw].append(v.n)
    lines = [f"« {k} » : slide{'s' if len(ns) > 1 else ''} {', '.join(map(str, ns))}" for k, ns in list(seen.items())[:40]]
    return ("CHIFFRES DU CARROUSEL (relevés dans le texte des slides, pour vérifier qu'un même chiffre est écrit et chiffré "
            "pareil partout) :\n" + "\n".join(lines)) if lines else ""


def _neighbours(views: list[SlideView], view: SlideView) -> str:
    i = [v.n for v in views].index(view.n)
    out = []
    if i > 0:
        out.append("SLIDE PRÉCÉDENTE (à lire pour le lien avec cette slide, pas pour la relire) :\n" + _slide_block(views[i - 1]))
    if i + 1 < len(views):
        out.append("SLIDE SUIVANTE (à lire pour le lien avec cette slide, pas pour la relire) :\n" + _slide_block(views[i + 1]))
    return "\n\n".join(out)


def gaps_block(read) -> str:
    """The cold reader's gaps for one slide, numbered, for the content call (`read` is None for a slide that is not read cold)."""
    if read is None:
        return "ÉCARTS DE LECTURE À FROID DE CETTE SLIDE : (slide fixe du gabarit, non lue à froid)"
    if not read.gaps:
        return f"ÉCARTS DE LECTURE À FROID DE CETTE SLIDE : aucun. Ce que le lecteur en a compris : {read.understood}"
    lines = [f"{i}. [{g.severity} · {g.kind}] « {g.quote} » : {g.why}" for i, g in enumerate(read.gaps, 1)]
    return ("ÉCARTS DE LECTURE À FROID DE CETTE SLIDE (relevés par un lecteur qui n'a vu ni le média ni la suite ; "
            f"ce qu'il en a compris : {read.understood}) :\n" + "\n".join(lines))


def gap_errors(findings: list[StageFinding], read) -> list[str]:
    """A finding that cites a gap must cite one that exists and quote it; a finding that quotes none may not claim `clarity`."""
    gaps = read.gaps if read else []
    errors = []
    for i, f in enumerate(findings):
        if f.gap is None:
            if f.criterion == "clarity":
                errors.append(f"findings[{i}] has criterion clarity without a `gap` number: give the number of the gap it corrects")
        elif not 1 <= f.gap <= len(gaps):
            errors.append(f"findings[{i}].gap is {f.gap}: there are {len(gaps)} gap(s) on this slide")
        elif _norm(f.quote) not in _norm(gaps[f.gap - 1].quote) and _norm(gaps[f.gap - 1].quote) not in _norm(f.quote):
            errors.append(f"findings[{i}].quote must be the quote of gap {f.gap}: « {gaps[f.gap - 1].quote[:80]} »")
    return errors


def apply_gaps(findings: list[StageFinding], read) -> None:
    """What a gap decides, not the model: a blocking gap is a problem to correct, a minor one an optional improvement."""
    for f in findings:
        if f.gap is not None and read and 1 <= f.gap <= len(read.gaps):
            f.criterion = "clarity"
            f.severity = "problem" if read.gaps[f.gap - 1].severity == "bloquant" else "improvement"


def build_message(stage: Stage, views: list[SlideView], source: str | None, context: str,
                  view: SlideView | None = None, read=None) -> str:
    prompt = (_PROMPTS / stage.prompt).read_text(encoding="utf-8").replace("{{max_findings}}", str(stage.slide_cap or stage.cap))
    if stage.n == 2:                                     # the slide sorter: titles and subtitles, no body text, no source
        parts = [prompt, "TITRES ET SOUS-TITRES DES SLIDES :\n" + titles_block(views)]
        if context:
            parts.append(context)
        return "\n\n---\n\n".join(parts)
    deck = _slide_block(view) if view else "LE CARROUSEL :\n\n" + "\n\n".join(_slide_block(v) for v in views)
    parts = [prompt, f"PLAN DU CARROUSEL :\n{_outline(views)}",
             f"MÉDIA SOURCE :\n{source.strip()}" if source else "MÉDIA SOURCE : (non fourni — ne juge pas la fidélité)"]
    if context:
        parts.append(context)
    if stage.n == 3 and view:
        parts += [t for t in (_neighbours(views, view), figures_table(views), gaps_block(read)) if t]
    parts.append(deck)
    return "\n\n---\n\n".join(parts)


def quote_errors(stage: Stage, findings: list[StageFinding], texts: dict[int, str]) -> list[str]:
    """A quote must be on one of the finding's slides (on any slide when it names none); a passage stage needs one."""
    errors = []
    for i, f in enumerate(findings):
        if f.quote:
            hay = " ".join(texts.get(n, "") for n in f.slides) if f.slides else " ".join(texts.values())
            if _norm(f.quote) not in _norm(hay):
                errors.append(f"findings[{i}].quote is not on the slide text: « {f.quote[:80]} » — copy it exactly")
        elif stage.shape == "passage":
            errors.append(f"findings[{i}] needs a quote of the exact text it is about")
    return errors


# ── running a stage ─────────────────────────────────────────────────────────

@dataclass
class StageResult:
    path: Path
    count: int
    warning: str = ""
    dropped: int = 0      # stage 4 findings left out because stage 3 already covers their passage
    merged: int = 0       # stage 3 findings folded into another one that asks for the same correction
    notes: tuple = ()     # what the author did with the earlier file(s): decisions, findings already applied


def review_dir_for(target: Path) -> Path:
    target = Path(target)
    return (target if target.is_dir() else target.parent) / "review"


def _fixed(stage: Stage, views: list[SlideView], source: str | None) -> list[StageFinding]:
    """The findings that need no model, kept to the stage they belong to."""
    if stage.n == 3:
        return [from_rule(f) for f in hard_rule_findings(views, source) if f.criterion != "non_repetition"]
    if stage.n == 4:
        return [from_rule(f) for f in hard_rule_findings(views, source) if f.criterion == "non_repetition"
                ] + [from_rule(f) for f in advisory_findings(views)]
    return []


def _cold(views: list[SlideView], view: SlideView, no_api: bool):
    """The cold reader's read of one slide, made without the source; None for the template's fixed call-to-action slide."""
    from tools.deck_cold_read import is_fixed, read_slide        # imported here: the cold read imports this module
    return None if is_fixed(view) else read_slide(views, [v.n for v in views].index(view.n), no_api)


def _ask(stage: Stage, views: list[SlideView], source: str | None, context: str, no_api: bool,
         view: SlideView | None = None) -> StageOutput:
    texts = {v.n: " ".join(e.text for e in v.elements) for v in views}
    label = f"stage{stage.n}" + (f" slide {view.n}" if view else "")
    read = _cold(views, view, no_api) if stage.n == 3 and view else None

    def validator(data):
        out = StageOutput.model_validate(data)
        nums = [v.n for v in views]
        errors = quote_errors(stage, out.findings, texts)
        if stage.n == 3:
            errors += gap_errors(out.findings, read)
        if stage.n == 1:
            errors += goal_errors(out.plan, texts)
        if stage.n in (1, 2):
            errors += target_errors(out.findings, nums, stage.n)
        if stage.n == 2:
            errors += slide_errors(out.slides, nums)
        return errors

    data = _call_with_retry(build_message(stage, views, source, context, view, read), StageOutput.model_json_schema(),
                            validator, no_api=no_api, label=label)
    out = StageOutput.model_validate(data)
    if view:
        for f in out.findings:
            f.slides = [view.n]
        apply_gaps(out.findings, read)
    return out


_STATE = "deck_state.json"


def deck_hash(views: list[SlideView]) -> str:
    """What the deck says, slide by slide: it changes when the author edits and renders again, not otherwise."""
    text = "\n".join(f"{v.n}\t" + "\t".join(e.text for e in v.elements) for v in views)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _state(review_dir: Path) -> dict:
    try:
        return json.loads((review_dir / _STATE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def kept_findings(stage: Stage, review_dir: Path) -> int:
    """How many findings the author's file of `stage` still holds (a deleted one is a rejected one)."""
    f = review_dir / filename(stage)
    if not f.exists():
        return 0
    text = f.read_text(encoding="utf-8")
    return len(re.findall(r"(?m)^(?:Suggestion|Proposé) :", text)) if stage.n <= 2 else len(re.findall(rf"(?m)^#{{2,3}} {stage.n}\.\d+ —", text))


def stale_warning(n: int, review_dir: Path, current: str) -> str:
    """Stage n reads the deck stage n-1 read, which still holds findings the author kept: say so (never refuse)."""
    if n == 1 or _state(review_dir).get(str(n - 1)) != current:
        return ""
    kept = kept_findings(STAGES[n - 1], review_dir)
    if not kept:
        return ""
    return (f"⚠ le carrousel n'a pas changé depuis l'étape {n - 1}, dont le fichier garde {kept} constat(s) : appliquez-les "
            f"au carrousel (fix, plan.md…) puis lancez `render` avant cette étape, sinon elle relit les mêmes défauts. "
            f"Supprimez du fichier ceux que vous n'appliquez pas.")


def per_slide(model: list[StageFinding], fixed: list[StageFinding], numbers: list[int], cap: int,
              max_improvements: int = 1) -> list[StageFinding]:
    """Each slide keeps its own `cap` findings, problems first and at most `max_improvements` improvements, in slide
    order: a file-wide cap would leave the last slides unread, and improvements must not crowd out problems."""
    def mine(pool: list[StageFinding], n: int) -> list[StageFinding]:
        return [f for f in pool if f.slides == [n]]

    out = []
    for n in numbers:
        picked = select(mine(model, n) + mine(fixed, n), [], 10 ** 6)          # problems first, the rest in order
        gaps = [f for f in picked if f.gap is not None]                         # the cold reader's gaps: all kept, outside the cap
        picked = [f for f in picked if f.gap is None]
        problems = [f for f in picked if f.severity == "problem"][:cap]
        improvements = [f for f in picked if f.severity != "problem"][:min(max_improvements, cap - len(problems))]
        out += problems + improvements + sorted(gaps, key=lambda f: f.gap)
    return out + [f for f in fixed if not f.slides][:cap]


class MergeGroup(BaseModel):
    keep: int
    drop: list[int] = []


class MergeOutput(BaseModel):
    groups: list[MergeGroup] = []


def merge_errors(out: MergeOutput, count: int) -> list[str]:
    used: set[int] = set()
    errors = []
    for g in out.groups:
        ids = [g.keep, *g.drop]
        if not g.drop or any(i < 1 or i > count for i in ids) or len(set(ids)) != len(ids) or used & set(ids):
            errors.append(f"group keep={g.keep} drop={g.drop}: numbers must be 1..{count}, distinct, each in one group, "
                          f"with at least one to drop")
        used |= set(ids)
    return errors


def merge_duplicates(findings: list[StageFinding], titles: dict[int, str], no_api: bool) -> tuple[list[StageFinding], int]:
    """Stage 3 reads each slide alone, so one point can be raised on two slides. One short call groups the findings whose
    correction would be the same; the code keeps one of each group and names the other slides in its `Pourquoi`. The model
    writes no text and adds no finding."""
    if len(findings) < 2:
        return findings, 0
    name = lambda f: f"slide {f.slides[0]} ({titles.get(f.slides[0], '')})" if f.slides else "deck"
    listing = "\n".join(f"{i}. {name(f)} · {_LABEL.get(f.criterion, f.criterion)} · « {f.quote} » — {f.why} — Suggestion : {f.piste}"
                        for i, f in enumerate(findings, 1))
    message = (_PROMPTS / "stage3_merge.md").read_text(encoding="utf-8") + "\n\n---\n\nCONSTATS :\n" + listing
    data = _call_with_retry(message, MergeOutput.model_json_schema(),
                            lambda d: merge_errors(MergeOutput.model_validate(d), len(findings)), no_api=no_api,
                            label="stage3 merge")
    drop: set[int] = set()
    for g in MergeOutput.model_validate(data).groups:
        keeper = findings[g.keep - 1]
        for i in g.drop:
            other = findings[i - 1]
            keeper.why += f" Le même point est relevé sur la {name(other)} : « {other.quote[:70]} »."
            drop.add(i)
    return [f for i, f in enumerate(findings, 1) if i not in drop], len(drop)


_MIN_OVERLAP = 12


def covered_quotes(stage: Stage, review_dir: Path) -> list[str]:
    """The passages the previous stage's file still quotes (stage 4 polishes what stage 3 left alone)."""
    if stage.n != 4:
        return []
    f = review_dir / filename(STAGES[3])
    if not f.exists():
        return []
    return [_norm(q) for q in re.findall(r"(?m)^« (.+) »$", f.read_text(encoding="utf-8")) if len(_norm(q)) >= _MIN_OVERLAP]


def drop_covered(findings: list[StageFinding], covered: list[str]) -> tuple[list[StageFinding], int]:
    """Findings whose quote is, or holds, a covered passage are left out: one passage, one stage."""
    kept = [f for f in findings if not (f.quote and any(c in _norm(f.quote) or _norm(f.quote) in c for c in covered))]
    return kept, len(findings) - len(kept)


def run_stage(target: Path, n: int, source: Path | None = None, no_api: bool = False) -> StageResult:
    stage, review_dir = STAGES[n], review_dir_for(target)
    context = earlier_context(review_dir, n)            # refuses before any model call
    manifest = load(target, source)
    views = clean(view_deck(manifest))
    current = deck_hash(views)
    warning = stale_warning(n, review_dir, current)
    from tools.deck_review_decisions import notes_for_run, save_generated
    notes = notes_for_run(review_dir, n, " ".join(e.text for v in views for e in v.elements))
    text = manifest.source.read_text(encoding="utf-8") if manifest.source and manifest.source.exists() else None
    plan, story, slides = None, "", None
    if stage.per_slide:
        with ThreadPoolExecutor(max_workers=4) as pool:
            outs = list(pool.map(lambda v: _ask(stage, views, text, context, no_api, v), views))
        model = [f for o in outs for f in o.findings]
    else:
        out = _ask(stage, views, text, context, no_api)
        model, plan, story, slides = out.findings, out.plan, out.story, out.slides
    covered = covered_quotes(stage, review_dir)
    model, dropped = drop_covered(model, covered)
    fixed, dropped_fixed = drop_covered(_fixed(stage, views, text), covered)
    findings = (per_slide(model, fixed, [v.n for v in views], stage.slide_cap) if stage.slide_cap
                else select(model, fixed, stage.cap))
    titles = {v.n: _short(title_and_lead(v)[0]) for v in views}
    merged = 0
    if stage.sections:
        try:
            findings, merged = merge_duplicates(findings, titles, no_api)
        except Exception as e:                      # the merge only tidies: a failed call must not lose the slide reads
            warning = (warning + "\n" if warning else "") + f"⚠ fusion des doublons non faite ({type(e).__name__}) : le fichier garde tous les constats."
    review_dir.mkdir(parents=True, exist_ok=True)
    path = review_dir / filename(stage)
    if path.exists():
        path.replace(review_dir / filename(stage, previous=True))
    path.write_text(render(stage, manifest.title, findings, plan, story, slides, titles), encoding="utf-8")
    (review_dir / _STATE).write_text(json.dumps({**_state(review_dir), str(n): current}), encoding="utf-8")
    save_generated(review_dir, n)
    return StageResult(path, len(findings), warning, dropped + dropped_fixed, merged, tuple(notes))


def next_hint(n: int, deck: str, source: str | None, no_api: bool) -> str:
    """The exact command for the stage after `n`, or the sentence saying the last one is done."""
    if n >= max(STAGES):
        return "Les quatre étapes sont terminées."
    return (f"python main.py review {deck} --stage {n + 1}" + (f" --source {source}" if source else "")
            + (" --no-api" if no_api else ""))
