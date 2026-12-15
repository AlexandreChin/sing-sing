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
from tools.deck_review_stages import (MAX_FINDINGS, STAGES, Plan, SlideRole, StageError, StageFinding, build_message,
                                      earlier_context, filename, quote_errors, render, run_stage, select, target_errors)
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


def test_a_passage_finding_renders_its_heading_pourquoi_and_suggestion():
    f = StageFinding(slides=[3, 4], criterion="relevance", severity="problem", quote="q", why="p", piste="r")
    text = render(STAGES[3], "Deck", [f])
    for part in ("## 3.1 — slides 3 → 4 · à corriger (Pertinence)", "Pourquoi : p", "Suggestion : r",
                 "Gardez, supprimez ou réécrivez chaque suggestion"):
        assert part in text, part
    assert "Piste" not in text


def test_the_heading_names_one_slide_non_consecutive_slides_or_the_deck():
    for slides, where in (([6], "— slide 6 ·"), ([3, 5], "— slides 3, 5 ·"), ([], "— deck ·")):
        assert where in render(STAGES[3], "D", [_f(slides=slides, criterion="relevance", quote="q")])


def test_a_passage_finding_renders_the_quote_first():
    text = render(STAGES[3], "D", [_f(slides=[6], criterion="relevance", quote="la citation")])
    assert text.index("« la citation »") < text.index("Pourquoi :")


PLAN = Plan(promesse="La promesse.", fil="Le fil.", arrivee="L'arrivée.")


def _p(target, **kw):
    return StageFinding(target=target, proposal="Nouvelle ligne.", why="parce que", **kw)


def test_stage_one_is_the_goal_with_a_suggestion_under_each_element_that_needs_one():
    text = render(STAGES[1], "D", [_p("fil")], plan=PLAN)
    assert "étape 1 · Objectif" in text
    assert text.index("## Promesse") < text.index("## Fil") < text.index("## Arrivée")
    assert "Rôle de chaque slide" not in text and "###" not in text                # the slides are stage 2's
    assert "La promesse.\n" in text and "Actuel : La promesse." not in text      # no problem: plain text
    fil = text[text.index("## Fil"):text.index("## Arrivée")]
    assert "Actuel : Le fil." in fil and "Suggestion : Nouvelle ligne." in fil and "Pourquoi : parce que" in fil
    assert "Constat" not in text and "Piste" not in text and "Proposé" not in text


def test_a_stage_one_finding_names_one_of_the_three_elements_once_and_proposes_a_line():
    assert target_errors([_p("promesse"), _p("fil"), _p("arrivee")], [1, 2], 1) == []
    assert any("must be one of" in e for e in target_errors([_p("slide:2")], [1, 2], 1))
    assert any("already taken" in e for e in target_errors([_p("fil"), _p("fil")], [1, 2], 1))
    assert any("needs a proposal" in e for e in target_errors([StageFinding(target="fil", why="w")], [1, 2], 1))


ROLES = [SlideRole(n=1, title="Accroche", text="Pose la question."),
         SlideRole(n=2, title="Résumé", text="Résume l'article."),
         SlideRole(n=3, title="Choix", text="Conclut.")]


def test_stage_two_shows_the_story_then_every_slide_with_its_role():
    text = render(STAGES[2], "D", [_p("slide:2"), _p("after:3")], story="Les titres racontent un choix.", slides=ROLES)
    assert "étape 2 · Enchaînement" in text
    assert text.index("## Histoire racontée par les titres") < text.index("Les titres racontent un choix.") < text.index("## Slide par slide")
    assert "### 1. Accroche\n\nActuel : Pose la question.\n" in text                  # every slide: number, title, role
    assert "### 2. Résumé\n\nActuel : Résume l'article.\nSuggestion : Nouvelle ligne.\nPourquoi : parce que" in text
    assert text.index("### 3. Choix") < text.index("### Nouvelle slide après la slide 3 (Choix)")
    assert "Reprend" not in text and "Laisse" not in text and "Piste" not in text


