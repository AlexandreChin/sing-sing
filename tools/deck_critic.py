"""Reviews a finished carousel, whatever its archetype: reads the rendered slides (see `deck_view`), runs the few
checks that need no judgment, then asks the model one slide at a time (relevance, accuracy, language, clarity, repetition
inside the slide) and once for the whole deck (value, flow, repetition across slides, verdicts, ranked
recommendations). Every finding quotes the text it is about, and a quote that is not on the slide is sent back for
repair. Report only: nothing is changed."""
import re
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from agent._base import _call_with_retry
from tools.deck_manifest import Manifest, load
from tools.deck_view import Element, SlideView, view_deck

_PROMPTS = Path(__file__).parent.parent / "agent" / "prompts" / "deck_critic"
CRITERIA = ("value", "flow", "relevance", "language", "accuracy", "non_repetition", "voice")
_LABEL = {"value": "Valeur", "flow": "Fil logique", "relevance": "Pertinence", "language": "Langue",
          "accuracy": "Exactitude", "non_repetition": "Non-répétition", "voice": "Naturel"}
_RATING = {"good": "bon", "mixed": "mitigé", "weak": "faible"}
_HOLDS = {"yes": "oui", "weak": "fragile", "no": "non"}


# ── what the model returns ──────────────────────────────────────────────────

class Finding(BaseModel):
    slide: int = 0
    criterion: str = ""
    severity: Literal["problem", "improvement"] = "improvement"
    quote: str = ""
    why: str
    suggestion: str = ""


class SlideReview(BaseModel):
    purpose_inferred: str = ""
    works: list[str] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)


class Verdict(BaseModel):
    criterion: str
    rating: Literal["good", "mixed", "weak"]
    summary: str


class Recommendation(BaseModel):
    action: str
    slides: list[int] = Field(default_factory=list)
    why: str


class Transition(BaseModel):
    from_slide: int
    hands_over: str          # what slide N leaves to slide N+1: a question, a term, a claim the next one takes up
    holds: Literal["yes", "weak", "no"]
    why: str = ""            # required when the hand-over is weak or missing


class DeckReview(BaseModel):
    verdicts: list[Verdict]
    transitions: list[Transition] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    recommendations: list[Recommendation] = Field(default_factory=list)
    overall: str


class Report(BaseModel):
    title: str
    slides: list[dict]          # n, file, purpose, inferred, works, findings
    rules: list[Finding]        # deterministic findings (slide 0 = the deck)
    deck: DeckReview | None = None
    ran_model: bool = False


# ── the checks that need no judgment ────────────────────────────────────────

def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower().replace("’", "'").replace("‘", "'").replace(" ", " ")
    return re.sub(r"\s+", " ", re.sub(r"[^\w']+", " ", s)).strip()


_CHROME = {"sing sing"}
_PLACEHOLDER = re.compile(r"\{\{|\}\}|\bTODO\b|\blorem ipsum\b|\bundefined\b|\bNaN\b|\[\s*\]", re.I)


def clean(views: list[SlideView]) -> list[SlideView]:
    for v in views:
        v.elements = [e for e in v.elements if _norm(e.text) not in _CHROME]
    return views


def rule_findings(views: list[SlideView], source: str | None) -> list[Finding]:
    out: list[Finding] = []
    seen: dict[str, int] = {}
    for v in views:
        if not v.elements:
            out.append(Finding(slide=v.n, criterion="relevance", severity="problem", why="La slide ne contient aucun texte."))
        for e in v.elements:
            n = _norm(e.text)
            if _PLACEHOLDER.search(e.text):
                out.append(Finding(slide=v.n, criterion="language", severity="problem", quote=e.text,
                                   why="Un reste de gabarit ou un texte provisoire est affiché sur la slide."))
            if len(n.split()) >= 4:
                if n in seen:
                    out.append(Finding(slide=v.n, criterion="non_repetition", severity="problem", quote=e.text,
                                       why=f"Le même texte figure déjà sur la slide {seen[n]}."))
                else:
                    seen[n] = v.n
            quoted = [q for q in re.findall(r"«\s*([^»]+?)\s*»", e.text) if len(q.split()) >= 7]   # shorter ones are the deck's own wording
            if source:
                for q in quoted:
                    if _norm(re.sub(r"[…]|\.\.\.", " ", q)) not in _norm(source) and not _pieces_in(q, source):
                        out.append(Finding(slide=v.n, criterion="accuracy", severity="problem", quote=q,
                                           why="Un passage entre « » ne figure pas mot pour mot dans le texte source."))
    return out + voice_findings(views) + echo_findings(views) + layout_findings(views)


