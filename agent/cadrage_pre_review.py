"""The pre-review of a freshly rendered cadrage deck: the checks that need no author decision, run once generation is done.
Rules, voice and echo checks (no model) and the stage 4 reader (one call per slide, no source, no plan). A blocking gap whose
repair adds no fact (`fix: replace`) can be applied through `fix` (only when asked: `produce --repair-pre-review`); whatever is left is listed, with the
ready `fix` command, in `review/pre_review.md`. A gap that needs a fact from the source (`supply`) is never repaired."""
import re
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

from agent import cadrage_adapt_agent as agent
from agent._base import _call_with_retry
from tools import deck_critic
from tools.deck_cold_read import ClarityGap, clarity_gaps, new_facts
from tools.deck_manifest import load
from tools.deck_review_stages import review_dir_for
from tools.deck_view import SlideView, view_deck

FILE = "pre_review.md"
ICON_FIELD = re.compile(r"^boussole\.(?:pro|con)\d$")     # compass pro/con lines: a ✓ / ✗ icon marks them, which the reader cannot see
_REPAIR = Path(__file__).parent / "prompts" / "deck_critic" / "pre_review_repair.md"


@dataclass
class Reading:
    views: list[SlideView]
    rules: list = field(default_factory=list)                          # deck_critic.Finding: rules, voice, echo, layout
    gaps: list[tuple[int, ClarityGap]] = field(default_factory=list)   # (slide number, gap)


@dataclass
class Repair:
    slide: int
    gap: ClarityGap
    field: str = ""        # « step.field » that holds the quote ("" when none does)
    before: str = ""
    after: str = ""
    text: str = ""         # the passage that was written in place of the quote, once repaired
    skipped: str = ""      # why it was not applied
    breaks: str = ""       # the hard rule the reader's own suggestion would break in its field (listing only)


def read(fmt_dir: Path, no_api: bool = False, only: set[int] | None = None) -> Reading:
    """The checks on the rendered deck. `only` limits the reader to some slides (and skips the rules): used to re-read
    the slides a repair changed."""
    manifest = load(fmt_dir)
    views = deck_critic.clean(view_deck(manifest))
    source = manifest.source.read_text(encoding="utf-8") if manifest.source and manifest.source.exists() else None
    rules = [] if only else [*deck_critic.hard_rule_findings(views, source), *deck_critic.advisory_findings(views)]
    gaps = [(n, g) for n, g in clarity_gaps(views, no_api, only) if not is_icon_line(fmt_dir / "adapt_steps", g.quote)]
    return Reading(views, rules, gaps)


# ── finding the field behind a passage of a slide ───────────────────────────

def _pattern(quote: str) -> re.Pattern:
    """The quote as it may sit in a field: `**` markers anywhere, any kind of space for a space."""
    word = lambda w: "(?:\\*\\*)?".join(re.escape(c) for c in w)       # noqa: E731
    gap = r"(?:\*\*)?[\s\u00a0\u202f]+(?:\*\*)?"
    return re.compile(gap.join(word(w) for w in quote.replace("**", "").split()))


def locate(steps_dir: Path, quote: str) -> list[tuple[str, str]]:
    """Every « step.field » of the picked options whose text holds `quote`, with the field's current value."""
    pat, found = _pattern(quote), []
    for st in agent.STEPS:
        if st.option_model is None:
            continue
        sf, _ = agent._load(steps_dir, st)
        picked = next((o for o in (sf.options if sf else []) if sf.picked and o.id == sf.picked[0]), None)
        for name, value in (picked.fields.items() if picked else []):
            if isinstance(value, str) and pat.search(value):
                found.append((f"{st.name}.{name}", value))
    return found


def is_icon_line(steps_dir: Path, quote: str) -> bool:
    """The quote is a compass pro or con line: the reader flags those because it cannot see their ✓ / ✗ icon, so they are
    left out of the gaps (and of every count)."""
    fields = [name for name, _ in locate(steps_dir, quote)]
    return bool(fields) and all(ICON_FIELD.match(f) for f in fields)