def test_stage_two_reads_every_slide_and_targets_a_slide_or_an_addition():
    assert stages.slide_errors(ROLES, [1, 2, 3]) == [] and stages.slide_errors(ROLES, [1, 2, 3, 4])
    assert target_errors([_p("slide:2"), _p("after:3")], [1, 2, 3], 2) == []
    assert any("must be one of" in e for e in target_errors([_p("fil")], [1, 2, 3], 2))
    assert any("must be one of" in e for e in target_errors([_p("after:9")], [1, 2, 3], 2))


def test_an_empty_stage_says_so():
    assert "Aucun constat" in render(STAGES[3], "D", [])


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
    assert "Naturel" in _prompt(4) and "Langue" in _prompt(4) and "Exactitude" not in _prompt(4)
    assert "promesse" in _prompt(1) and "arrivee" in _prompt(1) and "proposal" in _prompt(1)
    assert "jamais « ou »" in _prompt(1) and "jamais « ou »" in _prompt(2)
    assert "titres et sous-titres" in _prompt(2) and "trieuse de diapositives" in _prompt(2)


def test_the_cap_is_filled_from_the_constant_not_typed_in_the_prompt():
    msg = build_message(STAGES[2], _views(), None, "")
    assert str(MAX_FINDINGS) in msg and "{{max_findings}}" not in msg


def test_earlier_files_reach_the_prompt_as_the_author_left_them(tmp_path):
    (tmp_path / "1_goal.md").write_text("## 1.1 — slide 2\nPiste : ma version\n", encoding="utf-8")
    ctx = earlier_context(tmp_path, 2)
    assert "ma version" in ctx and "FICHIER 1_goal.md" in ctx and "texte du constat supprimé" not in ctx


def test_stage_one_has_no_context_and_a_missing_previous_file_is_refused(tmp_path):
    assert earlier_context(tmp_path, 1) == ""
    with pytest.raises(StageError, match="1_goal.md"):
        earlier_context(tmp_path, 2)


def test_an_emptied_earlier_file_is_still_context(tmp_path):
    (tmp_path / "1_goal.md").write_text("\n", encoding="utf-8")
    assert "FICHIER 1_goal.md" in earlier_context(tmp_path, 2)


def test_a_polish_message_holds_only_the_slide_it_reads():
    v = _views()
    one = build_message(STAGES[4], v, None, "", v[0])
    assert "Titre 1" in one and "Titre 2" not in one.split("SLIDE 1", 1)[1]


def test_a_content_message_adds_the_neighbours_and_the_figures_of_the_deck():
    v = [SlideView(n, f"0{n}.html", "", [Element("title", f"Titre {n}", 60, 700, 10),
                                         Element("text", f"{40 * n} milliards en 2027", 30, 400, 90)], []) for n in (1, 2, 3)]
    two = build_message(STAGES[3], v, None, "", v[1])
    assert "SLIDE PRÉCÉDENTE" in two and "SLIDE SUIVANTE" in two and "Titre 1" in two and "Titre 3" in two
    assert "CHIFFRES DU CARROUSEL" in two and "« 80 milliards » : slide 2" in two and "« 2027 » : slides 1, 2, 3" in two
    first = build_message(STAGES[3], v, None, "", v[0])
    assert "SLIDE PRÉCÉDENTE" not in first and "SLIDE SUIVANTE" in first


def test_figures_skip_card_numbers_and_list_each_figure_with_its_slides():
    v = [SlideView(1, "a", "", [Element("label", "01", 20, 400, 0), Element("text", "9 % de plus, 1 200 € en 2027, 3,5 points", 30, 400, 9)], []),
         SlideView(2, "b", "", [Element("text", "Encore 9 % et 2027.", 30, 400, 9)], [])]
    table = stages.figures_table(v)
    assert "« 9 % » : slides 1, 2" in table and "« 1 200 € » : slide 1" in table and "« 3,5 points » : slide 1" in table
    assert "« 01 »" not in table and "« 2027 » : slides 1, 2" in table


