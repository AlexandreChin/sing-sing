"""What the decisions say across decks: the log keeps the quote and the author's rewrite, the report says which finding types
are mostly deleted (and why a filter is not on yet) and drafts a rule for a wording rewritten twice. Report only."""
import json
from pathlib import Path

import main
from tools import deck_review_decisions as d
from tools import deck_review_learn as learn

GEN = ("# Review — stage 5 · Wording        D\n\n"
       "## 5.1 — slide 2 (Cadre) · à améliorer (Naturel)\n« au cœur de la question »\nPourquoi : w\nSuggestion : au centre de la question\n\n"
       "## 5.2 — slide 3 (Fil) · à améliorer (Naturel)\n« un autre passage »\nPourquoi : w\nSuggestion : couper\n")


def _deck(root: Path, name: str, generated: str, edited: str, n: int = 5, stage_file: str = "5_wording.md") -> Path:
    review = root / name / "cadrage_logique" / "review"
    (review / ".generated").mkdir(parents=True)
    (review / ".generated" / stage_file).write_text(generated, encoding="utf-8")
    (review / stage_file).write_text(edited, encoding="utf-8")
    d.log_decisions(review, n)
    return review / "decisions.jsonl"


def test_the_log_keeps_the_quote_the_suggestion_and_what_the_author_wrote_instead(tmp_path):
    log = _deck(tmp_path, "a", GEN, GEN.replace("au centre de la question", "sur la question").split("## 5.2")[0])
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    edited = next(r for r in rows if r["id"] == "5.1")
    assert edited["decision"] == "edited" and edited["quote"] == "au cœur de la question"
    assert edited["suggestion"] == "au centre de la question" and edited["edited_suggestion"] == "sur la question"
    assert next(r for r in rows if r["id"] == "5.2")["decision"] == "deleted" and "edited_suggestion" not in rows[1]


def test_a_finding_type_is_not_demoted_before_four_decks_have_it(tmp_path):
    for name in "ab":
        _deck(tmp_path, name, GEN, "")                                   # everything deleted
    text = learn.deletion_report(learn.find_logs(tmp_path))
    assert "Naturel" in text and "2 sur 2" in text and "non (il faut 4 decks, il y en a 2)" in text


def test_a_finding_type_deleted_in_four_of_the_last_five_decks_would_be_demoted(tmp_path):
    for name in "abcde":
        _deck(tmp_path, name, GEN, "" if name != "e" else GEN)           # deleted in four decks, kept in the last
    assert "4 sur 5" in learn.deletion_report(learn.find_logs(tmp_path)) and "à rétrograder en note" in learn.deletion_report(learn.find_logs(tmp_path))


def test_a_wording_rewritten_in_two_findings_becomes_a_draft_entry_and_nothing_is_written(tmp_path):
    _deck(tmp_path, "a", GEN, "")
    _deck(tmp_path, "b", GEN.replace("au centre de la question", "au centre"), GEN.split("## 5.2")[0].replace("au centre", "sur"))
    props = learn.proposals(learn.find_logs(tmp_path))
    found = dict(props)
    assert "au cœur de" in found and len(found["au cœur de"]) == 2 and len({r["deck"] for r in found["au cœur de"]}) == 2
    entry = learn.draft_entry("au cœur de", found["au cœur de"])
    assert "pattern:" in entry and "cœur" in entry and "# « au centre » → « sur de la question »" in entry
    assert "ai_tells" in learn.report(tmp_path) and "rien n'est ajouté" in learn.report(tmp_path)


def test_an_old_log_without_quotes_gives_no_proposal(tmp_path):
    log = tmp_path / "old" / "cadrage_logique" / "review"
    log.mkdir(parents=True)
    (log / "decisions.jsonl").write_text(json.dumps({"at": "2026-12-14T10:00:00", "stage": 3, "id": "3.1", "decision": "deleted",
                                                      "criterion": "Pertinence", "severity": "problem", "slide": "2"}) + "\n", encoding="utf-8")
    assert learn.proposals(learn.find_logs(tmp_path)) == []
    assert "Aucune proposition de règle" in learn.report(tmp_path)


def test_the_review_command_prints_the_report(tmp_path, capsys):
    import asyncio
    _deck(tmp_path, "a", GEN, "")
    asyncio.run(main.cmd_review(main._build_parser().parse_args(["review", str(tmp_path), "--learn"])))
    assert "1 deck(s) : a/cadrage_logique" in capsys.readouterr().out