# ── wording that reads as machine-written (advisory, no model) ─────────────

_TELLS = _PROMPTS / "ai_tells.yml"
_MAX_DASHES = 3           # em dashes on one slide (the fixed CTA slide carries three)
_TRICOLONS_FROM = 5       # « A, B et C » on this many elements in the deck makes it a reflex (a real list is fine)
_OPENING_WORDS = 3        # an opening of this many words...
_OPENING_SLIDES = 3       # ...starting body text on this many slides is a pattern
_TRICOLON = re.compile(r"\b[\w'’-]+, [\w'’-]+ et [\w'’-]+\b", re.I)


def load_tells(path: Path = _TELLS) -> list[tuple[re.Pattern, str, str]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = []
    for entry in [*data.get("phrases", []), *data.get("structures", [])]:
        if not entry.get("pattern") or not entry.get("why"):
            raise ValueError(f"{path.name}: every entry needs a pattern and a why: {entry}")
        out.append((re.compile(entry["pattern"], re.I), entry["why"], entry.get("hint", "")))
    return out


def _own_words(text: str) -> str:
    """The deck's own wording: what is inside « » is the source's, so it is blanked (same length, spans stay aligned)."""
    return re.sub(r"«[^»]*»", lambda m: " " * len(m.group()), text)


def voice_findings(views: list[SlideView], tells: list[tuple[re.Pattern, str, str]] | None = None) -> list[Finding]:
    tells = load_tells() if tells is None else tells
    out: list[Finding] = []
    tricolons: list[Finding] = []
    openings: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for v in views:
        mine = [(e, _own_words(e.text)) for e in v.elements]
        for e, text in mine:
            for pattern, why, hint in tells:
                for m in pattern.finditer(text):
                    out.append(Finding(slide=v.n, criterion="voice", quote=e.text[m.start():m.end()], why=why, suggestion=hint))
            for m in _TRICOLON.finditer(text):
                tricolons.append(Finding(slide=v.n, criterion="voice", quote=e.text[m.start():m.end()],
                                         why="Énumération « A, B et C » : ce rythme à trois temps revient dans le carrousel comme un réflexe.",
                                         suggestion="Garder les deux éléments qui comptent, ou varier la construction."))
            words = text.split()
            if e.role == "text" and len(words) >= 2 * _OPENING_WORDS and not words[0].isupper():   # an uppercase tag is the template's
                openings[_norm(" ".join(words[:_OPENING_WORDS]))].append((v.n, " ".join(e.text.split()[:_OPENING_WORDS])))
        dashes = sum(text.count("—") for _, text in mine)
        if dashes > _MAX_DASHES:
            out.append(Finding(slide=v.n, criterion="voice", why=f"{dashes} tirets cadratins sur une slide : l'abus de « — » est un tic de texte généré.",
                               suggestion="Remplacer par un point, une virgule ou des deux-points."))
    if len(tricolons) >= _TRICOLONS_FROM:
        out += tricolons
    for hits in openings.values():
        if len({n for n, _ in hits}) >= _OPENING_SLIDES:
            slides = ", ".join(str(n) for n, _ in hits)
            out.append(Finding(slide=hits[0][0], criterion="voice", quote=hits[0][1],
                               why=f"Le même début de phrase ouvre du texte sur les slides {slides} : la répétition de tournure sonne mécanique.",
                               suggestion="Varier l'attaque des phrases."))
    return out


# ── how a slide is built (advisory, no model) ──────────────────────────────

_ECHO_ELEMENTS = 3        # a key word in this many elements of one slide, a label and a heading among them, is an echo
_LEAD_SHARE = 0.75        # a slide lacks its lead when this share of the deck's content slides carry one
_LEAD_GAP = 40            # px: a text line this close under the title is its lead
_GAP_DRIFT = 10           # px: a title-to-lead gap this far from the deck's median is uneven
_STOP = set("""alors ainsi après assez aucun aucune aussi autre autres avant avec beaucoup cela celle celles celui ces cette
chaque chez comme comment contre dans depuis donc dont encore entre est-ce être faire leur leurs lorsque mais même moins
notre nous parce pendant peut plus plusieurs pour pourquoi puis quand quel quelle quelles quels quelque sans selon sera
seront serait sont sous souvent sur tout toute toutes tous très votre vous""".split())


def _stems(text: str) -> set[str]:
    """First five letters of the words of 5+ letters that are not common words (a crude stem: gain, gains)."""
    words = re.findall(r"[a-zà-ÿœ]{5,}", _norm(_own_words(text)))
    return {w[:5] for w in words if w not in _STOP}


def echo_findings(views: list[SlideView]) -> list[Finding]:
    """A key word echoed by a label, a heading and a line of text on one slide (the lead, a pole and a card header all
    saying « engagement »). A topic word in running text or in a title and its lines is the subject of the slide, not an echo."""
    out: list[Finding] = []
    for v in views:
        seen: dict[str, list[Element]] = defaultdict(list)
        for e in v.elements:
            for st in _stems(e.text):
                seen[st].append(e)
        for st, els in seen.items():
            roles = {e.role for e in els}
            if len(els) >= _ECHO_ELEMENTS and len(roles) >= 3 and {"label", "heading"} <= roles:
                word = next(w for w in re.findall(r"[a-zà-ÿœ]{5,}", _norm(els[0].text)) if w[:5] == st)
                out.append(Finding(slide=v.n, criterion="non_repetition", quote=els[0].text,
                                   why=f"Le mot « {word} » revient dans {len(els)} éléments de la même slide, titres compris : la répétition alourdit sans rien ajouter.",
                                   suggestion="Le garder une fois, nommer autrement ce qui le répète."))
    return out


def _lead_gap(v: SlideView) -> tuple[Element, int | None] | None:
    """The slide's title (the one a kicker sits right above) and the px gap under it to a text line, None if no line follows closely."""
    for i, e in enumerate(v.elements):
        if e.role != "title" or i == 0 or v.elements[i - 1].role not in ("label", "heading") or v.elements[i - 1].bottom < e.top - 140:
            continue
        nxt = v.elements[i + 1] if i + 1 < len(v.elements) else None
        gap = nxt.top - e.bottom if nxt else None
        return e, (gap if nxt and nxt.role == "text" and 0 <= gap <= _LEAD_GAP else None)
    return None


def layout_findings(views: list[SlideView]) -> list[Finding]:
    """Slides of a deck are built alike: one that lacks the line under its title, or sets it apart differently, is flagged."""
    found = [(v, r) for v in views if (r := _lead_gap(v))]
    if len(found) < 4:
        return []
    leads = [(v, r[0], r[1]) for v, r in found if r[1] is not None]
    out: list[Finding] = []
    if len(leads) / len(found) >= _LEAD_SHARE:
        for v, r in found:
            if r[1] is None:
                out.append(Finding(slide=v.n, criterion="flow", quote=r[0].text,
                                   why=f"Les autres slides ({len(leads)} sur {len(found)}) portent une ligne de texte sous leur titre ; celle-ci enchaîne sans elle.",
                                   suggestion="Ajouter une ligne d'accroche sous le titre, ou assumer l'écart."))
        gaps = sorted(g for _, _, g in leads)
        median = gaps[len(gaps) // 2]
        for v, title, g in leads:
            if abs(g - median) > _GAP_DRIFT:
                out.append(Finding(slide=v.n, criterion="flow", quote=title.text,
                                   why=f"L'écart entre le titre et la ligne qui le suit ({g} px) diffère de celui des autres slides ({median} px).",
                                   suggestion="Aligner l'espacement sur les autres slides."))
    return out


def _pieces_in(quote: str, source: str) -> bool:
    pieces = [p for p in re.split(r"\s*(?:\[\s*(?:…|\.\.\.)\s*\]|…|\.\.\.)\s*", quote) if _norm(p)]
    return bool(pieces) and all(_norm(p) in _norm(source) for p in pieces)


# ── the model passes ────────────────────────────────────────────────────────

def _outline(views: list[SlideView]) -> str:
    def title(v):
        t = next((e.text for e in v.elements if e.role == "title"), v.elements[0].text if v.elements else "")
        return f"{v.n}. {t}"
    return "\n".join(title(v) for v in views)


def _slide_block(v: SlideView) -> str:
    purpose = v.purpose or "(non déclaré — à déduire)"
    notes = f"\nNotes du manifeste : {' / '.join(v.notes)}" if v.notes else ""
    return f"SLIDE {v.n} ({v.file})\nBut : {purpose}{notes}\n{v.text()}"


def _quote_errors(findings: list[Finding], slide_text: dict[int, str], label: str) -> list[str]:
    errors = []
    for i, f in enumerate(findings):
        if f.quote:
            hay = slide_text.get(f.slide) if f.slide in slide_text else " ".join(slide_text.values())
            if _norm(f.quote) not in _norm(hay):
                errors.append(f"{label}.findings[{i}].quote is not on the slide text: « {f.quote[:80]} » — copy it exactly")
        elif f.slide and f.severity == "problem" and f.criterion in ("language", "accuracy"):
            errors.append(f"{label}.findings[{i}] needs a quote of the exact text it is about")
    return errors


def review_slide(v: SlideView, views: list[SlideView], source: str | None, no_api: bool) -> SlideReview:
    message = "\n\n---\n\n".join([
        (_PROMPTS / "slide.md").read_text(encoding="utf-8"),
        f"PLAN DU CARROUSEL :\n{_outline(views)}",
        f"MÉDIA SOURCE :\n{source.strip()}" if source else "MÉDIA SOURCE : (non fourni — ne juge pas la fidélité)",
        _slide_block(v)])

    def validator(data):
        r = SlideReview.model_validate(data)
        return _quote_errors(r.findings, {v.n: " ".join(e.text for e in v.elements)}, f"slide {v.n}")

    data = _call_with_retry(message, SlideReview.model_json_schema(), validator, no_api=no_api, label=f"slide {v.n}")
    review = SlideReview.model_validate(data)
    for f in review.findings:
        f.slide = v.n
    return review


def review_deck(views: list[SlideView], slide_reviews: dict[int, SlideReview], source: str | None,
                no_api: bool) -> DeckReview:
    seen = "\n".join(f"- slide {n}: " + (" | ".join(f"{f.severity}: {f.why}" for f in r.findings) or "rien à signaler")
                     for n, r in slide_reviews.items())
    message = "\n\n---\n\n".join([
        (_PROMPTS / "deck.md").read_text(encoding="utf-8"),
        f"MÉDIA SOURCE :\n{source.strip()}" if source else "MÉDIA SOURCE : (non fourni)",
        "LE CARROUSEL :\n\n" + "\n\n".join(_slide_block(v) for v in views),
        f"CE QUE LA RELECTURE SLIDE PAR SLIDE A TROUVÉ :\n{seen}"])
    texts = {v.n: " ".join(e.text for e in v.elements) for v in views}

    def validator(data):
        r = DeckReview.model_validate(data)
        errors = _quote_errors(r.findings, texts, "deck")
        missing = [c for c in CRITERIA if c not in {x.criterion for x in r.verdicts}]
        asked = [v.n for v in views[:-1]]
        gaps = [n for n in asked if n not in {t.from_slide for t in r.transitions}]
        unexplained = [t.from_slide for t in r.transitions if t.holds != "yes" and not t.why.strip()]
        return (errors + ([f"verdicts: missing {', '.join(missing)}"] if missing else [])
                + ([f"transitions: missing from_slide {', '.join(map(str, gaps))} — one per pair of consecutive slides"] if gaps else [])
                + ([f"transitions: from_slide {', '.join(map(str, unexplained))} is weak or missing and needs a why"] if unexplained else []))

    data = _call_with_retry(message, DeckReview.model_json_schema(), validator, no_api=no_api, label="deck")
    return DeckReview.model_validate(data)


def review(target: Path, source: Path | None = None, no_api: bool = False, rules_only: bool = False,
           workers: int = 4) -> Report:
    manifest: Manifest = load(target, source)
    views = clean(view_deck(manifest))
    text = manifest.source.read_text(encoding="utf-8") if manifest.source and manifest.source.exists() else None
    rules = rule_findings(views, text)
    if rules_only:
        return Report(title=manifest.title, slides=[_slide_row(v, None) for v in views], rules=rules)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        reviews = list(pool.map(lambda v: review_slide(v, views, text, no_api), views))
    by_slide = {v.n: r for v, r in zip(views, reviews)}
    deck = review_deck(views, by_slide, text, no_api)
    return Report(title=manifest.title, slides=[_slide_row(v, by_slide[v.n]) for v in views], rules=rules,
                  deck=deck, ran_model=True)


def _slide_row(v: SlideView, r: SlideReview | None) -> dict:
    return {"n": v.n, "file": v.file, "purpose": v.purpose or (r.purpose_inferred if r else ""),
            "inferred": not v.purpose, "works": r.works if r else [],
            "findings": [f.model_dump() for f in r.findings] if r else []}


# ── the report ──────────────────────────────────────────────────────────────

def _finding_md(f: dict | Finding) -> str:
    f = f if isinstance(f, dict) else f.model_dump()
    out = [f"- {'**À corriger**' if f['severity'] == 'problem' else 'À améliorer'}"
           + (f" ({_LABEL.get(f['criterion'], f['criterion'])})" if f.get("criterion") else "")
           + (f" — « {f['quote']} »" if f.get("quote") else "")]
    out.append(f"  - Pourquoi : {f['why']}")
    if f.get("suggestion"):
        out.append(f"  - Piste : {f['suggestion']}")
    return "\n".join(out)


def to_markdown(rep: Report) -> str:
    out = [f"# Relecture du carrousel — {rep.title}", ""]
    if rep.deck:
        out += ["## En bref", "", rep.deck.overall, "", "## Verdict par critère", "",
                "| Critère | Note | Pourquoi |", "|---|---|---|"]
        by = {v.criterion: v for v in rep.deck.verdicts}
        out += [f"| {_LABEL[c]} | {_RATING[by[c].rating]} | {by[c].summary} |" for c in CRITERIA if c in by]
        if rep.deck.transitions:
            out += ["", "## Enchaînements entre slides", "", "| Slides | Ce qui passe de l'une à l'autre | Tient ? | Pourquoi |", "|---|---|---|---|"]
            out += [f"| {t.from_slide} → {t.from_slide + 1} | {t.hands_over} | {_HOLDS[t.holds]} | {t.why or '—'} |"
                    for t in sorted(rep.deck.transitions, key=lambda t: t.from_slide)]
        out += ["", "## Recommandations, par ordre d'utilité", ""]
        out += [f"{i}. **{r.action}** (slide{'s' if len(r.slides) > 1 else ''} {', '.join(map(str, r.slides)) or '—'}) — {r.why}"
                for i, r in enumerate(rep.deck.recommendations, 1)]
        if rep.deck.findings:
            out += ["", "## Fil et vue d'ensemble", ""] + [_finding_md(f) for f in rep.deck.findings]
    if rep.rules:
        out += ["", "## Contrôles automatiques", ""] + [
            _finding_md(f) + (f"\n  - Slide : {f.slide}" if f.slide else "") for f in rep.rules]
    out += ["", "## Slide par slide", ""]
    for s in rep.slides:
        problems = [f for f in s["findings"] if f["severity"] == "problem"]
        better = [f for f in s["findings"] if f["severity"] != "problem"]
        out += [f"### Slide {s['n']} — {s['file']}", ""]
        if s["purpose"]:
            out += [f"*But{' (déduit)' if s['inferred'] else ''} : {s['purpose']}*", ""]
        if s["works"]:
            out += ["**Ce qui fonctionne**"] + [f"- {w}" for w in s["works"]] + [""]
        if better:
            out += ["**Ce qui peut être amélioré**"] + [_finding_md(f) for f in better] + [""]
        if problems:
            out += ["**Ce qui ne va pas**"] + [_finding_md(f) for f in problems] + [""]
        if not s["findings"] and ran(rep):
            out += ["Rien à signaler.", ""]
    return "\n".join(out).rstrip() + "\n"


def ran(rep: Report) -> bool:
    return rep.ran_model