def test_stage_two_is_given_titles_and_subtitles_only_never_the_body_or_the_source():
    v = [SlideView(1, "01.html", "", [Element("title", "Le titre", 60, 700, 10, 90), Element("text", "Le sous-titre", 30, 400, 100, 130),
                                       Element("text", "Un long corps de texte", 24, 400, 500, 530)], []),
         SlideView(2, "02.html", "Montrer le choix", [Element("title", "Autre titre", 60, 700, 10)], [])]
    msg = build_message(STAGES[2], v, "TEXTE DE LA SOURCE", "")
    assert "1. Le titre — Le sous-titre" in msg and "2. Autre titre" in msg and "But : Montrer le choix" in msg
    assert "Un long corps de texte" not in msg and "TEXTE DE LA SOURCE" not in msg and "MÉDIA SOURCE" not in msg


def test_each_slide_keeps_its_own_findings_and_the_last_slides_are_not_crowded_out():
    mk = lambda n, sev: _f(sev, slides=[n], quote=f"q{n}{sev}")
    model = [mk(1, "problem")] * 5 + [mk(9, "improvement")]
    out = stages.per_slide(model, [], list(range(1, 10)), 3)
    assert [f.slides[0] for f in out] == [1, 1, 1, 9] and STAGES[3].slide_cap == 3 and STAGES[4].slide_cap == 0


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
    def __init__(self, slide_text, structure_findings=None, bad_quote=False, silent_slides=False, merge_groups=None,
                 gap_findings=False):
        self.labels, self.messages, self.errors = [], {}, []
        self.gap_findings = gap_findings
        self.merge_groups = merge_groups or []
        self.slide_text, self.structure, self.bad, self.silent = slide_text, structure_findings, bad_quote, silent_slides

    def __call__(self, message, schema, validator, no_api=False, label="", system=None):
        self.labels.append(label)
        self.messages[label] = message
        if label == "stage1":
            data = {"plan": {"promesse": f"Promesse : « {self.slide_text[1]} » (titre de la slide 1)", "fil": "f",
                             "arrivee": f"« {self.slide_text[8]} » (titre de la slide 8) : arrive là"},
                    "findings": [{"target": "fil", "proposal": "Fil revu", "criterion": "flow",
                                  "severity": "problem", "why": "w"}]}
        elif label == "stage2":
            data = {"story": "Une histoire.", "slides": [{"n": i, "title": f"T{i}", "text": "r"} for i in range(1, 10)],
                    "findings": self.structure if self.structure is not None else
                    [{"target": "slide:4", "proposal": "p", "criterion": "flow", "severity": "problem", "why": "w"}]}
        elif label == "stage3 merge":
            data = {"groups": self.merge_groups}
        elif label.startswith("cold read slide"):
            n = int(label.split()[-1])
            data = {"understood": f"Compris {n}", "gaps": [{"quote": self.slide_text[n], "kind": "phrase",
                                                            "severity": "bloquant" if n % 2 else "mineur", "why": "devine"}]}
        else:
            n = int(label.split()[-1])
            quote = "Texte introuvable" if self.bad else self.slide_text[n]
            found = [] if self.silent else [{"slides": [n], "criterion": "relevance", "severity": "improvement",
                                             "quote": quote, "why": "w", "piste": "r"}]
            if self.gap_findings and label.startswith("stage3") and "1. [" in message:
                found.append({"gap": 1, "quote": self.slide_text[n], "why": "g", "piste": "correction du écart"})
            data = {"findings": found}
        self.errors += validator(data)
        return data


def _fake(monkeypatch, slide_text, **kw):
    from tools import deck_cold_read as cold
    fake = FakeStageCall(slide_text, **kw)
    monkeypatch.setattr(stages, "_call_with_retry", fake)
    monkeypatch.setattr(cold, "_call_with_retry", fake)     # stage 3 makes the cold read first
    return fake


