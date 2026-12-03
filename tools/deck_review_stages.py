"""The staged review of a carousel, any archetype: four stages from the whole deck down to the wording, each writing an
editable Markdown file in `review/` (keep a suggestion to accept it, delete it to reject it, rewrite its « Piste » to
modify it). A stage is given the files of the earlier stages exactly as the author left them: there is no parser and no
decision log. Report only: nothing in the deck is changed."""
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from tools.deck_critic import _LABEL, Finding

MAX_FINDINGS = 7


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
