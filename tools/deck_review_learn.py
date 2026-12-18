"""What the author's decisions say about the review, across decks: report only, nothing is filtered or written.

- `deletion_report`: for each stage and criterion, in how many decks the author deleted most of its findings. A finding type
  deleted in at least 4 of the last 5 decks that had it is a candidate for demotion to a one-line note; the filter is not
  switched on yet (it needs several reviewed decks), the report only says which would qualify and why not yet.
- `proposals`: a wording the author rewrote or deleted in two findings (a run of 3 words in the quoted passages) is shown with
  a draft entry for `agent/prompts/deck_critic/ai_tells.yml`. The author approves it by pasting it; nothing is added unasked.
Reads `review/decisions.jsonl` of each deck (`tools/deck_review_decisions.py` writes it)."""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from tools.deck_critic import _norm

MIN_DECKS, WINDOW, MOSTLY = 4, 5, 0.5     # a filter needs 4 decks; it looks at the last 5; « deleted » = more than half


def find_logs(root: Path) -> list[Path]:
    root = Path(root)
    return sorted(root.rglob("review/decisions.jsonl"), key=lambda p: _first_at(p)) if root.is_dir() else [root]


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _first_at(path: Path) -> str:
    rows = _rows(path)
    return rows[0]["at"] if rows else ""


def _deck(path: Path) -> str:
    """A deck's identity: the folder that holds its review/ folder."""
    return str(path.parent.parent)


def deletion_report(logs: list[Path]) -> str:
    per: dict[tuple, list[tuple[str, bool, int]]] = defaultdict(list)       # (stage, criterion) -> [(deck, mostly deleted, n)]
    for path in logs:
        deck = _deck(path)
        by: dict[tuple, Counter] = defaultdict(Counter)
        for r in _rows(path):
            by[(r["stage"], r["criterion"] or "-")][r["decision"]] += 1
        for key, c in by.items():
            total = sum(c.values())
            per[key].append((deck, c["deleted"] / total > MOSTLY, total))
    out = ["étape  critère          decks  supprimés en majorité  demotion"]
    for (stage, crit), decks in sorted(per.items()):
        last = decks[-WINDOW:]
        hit = sum(d for _, d, _ in last)
        enough = len(decks) >= MIN_DECKS
        verdict = ("à rétrograder en note" if enough and hit >= 4
                   else f"non (il faut {MIN_DECKS} decks, il y en a {len(decks)})" if not enough else "non")
        out.append(f"{stage:<6} {crit:<16} {len(decks):>5}  {hit:>3} sur {len(last):<14} {verdict}")
    return "\n".join(out) if per else "Aucune décision enregistrée."


def _grams(quote: str, size: int = 3) -> set[str]:
    words = _norm(quote).split()
    return {" ".join(words[i:i + size]) for i in range(len(words) - size + 1)}


def proposals(logs: list[Path]) -> list[tuple[str, list[dict]]]:
    """(a 3-word run, the findings that quote it) for every run quoted in two or more edited or deleted findings.
    Old logs carry no quote: they give no proposal."""
    seen: dict[str, list[dict]] = defaultdict(list)
    for path in logs:
        for r in _rows(path):
            if r["decision"] in ("edited", "deleted") and r.get("quote"):
                for g in _grams(r["quote"]):
                    seen[g].append({**r, "deck": _deck(path)})
    return sorted(((g, rows) for g, rows in seen.items() if len(rows) >= 2), key=lambda kv: -len(kv[1]))


def draft_entry(gram: str, rows: list[dict]) -> str:
    edits = [f"« {r['suggestion']} » → « {r['edited_suggestion']} »" for r in rows if r.get("edited_suggestion")]
    return "\n".join([f'  - pattern: "\\\\b{re.escape(gram).replace(chr(92) + " ", chr(92) + "s+")}\\\\b"',
                      f'    why: "À écrire : repéré dans {len(rows)} constats que l\'auteur a réécrits ou supprimés."',
                      '    hint: "À écrire."'] + [f"    # {e}" for e in edits[:3]])


def report(root: Path) -> str:
    logs = find_logs(root)
    if not logs:
        return f"Aucun review/decisions.jsonl sous {root}."
    shown = lambda p: str(Path(_deck(p)).relative_to(root)) if Path(_deck(p)).is_relative_to(root) else _deck(p)   # noqa: E731
    out = [f"{len(logs)} deck(s) : " + ", ".join(shown(p) for p in logs), "", deletion_report(logs), ""]
    props = proposals(logs)
    if not props:
        out.append("Aucune proposition de règle : il faut une même formulation dans deux constats réécrits ou supprimés "
                   "(les anciens journaux ne gardent pas la citation).")
    else:
        out.append("Propositions pour agent/prompts/deck_critic/ai_tells.yml (rien n'est ajouté : collez celles que vous voulez, "
                   "puis écrivez le « why » et le « hint ») :")
        for g, rows in props[:10]:
            out += ["", f"# « {g} » : {len(rows)} constats ({', '.join(sorted({str(Path(r['deck']).relative_to(root)) if Path(r['deck']).is_relative_to(root) else r['deck'] for r in rows}))})", draft_entry(g, rows)]
    return "\n".join(out)
