"""The staged review of a carousel, any archetype: four stages from the whole deck down to the wording, each writing an
editable Markdown file in `review/` (keep a suggestion to accept it, delete it to reject it, rewrite its « Piste » to
modify it). A stage is given the files of the earlier stages exactly as the author left them: there is no parser and no
decision log. Report only: nothing in the deck is changed."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from agent._base import _call_with_retry
from tools.deck_critic import (_LABEL, Finding, _norm, _outline, _slide_block, advisory_findings, clean,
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


STAGES: dict[int, Stage] = {s.n: s for s in (
    Stage(1, "plan", "Plan et fil", "structure", False, "stage1_plan.md"),
    Stage(2, "flow", "Fil logique", "structure", False, "stage2_flow.md"),
    Stage(3, "content", "Contenu des slides", "passage", True, "stage3_content.md"),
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


class StageOutput(BaseModel):
    plan: str = ""
    findings: list[StageFinding] = []


def select(model: list[StageFinding], fixed: list[StageFinding], cap: int = MAX_FINDINGS) -> list[StageFinding]:
    """The model's findings, problems first, cut at `cap`; the deterministic ones fill what is left."""
    ranked = sorted(model, key=lambda f: f.severity != "problem")
    ranked = ranked[:cap]
    return ranked + fixed[:cap - len(ranked)]


def from_rule(f: Finding) -> StageFinding:
    return StageFinding(slides=[f.slide] if f.slide else [], criterion=f.criterion, severity=f.severity,
                        quote=f.quote, why=f.why, piste=f.suggestion or f.why)


def _where(slides: list[int]) -> str:
    if not slides:
        return "deck"
    if len(slides) == 1:
        return f"slide {slides[0]}"
    if len(slides) == 2 and slides[1] == slides[0] + 1:
        return f"slides {slides[0]} → {slides[1]}"
    return "slides " + ", ".join(map(str, slides))


def render(stage: Stage, deck_title: str, findings: list[StageFinding], plan: str = "") -> str:
    out = [f"# Relecture — étape {stage.n} · {stage.title}        {deck_title}",
           "Gardez, supprimez ou réécrivez chaque suggestion ; puis lancez l'étape suivante.", ""]
    if plan.strip():
        out += ["## Plan", "", plan.strip(), ""]
    if not findings:
        out += ["Aucun constat.", ""]
    for i, f in enumerate(findings, 1):
        label = _LABEL.get(f.criterion, f.criterion)
        out.append(f"## {stage.n}.{i} — {_where(f.slides)} · {'à corriger' if f.severity == 'problem' else 'à améliorer'}"
                   + (f" ({label})" if label else ""))
        if stage.shape == "structure" and f.constat:
            out.append(f"Constat : {f.constat}")
        if f.quote:
            out.append(f"« {f.quote} »")
        out += [f"Pourquoi : {f.why}", f"Piste : {f.piste}", ""]
    return "\n".join(out).rstrip() + "\n"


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


def build_message(stage: Stage, views: list[SlideView], source: str | None, context: str,
                  view: SlideView | None = None) -> str:
    prompt = (_PROMPTS / stage.prompt).read_text(encoding="utf-8").replace("{{max_findings}}", str(MAX_FINDINGS))
    deck = _slide_block(view) if view else "LE CARROUSEL :\n\n" + "\n\n".join(_slide_block(v) for v in views)
    parts = [prompt, f"PLAN DU CARROUSEL :\n{_outline(views)}",
             f"MÉDIA SOURCE :\n{source.strip()}" if source else "MÉDIA SOURCE : (non fourni — ne juge pas la fidélité)"]
    if context:
        parts.append(context)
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


def _ask(stage: Stage, views: list[SlideView], source: str | None, context: str, no_api: bool,
         view: SlideView | None = None) -> StageOutput:
    texts = {v.n: " ".join(e.text for e in v.elements) for v in views}
    label = f"stage{stage.n}" + (f" slide {view.n}" if view else "")

    def validator(data):
        return quote_errors(stage, StageOutput.model_validate(data).findings, texts)

    data = _call_with_retry(build_message(stage, views, source, context, view), StageOutput.model_json_schema(),
                            validator, no_api=no_api, label=label)
    out = StageOutput.model_validate(data)
    if view:
        for f in out.findings:
            f.slides = [view.n]
    return out


def run_stage(target: Path, n: int, source: Path | None = None, no_api: bool = False) -> StageResult:
    stage, review_dir = STAGES[n], review_dir_for(target)
    context = earlier_context(review_dir, n)            # refuses before any model call
    manifest = load(target, source)
    views = clean(view_deck(manifest))
    text = manifest.source.read_text(encoding="utf-8") if manifest.source and manifest.source.exists() else None
    plan = ""
    if stage.per_slide:
        with ThreadPoolExecutor(max_workers=4) as pool:
            outs = list(pool.map(lambda v: _ask(stage, views, text, context, no_api, v), views))
        model = [f for o in outs for f in o.findings]
    else:
        out = _ask(stage, views, text, context, no_api)
        model, plan = out.findings, out.plan
    findings = select(model, _fixed(stage, views, text))
    review_dir.mkdir(parents=True, exist_ok=True)
    path = review_dir / filename(stage)
    if path.exists():
        path.replace(review_dir / filename(stage, previous=True))
    path.write_text(render(stage, manifest.title, findings, plan), encoding="utf-8")
    return StageResult(path, len(findings))


def next_hint(n: int, deck: str, source: str | None, no_api: bool) -> str:
    """The exact command for the stage after `n`, or the sentence saying the last one is done."""
    if n >= max(STAGES):
        return "Les quatre étapes sont terminées."
    return (f"python main.py review {deck} --stage {n + 1}" + (f" --source {source}" if source else "")
            + (" --no-api" if no_api else ""))
