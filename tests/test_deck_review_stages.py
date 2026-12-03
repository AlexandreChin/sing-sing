"""The staged review: the stage table, the finding model, the cap, the stage file, the context built from earlier
files, and the run of a stage with the model call faked."""
import json
from pathlib import Path

import pytest

from extractors.cadrage import extract
from models.cadrage_presentation import CadragePresentation
from renderer.instagram_carousel import cadrage as renderer
from tests._carousel_steps_fixtures import full
from tools import deck_critic as critic
from tools import deck_manifest as mf
from tools import deck_review_stages as stages
from tools.deck_review_stages import (MAX_FINDINGS, STAGES, StageError, StageFinding, build_message, earlier_context,
                                      filename, quote_errors, render, run_stage, select)
from tools.deck_view import Element, SlideView, view_deck
import asyncio

import main

DECK = json.loads(Path("tests/fixtures/cadrage_v2_deck.json").read_text(encoding="utf-8"))
ARTICLE = Path("samples/articles/imf_requilibrer_ia/article.txt").read_text(encoding="utf-8")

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


# ── running a stage, the model call faked ───────────────────────────────────

@pytest.fixture(scope="module")
def deck_dir(tmp_path_factory):
    root = tmp_path_factory.mktemp("deck") / "article" / "cadrage_logique"
    renderer.generate_html(extract(full(), CadragePresentation.model_validate(DECK)), root / "html")
    (root.parent.parent / "article.txt").write_text(ARTICLE, encoding="utf-8")
    return root


@pytest.fixture
def deck(deck_dir):
    """The deck folder with a clean review/ folder for each test."""
    import shutil
    shutil.rmtree(deck_dir / "review", ignore_errors=True)
    return deck_dir


@pytest.fixture(scope="module")
def slide_text(deck_dir):
    return {v.n: v.elements[0].text for v in critic.clean(view_deck(mf.load(deck_dir)))}


class FakeStageCall:
    def __init__(self, slide_text, structure_findings=None, bad_quote=False, silent_slides=False):
        self.labels, self.messages, self.errors = [], {}, []
        self.slide_text, self.structure, self.bad, self.silent = slide_text, structure_findings, bad_quote, silent_slides

    def __call__(self, message, schema, validator, no_api=False, label="", system=None):
        self.labels.append(label)
        self.messages[label] = message
        if label == "stage1":
            data = {"plan": "Promesse : p", "findings": [{"slides": [2], "criterion": "flow", "severity": "problem",
                                                          "constat": "c", "why": "w", "piste": "r"}]}
        elif label == "stage2":
            data = {"plan": "", "findings": self.structure if self.structure is not None else
                    [{"slides": [3, 4], "criterion": "flow", "severity": "problem", "constat": "c", "why": "w", "piste": "r"}]}
        else:
            n = int(label.split()[-1])
            quote = "Texte introuvable" if self.bad else self.slide_text[n]
            data = {"findings": [] if self.silent else [{"slides": [n], "criterion": "relevance", "severity": "improvement",
                                                         "quote": quote, "why": "w", "piste": "r"}]}
        self.errors += validator(data)
        return data


def _fake(monkeypatch, slide_text, **kw):
    fake = FakeStageCall(slide_text, **kw)
    monkeypatch.setattr(stages, "_call_with_retry", fake)
    return fake


