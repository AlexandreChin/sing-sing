"""What the author did with the staged review's files. Two things, neither of which touches the author's files:

- which findings of a stage are already applied to the deck (their quote is gone from the slides) and which are still
  pending, reported when the next stage runs;
- what the author kept, edited or deleted: the generated version of each stage file is saved in `review/.generated/`, and
  when the next stage runs (or `review --decisions` is asked) it is compared with the file as the author left it. The
  decisions are appended to `review/decisions.jsonl`, once per generated version, to show which checks are always deleted.
There is no parser of the author's text beyond the headings the renderer writes."""
import hashlib
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

from tools.deck_critic import _norm

_GENERATED = ".generated"
_LOGGED = "logged.json"
LOG = "decisions.jsonl"
_HEAD = re.compile(r"^#{2,3} (\d)\.(\d+) — (.+?) · (à corriger|à améliorer)(?: \((.+?)\))?\s*$")


@dataclass
class Block:
    id: str
    text: str
    quote: str = ""
    severity: str = ""
    criterion: str = ""
    slide: str = ""
    suggestion: str = ""     # the « Suggestion » line, to log what the author changed it into


def _quote(line: str) -> str:
    m = re.search(r"«\s*(.+?)\s*»", line)
    return m.group(1) if m else ""


def _suggestion(sec: str) -> str:
    m = re.search(r"(?m)^Suggestion : (.+)$", sec)
    return m.group(1).strip() if m else ""


def parse_blocks(n: int, text: str) -> dict[str, Block]:
    """The findings of a stage file, by id, read from the headings the renderer writes."""
    out: dict[str, Block] = {}
    for sec in re.split(r"(?m)^(?=#{2,3} )", text):
        first = sec.split("\n", 1)[0]
        body = " ".join(sec.split())
        if n in (3, 4, 5):
            m = _HEAD.match(first)
            if m and m.group(1) == str(n):
                q = re.search(r"(?m)^« (.+) »$", sec)
                out[f"{n}.{m.group(2)}"] = Block(f"{n}.{m.group(2)}", body, q.group(1) if q else "",
                                                 "problem" if m.group(4) == "à corriger" else "improvement",
                                                 m.group(5) or "", m.group(3), _suggestion(sec))
        elif "Suggestion :" in sec:
            if n == 1 and (k := re.match(r"## (Promesse|Fil|Arrivée)\s*$", first)):
                actuel = next((ln for ln in sec.split("\n") if ln.startswith("Actuel :")), "")
                out[k.group(1).lower()] = Block(k.group(1).lower(), body, _quote(actuel), suggestion=_suggestion(sec))
            elif n == 2 and (k := re.match(r"### (\d+)\. ", first)):
                out[f"slide:{k.group(1)}"] = Block(f"slide:{k.group(1)}", body, slide=k.group(1), suggestion=_suggestion(sec))
            elif n == 2 and (k := re.match(r"### Nouvelle slide après la slide (\d+)", first)):
                out[f"after:{k.group(1)}"] = Block(f"after:{k.group(1)}", body, slide=k.group(1))
    return out


def _file(review_dir: Path, n: int) -> Path:
    from tools.deck_review_stages import STAGES, filename
    return review_dir / filename(STAGES[n])