def _marks(value: str, quote: str) -> int:
    """How many `**` the passage already carries in its field."""
    m = _pattern(quote).search(value)
    return m.group(0).count("**") if m else 0


def replace_in(value: str, quote: str, new: str) -> str:
    return _pattern(quote).sub(lambda _: new, value, count=1)


# ── repairing ───────────────────────────────────────────────────────────────

def _hard(full, steps_dir: Path, article: str | None, field_path: str, value: str) -> list[str]:
    """The hard rules a field would break with this value (the deck's own caps and wording rules)."""
    step, name = field_path.split(".")
    fragments, sf, _ = agent._earlier(full, steps_dir, agent.STEP_BY_NAME[step], article)
    fields = {**next(o for o in sf.options if o.id == sf.picked[0]).fields, name: value}
    return agent.field_errors(step, fields, fragments, article)[0]


def plan_repairs(steps_dir: Path, gaps: list[tuple[int, ClarityGap]], full=None, article: str | None = None) -> list[Repair]:
    """One Repair per blocking gap; `skipped` says why a gap cannot be repaired by the code. With `full`, the reader's own
    suggestion is also checked against the field's hard rules (`breaks`), so a listed `fix` command never breaks a cap."""
    out = []
    for n, g in gaps:
        r = Repair(n, g)
        if g.severity != "bloquant":
            r.skipped = "mineur : laissé à l'auteur"
        elif g.fix != "replace":
            r.skipped = "il manque un fait de la source : à fournir par l'auteur"
        else:
            hits = locate(steps_dir, g.quote)
            if len(hits) != 1:
                r.skipped = "le passage n'est dans aucun champ" if not hits else "le passage est dans plusieurs champs"
            else:
                r.field, r.before = hits[0]
                r.after = replace_in(r.before, g.quote, g.suggestion)
                if full is not None:
                    try:
                        r.breaks = next(iter(_hard(full, steps_dir, article, r.field, r.after)), "")
                    except agent.ChoiceError:
                        pass        # a stale step: no check, the listing is advisory
        out.append(r)
    return out


class Rewrite(BaseModel):
    text: str


def rewrite(full, steps_dir: Path, article: str | None, r: Repair, no_api: bool = False) -> str:
    """The replacement of the quoted passage, written by a small call that is given the field and checked against the
    deck's hard rules (caps included): when it exceeds one, the retry loop tells the model the exact limit. The reader
    wrote its suggestion without knowing the room the field has; this call does."""
    step, name = r.field.split(".")
    fragments, sf, _ = agent._earlier(full, steps_dir, agent.STEP_BY_NAME[step], article)
    fields = next(o for o in sf.options if o.id == sf.picked[0]).fields
    value = fields[name]
    plain = value.replace("**", "")

    def validator(data):
        text = Rewrite.model_validate(data).text.strip()
        errors = []
        if text.count("**") > _marks(value, r.gap.quote):
            errors.append("text may keep the `**` marks of the passage but must not add new ones")
        if not text or deck_critic._norm(text) == deck_critic._norm(r.gap.quote):
            errors.append("text must be a rewrite of the passage, not the passage itself")
        if added := new_facts(text, plain):
            errors.append(f"text adds « {', '.join(added)} », which the field does not hold: add no fact, number or name")
        errors += agent.field_errors(step, {**fields, name: replace_in(value, r.gap.quote, text)}, fragments, article)[0]
        return errors

    message = "\n\n---\n\n".join([
        _REPAIR.read_text(encoding="utf-8"),
        f"FIELD: {r.field}\nCURRENT TEXT OF THE FIELD: {value}",
        f"PASSAGE TO REPLACE: {r.gap.quote}",
        f"WHAT THE READER HAD TO GUESS ({r.gap.kind}): {r.gap.why}",
        f"THE READER'S IDEA OF THE FIX (a hint; it may be too long for the field): {r.gap.suggestion}"])
    data = _call_with_retry(message, Rewrite.model_json_schema(), validator, no_api=no_api, label=f"repair {r.field}")
    return Rewrite.model_validate(data).text.strip()