def test_stage_one_writes_the_plan_and_its_findings_in_the_review_folder(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    assert not (deck / "review").exists()
    res = run_stage(deck, 1)
    text = (deck / "review" / "1_plan.md").read_text(encoding="utf-8")
    assert res.path == deck / "review" / "1_plan.md" and "## Plan" in text and "Promesse : p" in text
    assert res.count == text.count("\n## 1.") == 1 and fake.labels == ["stage1"]


def test_stage_two_is_refused_without_stage_one_and_calls_no_model(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    with pytest.raises(StageError, match="1_plan.md"):
        run_stage(deck, 2)
    assert fake.labels == []


def test_stage_two_receives_the_edited_stage_one_file(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    f = deck / "review" / "1_plan.md"
    f.write_text(f.read_text(encoding="utf-8") + "\nPiste : ma version\n", encoding="utf-8")
    run_stage(deck, 2)
    assert "ma version" in fake.messages["stage2"]


def test_an_empty_stage_one_file_does_not_stop_stage_two(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    (deck / "review" / "1_plan.md").write_text("", encoding="utf-8")
    assert run_stage(deck, 2).path.exists()


def test_stages_three_and_four_call_the_model_once_per_slide(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    run_stage(deck, 2)
    run_stage(deck, 3)
    assert sorted(l for l in fake.labels if l.startswith("stage3")) == sorted(f"stage3 slide {i}" for i in range(1, 10))
    assert slide_text[2] not in fake.messages["stage3 slide 1"].split("SLIDE 1", 1)[1]
    assert not fake.errors


def test_more_than_seven_findings_are_cut_to_seven(deck, slide_text, monkeypatch):
    many = [{"slides": [3], "criterion": "flow", "severity": "improvement", "constat": f"c{i}", "why": "w", "piste": "r"}
            for i in range(12)]
    _fake(monkeypatch, slide_text, structure_findings=many)
    run_stage(deck, 1)
    assert run_stage(deck, 2).count == 7


def test_zero_findings_writes_a_file_that_says_so(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text, structure_findings=[])
    run_stage(deck, 1)
    res = run_stage(deck, 2)
    assert res.count == 0 and "Aucun constat" in res.path.read_text(encoding="utf-8")


def test_a_quote_not_on_the_slide_is_sent_back(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text, bad_quote=True)
    run_stage(deck, 1)
    run_stage(deck, 2)
    run_stage(deck, 3)
    assert any("not on the slide" in e for e in fake.errors)


def test_a_rerun_keeps_one_previous_holding_the_edited_text(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text)
    f, prev = deck / "review" / "1_plan.md", deck / "review" / "1_plan.previous.md"
    run_stage(deck, 1)
    f.write_text(f.read_text(encoding="utf-8") + "ÉDITÉ-1", encoding="utf-8")
    run_stage(deck, 1)
    assert "ÉDITÉ-1" in prev.read_text(encoding="utf-8")
    f.write_text(f.read_text(encoding="utf-8") + "ÉDITÉ-2", encoding="utf-8")
    run_stage(deck, 1)
    assert "ÉDITÉ-2" in prev.read_text(encoding="utf-8") and "ÉDITÉ-1" not in prev.read_text(encoding="utf-8")
    assert "ÉDITÉ" not in f.read_text(encoding="utf-8")


def test_stage_three_adds_the_hard_rule_findings_and_stage_four_the_advisory_ones(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text, silent_slides=True)
    marked = lambda c, m: [critic.Finding(slide=2, criterion=c, severity="problem", why=m, quote="", suggestion="")]   # noqa: E731
    monkeypatch.setattr(stages, "hard_rule_findings", lambda v, s: marked("accuracy", "MARQUE-DUR") + marked("non_repetition", "MARQUE-REPET"))
    monkeypatch.setattr(stages, "advisory_findings", lambda v: marked("voice", "MARQUE-VOIX"))
    run_stage(deck, 1)
    run_stage(deck, 2)
    t3 = run_stage(deck, 3).path.read_text(encoding="utf-8")
    t4 = run_stage(deck, 4).path.read_text(encoding="utf-8")
    assert "MARQUE-DUR" in t3 and "MARQUE-VOIX" not in t3 and "MARQUE-REPET" not in t3
    assert "MARQUE-VOIX" in t4 and "MARQUE-REPET" in t4 and "MARQUE-DUR" not in t4


# ── the command line ────────────────────────────────────────────────────────

def test_next_hint_gives_the_exact_next_command_or_says_it_is_done():
    assert stages.next_hint(1, "d", None, False) == "python main.py review d --stage 2"
    assert stages.next_hint(2, "d", "a.txt", True) == "python main.py review d --stage 3 --source a.txt --no-api"
    assert stages.next_hint(4, "d", None, False) == "Les quatre étapes sont terminées."


def test_the_review_parser_takes_a_stage_and_refuses_rules_only_with_it(deck, monkeypatch):
    parser = main._build_parser()
    assert parser.parse_args(["review", "d", "--stage", "2"]).stage == 2
    with pytest.raises(SystemExit):
        parser.parse_args(["review", "d", "--stage", "5"])
    monkeypatch.setattr(stages, "_call_with_retry", lambda *a, **k: pytest.fail("no model call expected"))
    with pytest.raises(SystemExit) as e:
        asyncio.run(main.cmd_review(parser.parse_args(["review", str(deck), "--stage", "1", "--rules-only"])))
    assert e.value.code == 2


def test_stage_two_without_stage_one_exits_2_and_names_the_missing_file(deck, capsys):
    args = main._build_parser().parse_args(["review", str(deck), "--stage", "2"])
    with pytest.raises(SystemExit) as e:
        asyncio.run(main.cmd_review(args))
    assert e.value.code == 2 and "1_plan.md" in capsys.readouterr().err


def test_a_stage_prints_its_count_and_the_next_command(deck, slide_text, monkeypatch, capsys):
    _fake(monkeypatch, slide_text)
    asyncio.run(main.cmd_review(main._build_parser().parse_args(["review", str(deck), "--stage", "1"])))
    out = capsys.readouterr().out
    assert "1 constat(s) écrit(s)" in out and f"python main.py review {deck} --stage 2" in out


def test_a_review_without_stage_is_still_the_flat_report(deck, monkeypatch):
    from tests.test_deck_critic import Fake
    monkeypatch.setattr(critic, "_call_with_retry", Fake())
    asyncio.run(main.cmd_review(main._build_parser().parse_args(["review", str(deck)])))
    assert (deck / "review.md").exists() and not (deck / "review").exists()