def test_stage_one_writes_the_plan_and_its_findings_in_the_review_folder(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    assert not (deck / "review").exists()
    res = run_stage(deck, 1)
    text = (deck / "review" / "1_goal.md").read_text(encoding="utf-8")
    assert res.path == deck / "review" / "1_goal.md" and "## Promesse" in text and "Promesse : «" in text
    assert res.count == text.count("Suggestion :") == 1 and fake.labels == ["stage1"] and not fake.errors


def test_stage_two_is_refused_without_stage_one_and_calls_no_model(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    with pytest.raises(StageError, match="1_goal.md"):
        run_stage(deck, 2)
    assert fake.labels == []


def test_stage_two_receives_the_edited_stage_one_file(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    f = deck / "review" / "1_goal.md"
    f.write_text(f.read_text(encoding="utf-8") + "\nPiste : ma version\n", encoding="utf-8")
    run_stage(deck, 2)
    assert "ma version" in fake.messages["stage2"]


def test_an_empty_stage_one_file_does_not_stop_stage_two(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    (deck / "review" / "1_goal.md").write_text("", encoding="utf-8")
    assert run_stage(deck, 2).path.exists()


def test_stages_three_and_four_call_the_model_once_per_slide(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    run_stage(deck, 2)
    run_stage(deck, 3)
    assert sorted(l for l in fake.labels if l.startswith("stage3 slide")) == sorted(f"stage3 slide {i}" for i in range(1, 10))
    assert fake.labels.count("stage3 merge") == 1
    assert slide_text[2] not in fake.messages["stage3 slide 1"].split("SLIDE 1", 1)[1]
    assert not fake.errors


def test_stage_three_reads_each_slide_cold_first_and_gives_its_gaps_to_the_content_call(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    run_stage(deck, 2)
    run_stage(deck, 3)
    cold_labels = sorted(l for l in fake.labels if l.startswith("cold read"))
    assert cold_labels == sorted(f"cold read slide {i}" for i in range(1, 9))          # slide 9, the call to action, is not read
    assert "ÉCARTS DE LECTURE À FROID DE CETTE SLIDE" in fake.messages["stage3 slide 3"]
    assert "[bloquant · phrase]" in fake.messages["stage3 slide 3"] and "[mineur · phrase]" in fake.messages["stage3 slide 2"]
    assert "slide fixe du gabarit, non lue à froid" in fake.messages["stage3 slide 9"]
    assert "MÉDIA SOURCE" not in fake.messages["cold read slide 3"] and "PLAN DU CARROUSEL" not in fake.messages["cold read slide 3"]


def test_a_finding_that_corrects_a_gap_takes_its_severity_and_criterion_from_the_gap_and_escapes_the_cap(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text, gap_findings=True)
    run_stage(deck, 1)
    run_stage(deck, 2)
    text = run_stage(deck, 3).path.read_text(encoding="utf-8")
    assert not fake.errors
    problems, optional = text.split("## Améliorations facultatives")
    assert "(Compréhension)" in problems and "(Compréhension)" in optional                  # blocking gaps are problems, minor ones optional
    assert text.count("correction du écart") == 8                                           # one per slide read cold, none for slide 9


def test_gap_errors_refuse_an_unknown_gap_a_wrong_quote_and_clarity_without_a_gap():
    from tools.deck_cold_read import Gap, SlideRead
    read = SlideRead(understood="u", gaps=[Gap(quote="le passage flou", kind="phrase", severity="bloquant", why="w")])
    ok = StageFinding(gap=1, quote="le passage flou", why="w")
    assert stages.gap_errors([ok], read) == []
    assert any("there are 1 gap" in e for e in stages.gap_errors([StageFinding(gap=2, quote="x", why="w")], read))
    assert any("must be the quote of gap 1" in e for e in stages.gap_errors([StageFinding(gap=1, quote="autre chose", why="w")], read))
    assert any("without a `gap`" in e for e in stages.gap_errors([StageFinding(criterion="clarity", why="w")], read))
    assert any("there are 0 gap" in e for e in stages.gap_errors([ok], None))


def test_per_slide_keeps_every_gap_finding_outside_the_cap():
    mk = lambda i: _f("problem", slides=[2], quote=f"q{i}", gap=i)
    other = [_f("problem", slides=[2], quote=f"o{i}") for i in range(5)]
    out = stages.per_slide([mk(1), mk(2), mk(3), mk(4), *other], [], [2], 3)
    assert sum(f.gap is not None for f in out) == 4 and sum(f.gap is None for f in out) == 3


def test_apply_gaps_sets_severity_and_criterion_from_the_gap():
    from tools.deck_cold_read import Gap, SlideRead
    read = SlideRead(understood="u", gaps=[Gap(quote="a", kind="terme", severity="mineur", why="w"),
                                           Gap(quote="b", kind="lien", severity="bloquant", why="w")])
    fs = [StageFinding(gap=1, severity="problem", why="w"), StageFinding(gap=2, severity="improvement", why="w")]
    stages.apply_gaps(fs, read)
    assert [(f.criterion, f.severity) for f in fs] == [("clarity", "improvement"), ("clarity", "problem")]


def test_more_than_seven_findings_are_cut_to_seven(deck, slide_text, monkeypatch):
    many = [{"target": f"slide:{i}", "proposal": "p", "criterion": "flow", "severity": "improvement", "why": "w"}
            for i in range(1, 10)]
    _fake(monkeypatch, slide_text, structure_findings=many)
    run_stage(deck, 1)
    assert run_stage(deck, 2).count == 7


def test_stage_one_holds_at_most_one_finding_per_element_so_three():
    assert STAGES[1].cap == 3 and "au plus 3 constats" in build_message(STAGES[1], _views(), None, "")


def test_zero_findings_writes_a_file_that_says_so(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text, structure_findings=[])
    run_stage(deck, 1)
    res = run_stage(deck, 2)
    text = res.path.read_text(encoding="utf-8")
    assert res.count == 0 and "\nSuggestion :" not in text and "### 9. T9" in text      # stage 2 still shows every slide


def test_a_quote_not_on_the_slide_is_sent_back(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text, bad_quote=True)
    run_stage(deck, 1)
    run_stage(deck, 2)
    run_stage(deck, 3)
    assert any("not on the slide" in e for e in fake.errors)


def test_a_rerun_keeps_one_previous_holding_the_edited_text(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text)
    f, prev = deck / "review" / "1_goal.md", deck / "review" / "1_goal.previous.md"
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
    assert e.value.code == 2 and "1_goal.md" in capsys.readouterr().err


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


# ── the deck must change between stages ─────────────────────────────────────

def test_stage_two_warns_when_the_deck_is_unchanged_and_stage_one_kept_findings(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    res = run_stage(deck, 2)
    assert "n'a pas changé depuis l'étape 1" in res.warning and "1 constat" in res.warning and res.path.exists()


def test_no_warning_when_stage_one_was_emptied_or_the_deck_changed(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    f = deck / "review" / "1_goal.md"
    f.write_text(f.read_text(encoding="utf-8").replace("Suggestion :", "Rien :"), encoding="utf-8")   # all rejected
    assert run_stage(deck, 2).warning == ""
    run_stage(deck, 1)
    state = json.loads((deck / "review" / "deck_state.json").read_text(encoding="utf-8"))
    state["1"] = "another deck"                                                                   # the deck was edited since
    (deck / "review" / "deck_state.json").write_text(json.dumps(state), encoding="utf-8")
    assert run_stage(deck, 2).warning == ""


def test_stage_one_never_warns(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text)
    assert run_stage(deck, 1).warning == "" and run_stage(deck, 1).warning == ""


def test_stage_four_only_polishes_and_stage_three_owns_what_changes_the_information():
    three, four = _prompt(3), _prompt(4)
    assert "Compréhension" in three and "change l'information" in three
    for owned in ("référence pendante", "terme technique sans glose", "ligne trop mince", "ne correspond pas au titre"):
        assert owned in three
    assert "POLIT" in four and "ni ajouter ni retirer" in four
    asked = four.split("Ce que tu examines, et rien d'autre :")[1].split("Tu ne juges ni la pertinence")[0]
    assert all(w not in asked for w in ("glose", "trop mince", "correspond pas au titre", "références pendantes"))
    assert "ne revient pas" in three and "ne revient pas" in four
    assert "ne vois ni le texte des slides" in _prompt(2) and "jamais de fusion" not in _prompt(2)
    for item in ("Liens avec les slides voisines", "Une slide, une idée", "Fiabilité des chiffres", "Élagage"):
        assert item in three


def test_a_stage_four_finding_on_a_passage_stage_three_quotes_is_dropped(deck, slide_text, monkeypatch):
    quoted = slide_text[3]
    (deck / "review").mkdir(parents=True, exist_ok=True)
    (deck / "review" / "3_content.md").write_text(f"## 3.1 — slide 3\n« {quoted} »\nPourquoi : w\nPiste : p\n", encoding="utf-8")
    covered = stages.covered_quotes(STAGES[4], deck / "review")
    assert covered and stages.covered_quotes(STAGES[3], deck / "review") == []
    on = _f(slides=[3], criterion="language", quote=quoted[:40])
    inside = _f(slides=[3], criterion="language", quote=quoted + " et la suite")
    other = _f(slides=[3], criterion="language", quote="une autre phrase de la slide")
    kept, dropped = stages.drop_covered([on, inside, other], covered)
    assert kept == [other] and dropped == 2
    assert stages.drop_covered([_f(slides=[3])], covered) == ([_f(slides=[3])], 0)     # no quote: nothing to compare


def test_every_stage_asks_for_one_suggestion_never_alternatives():
    for n in STAGES:
        assert "jamais « ou »" in _prompt(n), n


# ── stage 3: two sections, improvements capped, duplicates merged ───────────

def _s3(sev, n, **kw):
    return StageFinding(severity=sev, slides=[n], criterion="relevance", quote=f"q{n}{sev[0]}", why="w", piste="r", **kw)


def test_stage_three_shows_a_summary_then_the_problems_then_the_optional_improvements():
    fs = [_s3("improvement", 1), _s3("problem", 1), _s3("problem", 2), _s3("improvement", 3)]
    text = render(STAGES[3], "D", fs, titles={1: "Accroche", 2: "Résumé", 3: "Choix"})
    assert "Par slide : slide 1 (Accroche) : 1 à corriger, 1 à améliorer · slide 2 (Résumé) : 1 à corriger" in text
    assert text.index("## À corriger") < text.index("## Améliorations facultatives")
    problems, tail = text.split("## Améliorations facultatives")
    assert problems.count("### 3.") == 2 and tail.count("### 3.") == 2
    assert "### 3.1 — slide 1 (Accroche) · à corriger" in problems and "### 3.2 — slide 2 (Résumé) · à corriger" in problems
    assert "### 3.3 — slide 1 (Accroche) · à améliorer" in tail                 # numbering runs on, in display order
    assert "supprimez toute la section" in tail


def test_stage_three_without_improvements_has_no_optional_section():
    text = render(STAGES[3], "D", [_s3("problem", 1)])
    assert "## À corriger" in text and "Améliorations facultatives" not in text


def test_the_headings_of_stage_three_are_counted_as_kept_findings(tmp_path):
    (tmp_path / "3_content.md").write_text(render(STAGES[3], "D", [_s3("problem", 1), _s3("improvement", 2)]), encoding="utf-8")
    assert stages.kept_findings(STAGES[3], tmp_path) == 2


def test_a_slide_keeps_up_to_three_problems_and_only_one_improvement():
    model = [_s3("problem", 1)] * 2 + [_s3("improvement", 1)] * 3 + [_s3("improvement", 2)] * 2
    out = stages.per_slide(model, [], [1, 2], 3)
    assert [(f.slides[0], f.severity) for f in out] == [(1, "problem"), (1, "problem"), (1, "improvement"), (2, "improvement")]
    three = [_s3("problem", 1)] * 4 + [_s3("improvement", 1)]
    assert [f.severity for f in stages.per_slide(three, [], [1], 3)] == ["problem"] * 3          # the cap is never exceeded


def test_duplicates_are_merged_by_the_code_and_the_other_slide_is_named(monkeypatch):
    fs = [_s3("problem", 2), _s3("problem", 5), _s3("problem", 6)]
    seen = {}

    def fake(message, schema, validator, no_api=False, label="", system=None):
        seen["message"] = message
        data = {"groups": [{"keep": 1, "drop": [2]}]}
        assert validator(data) == []
        return data

    monkeypatch.setattr(stages, "_call_with_retry", fake)
    kept, merged = stages.merge_duplicates(fs, {2: "Résumé", 5: "Solution", 6: "Objections"}, False)
    assert merged == 1 and [f.slides[0] for f in kept] == [2, 6]
    assert "Le même point est relevé sur la slide 5 (Solution)" in kept[0].why and "q5p" in kept[0].why
    assert "1. slide 2 (Résumé)" in seen["message"] and "Suggestion : r" in seen["message"]


def test_a_merge_group_must_use_known_distinct_numbers_once():
    ok = stages.MergeOutput(groups=[stages.MergeGroup(keep=1, drop=[2])])
    assert stages.merge_errors(ok, 3) == []
    for bad in ([stages.MergeGroup(keep=1, drop=[9])], [stages.MergeGroup(keep=1, drop=[1])],
                [stages.MergeGroup(keep=1, drop=[])], [stages.MergeGroup(keep=1, drop=[2]), stages.MergeGroup(keep=2, drop=[3])]):
        assert stages.merge_errors(stages.MergeOutput(groups=bad), 3)


def test_a_failed_merge_call_keeps_every_finding_and_says_so(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    run_stage(deck, 1)
    run_stage(deck, 2)
    real = fake.__call__

    def boom(message, schema, validator, no_api=False, label="", system=None):
        if label == "stage3 merge":
            raise RuntimeError("down")
        return real(message, schema, validator, no_api=no_api, label=label, system=system)

    monkeypatch.setattr(stages, "_call_with_retry", boom)
    res = run_stage(deck, 3)
    assert res.merged == 0 and "fusion des doublons non faite" in res.warning and res.count == 9


def test_a_merge_pass_removes_what_it_groups_in_a_real_run(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text, merge_groups=[{"keep": 1, "drop": [2]}])
    run_stage(deck, 1)
    run_stage(deck, 2)
    res = run_stage(deck, 3)
    assert res.merged == 1 and res.count == 8


def test_stage_three_asks_for_no_quota_and_one_improvement_at_most():
    three = _prompt(3)
    assert "au plus UN constat `improvement`" in three and "n'est pas un objectif" in three
    assert (PROMPTS / "stage3_merge.md").exists() and "LA MÊME" in (PROMPTS / "stage3_merge.md").read_text(encoding="utf-8")


def test_a_long_title_is_shortened_in_headings():
    assert stages._short("Court") == "Court"
    long = "La dette doit être un instrument au service de nos objectifs collectifs"
    assert len(stages._short(long)) == 40 and stages._short(long).endswith("…")


def test_the_promise_and_the_arrival_must_quote_a_line_of_the_deck():
    texts = {1: "Déficit, dette, investir : à vous de trancher.", 8: "Dette pour investir ou dette plafonnée ?"}
    ok = Plan(promesse="« Déficit, dette, investir : à vous de trancher. » (sous-titre de la slide 1)", fil="f",
              arrivee="« Dette pour investir ou dette plafonnée ? » (titre de la slide 8) : sur un choix")
    assert stages.goal_errors(ok, texts) == []
    bad = Plan(promesse="Le lecteur doit trancher.", fil="f", arrivee="« Une ligne qui n'existe pas » (slide 8)")
    assert len(stages.goal_errors(bad, texts)) == 2


def test_stage_one_says_it_sets_the_target_and_stage_two_checks_the_goal_on_the_slides():
    assert "elle ne modifie pas le carrousel" in render(STAGES[1], "D", [], plan=PLAN)
    one, two = _prompt(1), _prompt(2)
    assert "recopiée mot pour mot entre « »" in one and "prêt à être collé" in one
    for check in ("porte-t-elle la promesse arrêtée", "portent-ils le fil", "arrive-t-elle là où l'objectif le dit"):
        assert check in two
