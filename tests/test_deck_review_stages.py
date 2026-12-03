"""The staged review: the stage table, the finding model, the cap, the stage file, the context built from earlier
files, and the run of a stage with the model call faked."""
from pathlib import Path

import pytest

from tools.deck_review_stages import (MAX_FINDINGS, STAGES, StageError, StageFinding, build_message, earlier_context,
                                      filename, quote_errors, render, select)
from tools.deck_view import Element, SlideView

PROMPTS = Path("agent/prompts/deck_critic")


def _f(sev="improvement", **kw):
    return StageFinding(severity=sev, why="w", piste="p", **kw)


# ── selection and file rendering ────────────────────────────────────────────

def test_select_puts_problems_first_caps_at_seven_and_fills_with_the_fixed_ones():
    model = [_f("improvement", constat=f"i{i}") for i in range(6)] + [_f("problem", constat=f"p{i}") for i in range(3)]
    fixed = [_f(constat=f"x{i}") for i in range(3)]
    out = select(model, fixed)
    assert len(out) == MAX_FINDINGS == 7
    assert [f.constat for f in out[:3]] == ["p0", "p1", "p2"]
    assert not any(f.constat.startswith("x") for f in out)
    out = select([_f(constat="m0"), _f(constat="m1")], [_f(constat=f"x{i}") for i in range(9)])
    assert len(out) == 7 and [f.constat for f in out[:2]] == ["m0", "m1"]


def test_a_structure_finding_renders_constat_pourquoi_piste_under_a_slides_heading():
    f = StageFinding(slides=[3, 4], criterion="flow", severity="problem", constat="c", why="p", piste="r")
    text = render(STAGES[2], "Deck", [f])
    for part in ("## 2.1 — slides 3 → 4 · à corriger (Fil logique)", "Constat : c", "Pourquoi : p", "Piste : r",
                 "Gardez, supprimez ou réécrivez chaque suggestion"):
        assert part in text, part


def test_the_heading_names_one_slide_non_consecutive_slides_or_the_deck():
    for slides, where in (([6], "— slide 6 ·"), ([3, 5], "— slides 3, 5 ·"), ([], "— deck ·")):
        assert where in render(STAGES[2], "D", [_f(slides=slides, criterion="flow")])


def test_a_passage_finding_renders_the_quote_first_and_no_constat():
    text = render(STAGES[3], "D", [_f(slides=[6], criterion="relevance", quote="la citation")])
    assert text.index("« la citation »") < text.index("Pourquoi :") and "Constat" not in text


def test_stage_one_writes_its_plan_before_the_findings():
    text = render(STAGES[1], "D", [_f(slides=[2])], plan="Promesse : x")
    assert text.index("## Plan") < text.index("Promesse : x") < text.index("## 1.1")


def test_an_empty_stage_says_so():
    assert "Aucun constat" in render(STAGES[2], "D", [])


def test_filenames():
    assert filename(STAGES[3]) == "3_content.md"
    assert filename(STAGES[3], previous=True) == "3_content.previous.md"


# ── prompts, context, messages, quotes ──────────────────────────────────────

def _prompt(stage):
    return (PROMPTS / STAGES[stage].prompt).read_text(encoding="utf-8")


def _views():
    return [SlideView(n, f"0{n}.html", "", [Element("title", f"Titre {n}", 60, 700, 10)], []) for n in (1, 2)]


def test_each_prompt_exists_asks_for_the_cap_and_keeps_to_its_own_stage():
    for n in STAGES:
        assert "{{max_findings}}" in _prompt(n)
    assert "Cohérence interne" in _prompt(3) and "Exactitude" in _prompt(3) and "Naturel" not in _prompt(3)
    assert "Naturel" in _prompt(4) and "Clarté" in _prompt(4) and "Exactitude" not in _prompt(4)
    assert "Promesse" in _prompt(1) and "Arrivée" in _prompt(1)
    assert "consécutive" in _prompt(2)


def test_the_cap_is_filled_from_the_constant_not_typed_in_the_prompt():
    msg = build_message(STAGES[2], _views(), None, "")
    assert str(MAX_FINDINGS) in msg and "{{max_findings}}" not in msg


def test_earlier_files_reach_the_prompt_as_the_author_left_them(tmp_path):
    (tmp_path / "1_plan.md").write_text("## 1.1 — slide 2\nPiste : ma version\n", encoding="utf-8")
    ctx = earlier_context(tmp_path, 2)
    assert "ma version" in ctx and "FICHIER 1_plan.md" in ctx and "texte du constat supprimé" not in ctx


def test_stage_one_has_no_context_and_a_missing_previous_file_is_refused(tmp_path):
    assert earlier_context(tmp_path, 1) == ""
    with pytest.raises(StageError, match="1_plan.md"):
        earlier_context(tmp_path, 2)


def test_an_emptied_earlier_file_is_still_context(tmp_path):
    (tmp_path / "1_plan.md").write_text("\n", encoding="utf-8")
    assert "FICHIER 1_plan.md" in earlier_context(tmp_path, 2)


def test_a_per_slide_message_holds_only_that_slide():
    v = _views()
    one = build_message(STAGES[3], v, None, "", v[0])
    assert "Titre 1" in one and "Titre 2" not in one.split("SLIDE 1", 1)[1]
    whole = build_message(STAGES[2], v, None, "")
    assert "SLIDE 1" in whole and "SLIDE 2" in whole


def test_quote_errors():
    texts = {1: "un texte de la slide un", 4: "un lien rompu ici"}
    assert any("not on the slide" in e for e in quote_errors(STAGES[3], [_f(slides=[1], quote="absent")], texts))
    assert any("needs a quote" in e for e in quote_errors(STAGES[3], [_f(slides=[1])], texts))
    assert quote_errors(STAGES[2], [_f(slides=[1])], texts) == []
    assert quote_errors(STAGES[2], [_f(slides=[3, 4], quote="lien rompu")], texts) == []