def save_generated(review_dir: Path, n: int) -> None:
    """Keep the stage file exactly as generated, before the author edits it."""
    src = _file(review_dir, n)
    (review_dir / _GENERATED).mkdir(exist_ok=True)
    (review_dir / _GENERATED / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def decide(n: int, generated: str, edited: str) -> dict[str, str]:
    """For each generated finding: kept as is, edited, or deleted."""
    gen, now = parse_blocks(n, generated), parse_blocks(n, edited)
    return {i: ("deleted" if i not in now else "kept" if now[i].text == b.text else "edited") for i, b in gen.items()}


def _logged(review_dir: Path) -> dict:
    try:
        return json.loads((review_dir / _GENERATED / _LOGGED).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def log_decisions(review_dir: Path, n: int) -> dict[str, int] | None:
    """Append what the author did with stage n's file, once per generated version. None when there is nothing to compare
    (no saved generated file, or the author's file is gone)."""
    gen_path, edited_path = review_dir / _GENERATED / _file(review_dir, n).name, _file(review_dir, n)
    if not gen_path.exists() or not edited_path.exists():
        return None
    generated = gen_path.read_text(encoding="utf-8")
    key = hashlib.sha256(generated.encode("utf-8")).hexdigest()
    done = _logged(review_dir)
    counts = {"kept": 0, "edited": 0, "deleted": 0}
    decisions = decide(n, generated, edited_path.read_text(encoding="utf-8"))
    for d in decisions.values():
        counts[d] += 1
    if done.get(str(n)) == key:
        return counts if decisions else None
    blocks, now = parse_blocks(n, generated), parse_blocks(n, edited_path.read_text(encoding="utf-8"))
    with (review_dir / LOG).open("a", encoding="utf-8") as f:
        for i, d in decisions.items():
            b = blocks[i]
            row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "stage": n, "id": i, "decision": d,
                   "criterion": b.criterion, "severity": b.severity, "slide": b.slide,
                   "quote": b.quote, "suggestion": b.suggestion}
            if d == "edited":
                row["edited_suggestion"] = now[i].suggestion      # what the author wrote instead: the raw material of a rule
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    done[str(n)] = key
    (review_dir / _GENERATED / _LOGGED).write_text(json.dumps(done), encoding="utf-8")
    return counts if decisions else None


def applied_report(review_dir: Path, n: int, deck_text: str) -> str:
    """Of the findings stage n's file still holds, how many are applied to the deck (the quote is gone) and which are
    pending. Only findings that quote a passage can be checked."""
    f = _file(review_dir, n)
    if not f.exists():
        return ""
    hay = _norm(deck_text)
    applied, pending = [], []
    for b in parse_blocks(n, f.read_text(encoding="utf-8")).values():
        if b.quote:
            (pending if _norm(b.quote) in hay else applied).append(b.id)
    if not applied and not pending:
        return ""
    line = f"Étape {n} : {len(applied)} constat(s) déjà appliqué(s) au carrousel, {len(pending)} en attente"
    return line + (f" ({', '.join(pending)})." if pending else ".")


def notes_for_run(review_dir: Path, n: int, deck_text: str) -> list[str]:
    """The lines printed when stage n runs: what was done with the previous stage's file, and with this stage's own file
    when it is rerun (its decisions are logged before the file is overwritten)."""
    notes = []
    if n >= 2:
        if (c := log_decisions(review_dir, n - 1)) and sum(c.values()):
            notes.append(f"Étape {n - 1} : {c['kept']} gardé(s), {c['edited']} modifié(s), {c['deleted']} supprimé(s).")
        if line := applied_report(review_dir, n - 1, deck_text):
            notes.append(line)
    log_decisions(review_dir, n)
    return notes


def summary(review_dir: Path) -> str:
    """The tally per stage and criterion, after logging every stage's current decisions."""
    for n in (1, 2, 3, 4, 5):
        log_decisions(review_dir, n)
    path = review_dir / LOG
    if not path.exists():
        return "Aucune décision enregistrée : lancez une étape, éditez son fichier, puis l'étape suivante."
    tally: dict[tuple, dict[str, int]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        t = tally.setdefault((r["stage"], r["criterion"] or "-"), {"kept": 0, "edited": 0, "deleted": 0})
        t[r["decision"]] += 1
    rows = ["étape  critère          gardés  modifiés  supprimés"]
    for (stage, crit), t in sorted(tally.items()):
        rows.append(f"{stage:<6} {crit:<16} {t['kept']:>6}  {t['edited']:>8}  {t['deleted']:>9}")
    return "\n".join(rows)
