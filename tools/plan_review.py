"""The review of a plan and its axe (any archetype that writes a plan): is the argument it makes sound, from the first
slide to the last, and does it agree with the axe? One model call, from the whole to the detail. It reads the axe and the
plan as text; the only plan format it knows is a Markdown table of slides with named columns (`DEFAULT_COLUMNS`), which an
archetype may rename. Report only: the review applies nothing. `apply_review` writes the findings the author kept into the
plan, after checking that the text they replace has not changed.

The report is `review/plan_review.md` beside the plan, in French like the plan; the findings the author can keep, edit or
delete each sit under an HTML comment marker, and `review/.plan_review.json` keeps the generated copy to tell what was
deleted or rewritten."""
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from agent._base import _call_with_retry
from tools.deck_cold_read import new_facts
from tools.deck_critic import _norm

MAX_FINDINGS = 20
_PROMPT = Path(__file__).parent.parent / "agent" / "prompts" / "deck_critic" / "plan_review.md"

# The plan table's column headers, by element. An archetype may pass its own.
DEFAULT_COLUMNS = {"idea": "Idée portée", "title": "Titre", "lead": "Lead", "handover": "Passe à la suivante"}
_LABELS = {"idea": "Idée", "title": "Titre", "lead": "Lead"}
_ELEMENTS = ("idea", "title", "lead", "handover")
_MAX_RELATION = 24    # « pour illustrer »: the relation to the next slide, in a word or two
_MAX_CLAIM = 90       # what the slide says, as the heading of its section
_NONE_CELL = {"", "—", "-", "–"}


class PlanReviewError(ValueError):
    pass


# ── The model's answer ──────────────────────────────────────────────────────

class _Parts(BaseModel):
    test: str
    evidence: str
    consequence: str
    suggestion: str
    together_with: str = ""    # another field whose suggestion this one depends on


class SlideFinding(_Parts):
    element: Literal["idea", "title", "lead", "handover"]


class AxeFinding(_Parts):
    field: str                 # a field of the axe, or several joined with « + »


class TitlesFinding(_Parts):
    pass


class SlideReview(BaseModel):
    n: int
    claim: str = ""
    relation: str = ""         # the link to the next slide, in a word or two
    findings: list[SlideFinding] = []


class MissingStep(BaseModel):
    after_slide: int
    text: str
    see: str = ""


class PlanReview(BaseModel):
    verdict: str
    titles_alone: TitlesFinding | None = None
    axe: list[AxeFinding] = []
    slides: list[SlideReview] = []
    missing_steps: list[MissingStep] = []


# ── The plan table ──────────────────────────────────────────────────────────

@dataclass
class Table:
    header: list[str]
    rows: dict[int, dict[str, str]]    # slide number → header → cell
    lines: dict[int, int]              # slide number → line index in the plan text


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_table(plan: str) -> Table:
    """The plan's slide table: the first pipe row is the header, the next is the separator, each other row starts with
    its slide number. Padding and column order do not matter."""
    header: list[str] = []
    rows: dict[int, dict[str, str]] = {}
    lines: dict[int, int] = {}
    for i, line in enumerate(plan.splitlines()):
        if not line.strip().startswith("|"):
            continue
        cells = _cells(line)
        if not header:
            header = cells
            continue
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if cells and cells[0].isdigit() and len(cells) == len(header):
            rows[int(cells[0])] = dict(zip(header, cells))
            lines[int(cells[0])] = i
    return Table(header, rows, lines)


def _column(table: Table, element: str, columns: dict[str, str]) -> str | None:
    want = _norm(columns[element])
    return next((h for h in table.header if _norm(h) == want), None)


def cell(table: Table, n: int, element: str, columns: dict[str, str] = DEFAULT_COLUMNS) -> str | None:
    col = _column(table, element, columns)
    row = table.rows.get(n)
    if col is None or row is None:
        return None
    return row[col]


def set_cell(plan: str, table: Table, n: int, element: str, text: str,
             columns: dict[str, str] = DEFAULT_COLUMNS) -> str:
    """The plan with one cell replaced; the other cells of that row keep their text."""
    col = _column(table, element, columns)
    if col is None or n not in table.lines:
        raise PlanReviewError(f"slide {n}: no {columns[element]!r} cell to change")
    lines = plan.splitlines()
    cells = _cells(lines[table.lines[n]])
    cells[table.header.index(col)] = text
    lines[table.lines[n]] = "| " + " | ".join(cells) + " |"
    return "\n".join(lines) + ("\n" if plan.endswith("\n") else "")


