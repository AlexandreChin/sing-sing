import json

from tools import deck_review_decisions as d

GEN = """# Contenu
## 3.1 — slide 2 (Cadre) · à corriger (Clarté)
« la dette explose »
Pourquoi : flou.
Suggestion : préciser.

## 3.2 — slide 3 (Fil) · à améliorer
« un autre passage »
Suggestion : couper.
"""


def _setup(tmp_path, edited):
    (tmp_path / ".generated").mkdir()
    (tmp_path / ".generated" / "3_content.md").write_text(GEN, encoding="utf-8")
    (tmp_path / "3_content.md").write_text(edited, encoding="utf-8")


def test_parse_blocks_stage3():
    b = d.parse_blocks(3, GEN)
    assert set(b) == {"3.1", "3.2"}
    assert b["3.1"].quote == "la dette explose" and b["3.1"].criterion == "Clarté"
    assert b["3.2"].severity == "improvement"


def test_a_clarity_finding_is_parsed_and_tallied_under_clarity(tmp_path):
    gen = ("# Review — stage 4 · Clarity        D\n\n## À corriger\n\n"
           "### 4.1 — slide 7 (Trois principes) · à corriger (Clarity)\n« La décision lit le chemin suivi »\n"
           "Pourquoi : rien de concret derrière.\nSuggestion : Un jury regarde d'où le candidat est parti.\n")
    b = d.parse_blocks(4, gen)
    assert b["4.1"].criterion == "Clarity" and b["4.1"].severity == "problem" and b["4.1"].quote.startswith("La décision")
    (tmp_path / ".generated").mkdir()
    (tmp_path / ".generated" / "4_clarity.md").write_text(gen, encoding="utf-8")
    (tmp_path / "4_clarity.md").write_text(gen.replace("Un jury regarde", "Un jury compare"), encoding="utf-8")
    assert d.log_decisions(tmp_path, 4) == {"kept": 0, "edited": 1, "deleted": 0}
    assert "Clarity" in d.summary(tmp_path)


def test_a_wording_file_is_stage_five(tmp_path):
    gen = "## 5.1 — slide 2 (Cadre) · à améliorer (Naturel)\n« un tic »\nPourquoi : w\nSuggestion : s\n"
    assert d.parse_blocks(5, gen)["5.1"].criterion == "Naturel"
    (tmp_path / ".generated").mkdir()
    (tmp_path / ".generated" / "5_wording.md").write_text(gen, encoding="utf-8")
    (tmp_path / "5_wording.md").write_text("", encoding="utf-8")
    assert d.log_decisions(tmp_path, 5) == {"kept": 0, "edited": 0, "deleted": 1}


def test_decide_kept_edited_deleted():
    edited = GEN.replace("préciser", "préciser autrement").split("## 3.2")[0]
    assert d.decide(3, GEN, edited) == {"3.1": "edited", "3.2": "deleted"}
    assert d.decide(3, GEN, GEN) == {"3.1": "kept", "3.2": "kept"}


def test_log_is_idempotent_and_summarised(tmp_path):
    _setup(tmp_path, GEN.split("## 3.2")[0])
    assert d.log_decisions(tmp_path, 3) == {"kept": 1, "edited": 0, "deleted": 1}
    d.log_decisions(tmp_path, 3)
    lines = (tmp_path / d.LOG).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and json.loads(lines[0])["decision"] == "kept"
    assert "Clarté" in d.summary(tmp_path)


def test_applied_report(tmp_path):
    _setup(tmp_path, GEN)
    line = d.applied_report(tmp_path, 3, "ici « un autre passage » reste")
    assert "1 constat(s) déjà appliqué" in line and "3.2" in line
    assert d.applied_report(tmp_path, 4, "x") == ""   # no stage 4 file here