def apply_repairs(full, steps_dir: Path, article: str | None, repairs: list[Repair], no_api: bool = False,
                  rewrite_fn=rewrite) -> list[Repair]:
    """Apply each repairable one through `fix`, with the text `rewrite_fn` writes for the passage (the deck's hard rules
    are checked once more before the write: a rewrite that still breaks one is skipped). Returns the ones applied."""
    applied = []
    for r in repairs:
        if r.skipped or not r.field:
            continue
        step, name = r.field.split(".")
        # an earlier repair may have changed this very field: start again from its current value
        hits = dict(locate(steps_dir, r.gap.quote))
        if r.field not in hits:
            r.skipped = "le passage a déjà changé"
            continue
        try:
            text = rewrite_fn(full, steps_dir, article, r, no_api)
            new = replace_in(hits[r.field], r.gap.quote, text)
            if hard := _hard(full, steps_dir, article, r.field, new):
                r.skipped = f"la réécriture casse une règle : {hard[0]}"
                continue
            agent.fix(full, steps_dir, r.field, new, article)
        except (agent.ChoiceError, RuntimeError, ValueError) as e:
            r.skipped = f"réécriture impossible : {e}"
            continue
        r.before, r.after, r.text = hits[r.field], new, text
        applied.append(r)
    return applied


# ── the report ──────────────────────────────────────────────────────────────

def blocking(gaps: list[tuple[int, ClarityGap]]) -> int:
    return sum(g.severity == "bloquant" for _, g in gaps)


def report(deck_title: str, fmt_dir: Path, reading: Reading, repairs: list[Repair], applied: list[Repair],
           before: int, after: int, repaired: bool) -> str:
    left = [r for r in repairs if r not in applied]
    out = [f"# Pre-review — {deck_title}", "",
           "Contrôles faits à la fin de la génération, sans décision de l'auteur : règles, voix, écho, mise en page, puis lecteur "
           "à froid (sans source ni plan). Rien n'est modifié par ce fichier ; les étapes de relecture lisent le carrousel tel qu'il est.", "",
           f"Écarts bloquants : {before} avant réparation" + (f", {after} après." if repaired else f" ({'aucune réparation faite' if not applied else ''})."), ""]
    if applied:
        out += ["## Réparées (aucun fait ajouté)", ""]
        for r in applied:
            out += [f"- slide {r.slide}, {r.field} : « {r.gap.quote} » → « {r.text} »"]
        out.append("")
    if left:
        out += ["## À traiter", ""]
        for r in left:
            g = r.gap
            out += [f"### slide {r.slide} · {'à corriger' if g.severity == 'bloquant' else 'à améliorer'} ({g.kind})",
                    f"« {g.quote} »", f"Pourquoi : {g.why}", f"Suggestion : {g.suggestion}"]
            if r.skipped:
                out.append(f"Non réparé : {r.skipped}")
            if r.field and not r.skipped and r.breaks:
                out.append(f"Cette suggestion casse une règle du carrousel ({r.breaks}) : raccourcissez-la avant de l'appliquer.")
            elif r.field and not r.skipped:
                out.append(f"Commande : python main.py fix {fmt_dir} {r.field} \"{r.after}\"")
            out.append("")
    if reading.rules:
        out += ["## Règles, voix, écho, mise en page", ""]
        for f in reading.rules:
            out += [f"- slide {f.slide or '—'} · {f.criterion} · « {f.quote} » : {f.why}"]
        out.append("")
    if not (applied or left or reading.rules):
        out += ["Rien à signaler.", ""]
    return "\n".join(out).rstrip() + "\n"


def write(fmt_dir: Path, text: str) -> Path:
    d = review_dir_for(fmt_dir)
    d.mkdir(parents=True, exist_ok=True)
    path = d / FILE
    path.write_text(text, encoding="utf-8")
    return path