def _is_none(text: str | None) -> bool:
    return text is None or text.strip() in _NONE_CELL


# ── The review call ─────────────────────────────────────────────────────────

def _axe_text(axe: list[tuple[str, str]]) -> str:
    return "\n".join(f"{k}: {v}" for k, v in axe) or "(aucun axe fourni)"


def build_message(plan: str, axe: list[tuple[str, str]], source: str | None, extra_rules: str,
                  limit: int = MAX_FINDINGS) -> str:
    parts = [f"AXE :\n{_axe_text(axe)}", f"PLAN :\n{plan.strip()}"]
    if source:
        parts.append(f"SOURCE :\n{source.strip()}")
    if extra_rules.strip():
        parts.append(f"EXTRA RULES :\n{extra_rules.strip()}")
    parts.append(f"LIMIT : at most {limit} findings in all.")
    parts.append(_PROMPT.read_text(encoding="utf-8"))
    return "\n\n---\n\n".join(parts)


def review_errors(r: PlanReview, plan: str, axe: list[tuple[str, str]], source: str | None,
                  columns: dict[str, str] = DEFAULT_COLUMNS, limit: int = MAX_FINDINGS) -> list[str]:
    """What the answer must satisfy for the author to be able to act on it."""
    errors: list[str] = []
    table = parse_table(plan)
    fields = {k for k, _ in axe}
    hay = " ".join([plan, _axe_text(axe), source or ""])
    seen: set[str] = set()

    def parts_errors(where: str, f: _Parts) -> None:
        for name in ("test", "evidence", "consequence", "suggestion"):
            if len(getattr(f, name).strip()) < 8:
                errors.append(f"{where}: `{name}` is empty or too short (every finding needs a test, an evidence, "
                              f"a consequence and a suggestion)")
        if (facts := new_facts(f.suggestion, hay)):
            errors.append(f"{where}: the suggestion brings {', '.join(facts)}, which the plan, the axe and the source "
                          f"do not hold: remove it")

    count = 0
    if r.titles_alone is not None:
        count += 1
        parts_errors("titles_alone", r.titles_alone)
    for f in r.axe:
        count += 1
        names = f.field.split("+")
        if any(n not in fields for n in names):
            errors.append(f"axe: unknown field {f.field!r}; the axe has {', '.join(sorted(fields))}")
        if f.field in seen:
            errors.append(f"axe: one finding per field ({f.field!r} twice)")
        seen.add(f.field)
        if len(names) > 1 and len(f.suggestion.split(" / ")) != len(names):
            errors.append(f"axe {f.field}: the suggestion must give {len(names)} parts separated by « / »")
        parts_errors(f"axe {f.field}", f)
    numbers = set(table.rows)
    for s in r.slides:
        if s.n not in numbers:
            errors.append(f"slides: no slide {s.n} in the plan (it has {sorted(numbers)})")
            continue
        if len(s.relation.strip()) > _MAX_RELATION:
            errors.append(f"slide {s.n}: `relation` is a word or two (« donc », « par exemple »), not a sentence")
        if len(s.claim.strip()) > _MAX_CLAIM:
            errors.append(f"slide {s.n}: `claim` must fit in {_MAX_CLAIM} characters (a few plain words)")
        for f in s.findings:
            count += 1
            where = f"slide {s.n} {f.element}"
            if where in seen:
                errors.append(f"{where}: one finding per field")
            seen.add(where)
            current = cell(table, s.n, f.element, columns)
            if _is_none(current):
                errors.append(f"{where}: the plan has no text in that field to correct")
                continue
            if "|" in f.suggestion:
                errors.append(f"{where}: the suggestion must not contain « | »")
            if _norm(f.suggestion) == _norm(current or ""):
                errors.append(f"{where}: the suggestion is the current text")
            parts_errors(where, f)
    for m in r.missing_steps:
        if m.after_slide not in numbers:
            errors.append(f"missing_steps: no slide {m.after_slide} in the plan")
    if count > limit:
        errors.append(f"{count} findings: keep the {limit} most important")
    if numbers and {s.n for s in r.slides} != numbers:
        errors.append(f"slides: give one entry for each of the plan's slides {sorted(numbers)}")
    return errors


def run_review(plan: str, axe: list[tuple[str, str]], source: str | None = None, extra_rules: str = "",
               no_api: bool = False, columns: dict[str, str] = DEFAULT_COLUMNS) -> PlanReview:
    data = _call_with_retry(
        build_message(plan, axe, source, extra_rules), PlanReview.model_json_schema(),
        validator=lambda d: review_errors(PlanReview.model_validate(d), plan, axe, source, columns),
        no_api=no_api, label="plan review")
    return PlanReview.model_validate(data)


