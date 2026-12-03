"""The staged review: the stage table, the finding model, the cap, the stage file, the context built from earlier
files, and the run of a stage with the model call faked."""
from tools.deck_review_stages import (MAX_FINDINGS, STAGES, StageFinding, filename, render, select)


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