# ── The report ──────────────────────────────────────────────────────────────

def _why(f: _Parts) -> str:
    def end(s: str) -> str:
        s = s.strip()
        return s if s.endswith((".", "?", "!")) else s + "."
    return f"Test : {end(f.test)} Évidence : {end(f.evidence)}\n    Conséquence : {end(f.consequence)}"


def _block(indent: str, actual: str, f: _Parts, key: str, apply: str = "") -> list[str]:
    out = [f"{indent}<!-- plan-review key={key} -->",
           f"{indent}- **Actuel :** {actual}",
           f"{indent}- **Pourquoi :** {_why(f)}".replace("\n    ", "\n" + indent + "  "),
           f"{indent}- **Suggestion :** {f.suggestion.strip()}"]
    if f.together_with.strip():
        out.append(f"{indent}- *À appliquer avec :* {f.together_with.strip()}")
    if apply:
        out.append(f"{indent}- **Appliquer :** {apply}")
    return out


def render(r: PlanReview, plan: str, axe: list[tuple[str, str]], plan_name: str = "plan",
           columns: dict[str, str] = DEFAULT_COLUMNS, axe_fix_prefix: str = "") -> str:
    table = parse_table(plan)
    n_all = len(r.axe) + (1 if r.titles_alone is not None else 0) + sum(len(s.findings) for s in r.slides)
    out = [f"# Revue du plan : {plan_name}", "",
           "Pour refuser un constat, supprimez son bloc ; pour le modifier, réécrivez sa ligne Suggestion. "
           "Rien n'est appliqué par ce fichier.", "",
           f"**Verdict.** {r.verdict.strip()} {n_all} constat(s).", "", "---", "", "## GLOBAL", ""]
    titles = [t for n in sorted(table.rows) if not _is_none(t := cell(table, n, "title", columns))]
    if r.titles_alone is not None:
        out += ["### Titres lus seuls", *_block("", " · ".join(titles), r.titles_alone, "titles"), ""]
    values = dict(axe)
    for f in r.axe:
        names = f.field.split("+")
        actual = " / ".join(values.get(n, "") for n in names)
        cmd = "; ".join(f'`{axe_fix_prefix}{n} "…"`' for n in names) if axe_fix_prefix else ""
        out += [f"### Axe · {' / '.join(names)}", *_block("", actual, f, f"axe:{f.field}", cmd), ""]
    if r.axe:
        out += ["Un changement de l'axe ne met pas le plan à jour : traitez d'abord les constats de l'axe, puis faites "
                "réécrire le plan, et relisez les constats des slides.", ""]
    out += ["---", "", "## SLIDE PAR SLIDE", ""]
    by_slide = {s.n: s for s in r.slides}
    for n in sorted(table.rows):
        s = by_slide.get(n, SlideReview(n=n))
        out.append(f"### Slide {n}" + (f" · {s.claim.strip()}" if s.claim.strip() else ""))
        found = {f.element: f for f in s.findings}
        for el in _ELEMENTS:
            text = cell(table, n, el, columns)
            if text is None:
                continue
            if el == "handover":
                if _is_none(text) or n == max(table.rows):
                    continue
                label = f"Lien {n} → {n + 1}"
                tail = f" ({s.relation.strip()})" if s.relation.strip() else ""
            else:
                label = _LABELS[el]
                tail = ""
            if _is_none(text):
                out.append(f"- **{label}** — hors revue.")
            elif el in found:
                out.append(f"- **{label}** ✗" if el == "handover" else f"- **{label}**")
                out += _block("  ", f"{text}{tail}" if el == "handover" else text, found[el], f"slide:{n}:{el}")
            else:
                out.append(f"- **{label}** — Actuel : {text}{tail} ✓")
            for m in r.missing_steps:
                if el == "handover" and m.after_slide == n:
                    out.append(f"  - ⚠ **Étape manquante entre {n} et {n + 1}** : {m.text.strip()}"
                               + (f" Voir : {m.see.strip()}." if m.see.strip() else ""))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


# ── Files, and applying what the author kept ────────────────────────────────

def paths(plan_path: Path) -> tuple[Path, Path]:
    d = Path(plan_path).parent / "review"
    return d / "plan_review.md", d / ".plan_review.json"


def _generated(r: PlanReview, plan: str, axe: list[tuple[str, str]], columns: dict[str, str]) -> dict:
    table = parse_table(plan)
    values = dict(axe)
    items = []
    if r.titles_alone is not None:
        items.append({"key": "titles", "kind": "titles", "actual": "", "suggestion": r.titles_alone.suggestion})
    for f in r.axe:
        items.append({"key": f"axe:{f.field}", "kind": "axe", "field": f.field,
                      "actual": " / ".join(values.get(n, "") for n in f.field.split("+")),
                      "suggestion": f.suggestion.strip()})
    for s in r.slides:
        for f in s.findings:
            items.append({"key": f"slide:{s.n}:{f.element}", "kind": "slide", "n": s.n, "element": f.element,
                          "actual": cell(table, s.n, f.element, columns) or "", "suggestion": f.suggestion.strip()})
    return {"applied": False, "items": items}


def write_review(plan_path: Path, r: PlanReview, plan: str, axe: list[tuple[str, str]], plan_name: str = "plan",
                 columns: dict[str, str] = DEFAULT_COLUMNS, axe_fix_prefix: str = "") -> Path:
    md, state = paths(plan_path)
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(render(r, plan, axe, plan_name, columns, axe_fix_prefix), encoding="utf-8")
    state.write_text(json.dumps(_generated(r, plan, axe, columns), ensure_ascii=False, indent=1), encoding="utf-8")
    return md


_MARK = re.compile(r"<!--\s*plan-review key=(\S+)\s*-->")
_STOP = re.compile(r"^(#{2,3} |---)", re.M)
_SUGGESTION = re.compile(r"\*\*Suggestion :\*\*\s*(.+)")


def read_decisions(review_text: str) -> dict[str, str]:
    """key → the Suggestion as the author left it, for every block still in the file. A deleted block, or one whose
    Suggestion line was deleted, is absent: it is refused."""
    marks = list(_MARK.finditer(review_text))
    out: dict[str, str] = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(review_text)
        window = review_text[m.end():end]
        if (stop := _STOP.search(window)):
            window = window[:stop.start()]
        if (s := _SUGGESTION.search(window)):
            out[m.group(1)] = s.group(1).strip()
    return out


@dataclass
class Applied:
    plan: str
    done: list[str]            # « slide 3 idea »
    edited: list[str]
    refused: list[str]
    stale: list[str]           # the text to replace changed since the review: left alone
    axe: list[tuple[str, str]]  # (field, text) the author kept on the axe: for `fix`, never applied here


def apply_review(plan_path: Path, columns: dict[str, str] = DEFAULT_COLUMNS) -> Applied:
    md, state = paths(plan_path)
    if not md.exists() or not state.exists():
        raise PlanReviewError(f"no plan review beside {plan_path}: run `plan-review` first")
    gen = json.loads(state.read_text(encoding="utf-8"))
    if gen.get("applied"):
        raise PlanReviewError("this review was already applied; rerun `plan-review` for a new one")
    kept = read_decisions(md.read_text(encoding="utf-8"))
    plan = Path(plan_path).read_text(encoding="utf-8")
    res = Applied(plan, [], [], [], [], [])
    for it in gen["items"]:
        key = it["key"]
        name = {"titles": "titles", "axe": f"axe {it.get('field', '')}"}.get(it["kind"]) or f"slide {it.get('n')} {it.get('element')}"
        if key not in kept:
            res.refused.append(name)
            continue
        text = kept[key]
        if it["kind"] == "titles":
            continue                      # a reading of the titles: the slides' own findings carry the fixes
        if it["kind"] == "axe":
            parts = text.split(" / ")
            names = it["field"].split("+")
            if len(parts) == len(names):
                res.axe += list(zip(names, parts))
            continue
        table = parse_table(res.plan)
        now = cell(table, it["n"], it["element"], columns)
        if now is None or _norm(now) != _norm(it["actual"]):
            res.stale.append(name)
            continue
        res.plan = set_cell(res.plan, table, it["n"], it["element"], text, columns)
        (res.edited if _norm(text) != _norm(it["suggestion"]) else res.done).append(name)
    return res


def write_applied(plan_path: Path, res: Applied) -> None:
    """Save the corrected plan and mark the review as applied."""
    _, state = paths(plan_path)
    Path(plan_path).write_text(res.plan, encoding="utf-8")
    gen = json.loads(state.read_text(encoding="utf-8"))
    gen["applied"] = True
    state.write_text(json.dumps(gen, ensure_ascii=False, indent=1), encoding="utf-8")
