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
    assert "stage 1 · Goal" in text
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
    assert "stage 2 · Flow" in text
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
    for n in (1, 2, 3, 5):                                  # the clarity reader keeps every gap: no cap to ask for
        assert "{{max_findings}}" in _prompt(n)
    assert "{{max_findings}}" not in _prompt(4)
    assert "Internal consistency" in _prompt(3) and "Accuracy" in _prompt(3) and "Naturalness" not in _prompt(3)
    assert "Naturalness" in _prompt(5) and "Language" in _prompt(5) and "Accuracy" not in _prompt(5)
    assert "promesse" in _prompt(1) and "arrivee" in _prompt(1) and "proposal" in _prompt(1)
    assert "never « or »" in _prompt(1) and "never « or »" in _prompt(2)
    assert "titles and subtitles" in _prompt(2) and "slide-sorter" in _prompt(2)


def test_the_cap_is_filled_from_the_constant_not_typed_in_the_prompt():
    msg = build_message(STAGES[2], _views(), None, "")
    assert str(MAX_FINDINGS) in msg and "{{max_findings}}" not in msg


def test_earlier_files_reach_the_prompt_as_the_author_left_them(tmp_path):
    (tmp_path / "1_goal.md").write_text("## 1.1 — slide 2\nPiste : ma version\n", encoding="utf-8")
    ctx = earlier_context(tmp_path, 2)
    assert "ma version" in ctx and "FILE 1_goal.md" in ctx and "texte du constat supprimé" not in ctx


def test_stage_one_has_no_context_and_a_missing_previous_file_is_refused(tmp_path):
    assert earlier_context(tmp_path, 1) == ""
    with pytest.raises(StageError, match="1_goal.md"):
        earlier_context(tmp_path, 2)


def test_an_emptied_earlier_file_is_still_context(tmp_path):
    (tmp_path / "1_goal.md").write_text("\n", encoding="utf-8")
    assert "FILE 1_goal.md" in earlier_context(tmp_path, 2)


def test_a_polish_message_holds_only_the_slide_it_reads():
    v = _views()
    one = build_message(STAGES[5], v, None, "", v[0])
    assert "Titre 1" in one and "Titre 2" not in one.split("SLIDE 1", 1)[1]


def test_a_content_message_adds_the_neighbours_and_the_figures_of_the_deck():
    v = [SlideView(n, f"0{n}.html", "", [Element("title", f"Titre {n}", 60, 700, 10),
                                         Element("text", f"{40 * n} milliards en 2027", 30, 400, 90)], []) for n in (1, 2, 3)]
    two = build_message(STAGES[3], v, None, "", v[1])
    assert "PREVIOUS SLIDE" in two and "NEXT SLIDE" in two and "Titre 1" in two and "Titre 3" in two
    assert "CAROUSEL FIGURES" in two and "« 80 milliards » : slide 2" in two and "« 2027 » : slides 1, 2, 3" in two
    first = build_message(STAGES[3], v, None, "", v[0])
    assert "PREVIOUS SLIDE" not in first and "NEXT SLIDE" in first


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
    assert "1. Le titre — Le sous-titre" in msg and "2. Autre titre" in msg and "Purpose: Montrer le choix" in msg
    assert "Un long corps de texte" not in msg and "TEXTE DE LA SOURCE" not in msg and "SOURCE MEDIA" not in msg


def test_each_slide_keeps_its_own_findings_and_the_last_slides_are_not_crowded_out():
    mk = lambda n, sev: _f(sev, slides=[n], quote=f"q{n}{sev}")
    model = [mk(1, "problem")] * 5 + [mk(9, "improvement")]
    out = stages.per_slide(model, [], list(range(1, 10)), 3)
    assert [f.slides[0] for f in out] == [1, 1, 1, 9] and STAGES[3].slide_cap == 3 and STAGES[5].slide_cap == 0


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
                 clarity_gaps=None):
        self.labels, self.messages, self.errors = [], {}, []
        self.clarity_gaps = clarity_gaps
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
        elif label.startswith("stage4 slide"):
            n = int(label.split()[-1])
            gaps = (self.clarity_gaps(n, self.slide_text[n]) if self.clarity_gaps else
                    [{"quote": self.slide_text[n], "kind": "phrase", "severity": "bloquant" if n % 2 else "mineur",
                      "why": "devine", "fix": "replace", "suggestion": "Redit la ligne."}])
            data = {"understood": f"Compris {n}", "gaps": gaps}
        else:
            n = int(label.split()[-1])
            quote = "Texte introuvable" if self.bad else self.slide_text[n]
            found = [] if self.silent else [{"slides": [n], "criterion": "relevance", "severity": "improvement",
                                             "quote": quote, "why": "w", "piste": "r"}]
            data = {"findings": found}
        self.errors += validator(data)
        return data


def _fake(monkeypatch, slide_text, **kw):
    from tools import deck_cold_read as cold
    fake = FakeStageCall(slide_text, **kw)
    monkeypatch.setattr(stages, "_call_with_retry", fake)
    monkeypatch.setattr(cold, "_call_with_retry", fake)     # stage 4 is the cold reader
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


def _through(deck, n):
    """Run stages 1 … n, applying nothing between them."""
    for k in range(1, n + 1):
        res = run_stage(deck, k)
    return res


def test_stage_three_calls_the_model_once_per_slide_then_merges_and_never_reads_cold(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    _through(deck, 3)
    assert sorted(l for l in fake.labels if l.startswith("stage3 slide")) == sorted(f"stage3 slide {i}" for i in range(1, 10))
    assert fake.labels.count("stage3 merge") == 1 and not any(l.startswith(("cold", "stage4")) for l in fake.labels)
    assert slide_text[2] not in fake.messages["stage3 slide 1"].split("SLIDE 1", 1)[1]
    assert "COLD" not in fake.messages["stage3 slide 3"].upper() and not fake.errors


def test_stage_four_reads_each_slide_with_only_the_slides_before_it_and_nothing_else(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    _through(deck, 4)
    labels = sorted(l for l in fake.labels if l.startswith("stage4"))
    assert labels == sorted(f"stage4 slide {i}" for i in range(1, 9))                   # slide 9, the call to action, is not read
    msg = fake.messages["stage4 slide 3"]
    read, current = msg.split("SLIDES ALREADY READ:")[1].split("SLIDE TO READ:")
    assert "SLIDE 1" in read and "SLIDE 2" in read and "SLIDE 3" not in read and current.strip().startswith("SLIDE 3")
    assert "SLIDE 4" not in msg
    for leak in ("CAROUSEL OUTLINE", "SOURCE MEDIA", "FILE 3_content.md", "WHAT THE AUTHOR HAS DECIDED", "figures", ".html"):
        assert leak not in msg, leak
    assert not fake.errors


def test_stage_four_is_refused_without_the_content_file_and_calls_no_model(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    with pytest.raises(StageError, match="3_content.md"):
        run_stage(deck, 4)
    assert fake.labels == []


def test_stage_four_writes_clarity_findings_with_a_suggestion_and_keeps_every_gap(deck, slide_text, monkeypatch):
    many = lambda n, text: [{"quote": text, "kind": "phrase", "severity": "bloquant", "why": f"g{i}", "fix": "replace",   # noqa: E731
                             "suggestion": "Redit " + "abcde"[i] + "."} for i in range(5)] if n == 2 else []
    _fake(monkeypatch, slide_text, clarity_gaps=many)
    res = _through(deck, 4)
    text = res.path.read_text(encoding="utf-8")
    assert res.path.name == "4_clarity.md" and res.count == 5                              # outside any cap of 3 per slide
    assert "# Review — stage 4 · Clarity" in text and "### 4.1 — slide 2" in text and "· à corriger (Clarity)" in text
    assert text.count("Suggestion : Redit") == 5 and "## À corriger" in text


def test_a_blocking_gap_is_a_problem_and_a_minor_one_an_optional_improvement(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text)
    text = _through(deck, 4).path.read_text(encoding="utf-8")
    problems, optional = text.split("## Améliorations facultatives")
    assert "slide 1" in problems and "slide 2" in optional and "slide 9" not in text         # odd slides blocking, even minor


def test_a_replacement_that_adds_a_number_or_a_name_is_sent_back_but_a_supply_note_is_not(deck, slide_text, monkeypatch):
    def gaps(n, text):
        if n != 1:
            return []
        return [{"quote": text, "kind": "terme", "severity": "bloquant", "why": "w", "fix": "replace",
                 "suggestion": "Le chiffre de 42 % selon Eurostat."},
                {"quote": text, "kind": "terme", "severity": "mineur", "why": "w", "fix": "supply",
                 "suggestion": "Dire ce que désigne le terme : le chiffre est dans l'article."}]
    fake = _fake(monkeypatch, slide_text, clarity_gaps=gaps)
    _through(deck, 4)
    assert len(fake.errors) == 1 and "42" in fake.errors[0] and "Eurostat" in fake.errors[0] and "supply" in fake.errors[0]


def test_new_facts_finds_a_number_or_a_proper_name_absent_from_the_slide():
    from tools.deck_cold_read import new_facts
    slide = "La dette atteint 3,5 points du PIB selon l'OCDE."
    assert new_facts("Dire que la dette atteint 3,5 points du PIB, selon l'OCDE.", slide) == []
    assert new_facts("Dire que la dette monte de 12 %.", slide) == ["12"]
    assert new_facts("Citer le rapport de Eurostat sur la dette.", slide) == ["Eurostat"]
    assert new_facts("Un jury regarde d'où le candidat est parti.", slide) == []         # a capital at the start is no name


def test_stage_five_does_not_see_the_source_and_leaves_what_stages_three_and_four_quote(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    _through(deck, 5)
    assert "SOURCE MEDIA" not in fake.messages["stage5 slide 3"] and ARTICLE[200:300] not in fake.messages["stage5 slide 3"]
    assert "FILE 4_clarity.md" in fake.messages["stage5 slide 3"] and "FILE 3_content.md" in fake.messages["stage5 slide 3"]


def test_more_than_seven_findings_are_cut_to_seven(deck, slide_text, monkeypatch):
    many = [{"target": f"slide:{i}", "proposal": "p", "criterion": "flow", "severity": "improvement", "why": "w"}
            for i in range(1, 10)]
    _fake(monkeypatch, slide_text, structure_findings=many)
    run_stage(deck, 1)
    assert run_stage(deck, 2).count == 7


def test_stage_one_holds_at_most_one_finding_per_element_so_three():
    assert STAGES[1].cap == 3 and "at most 3 findings" in build_message(STAGES[1], _views(), None, "")


def test_zero_findings_writes_a_file_that_says_so(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text, structure_findings=[])
    run_stage(deck, 1)
    res = run_stage(deck, 2)
    text = res.path.read_text(encoding="utf-8")
    assert res.count == 0 and "\nSuggestion :" not in text and "### 9. T9" in text      # stage 2 still shows every slide


def test_a_quote_not_on_the_slide_is_sent_back(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text, bad_quote=True)
    _through(deck, 3)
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


def test_stage_three_adds_the_hard_rule_findings_and_stage_five_the_advisory_ones(deck, slide_text, monkeypatch):
    _fake(monkeypatch, slide_text, silent_slides=True)
    marked = lambda c, m: [critic.Finding(slide=2, criterion=c, severity="problem", why=m, quote="", suggestion="")]   # noqa: E731
    monkeypatch.setattr(stages, "hard_rule_findings", lambda v, s: marked("accuracy", "MARQUE-DUR") + marked("non_repetition", "MARQUE-REPET"))
    monkeypatch.setattr(stages, "advisory_findings", lambda v: marked("voice", "MARQUE-VOIX"))
    t3 = _through(deck, 3).path.read_text(encoding="utf-8")
    t4 = run_stage(deck, 4).path.read_text(encoding="utf-8")
    t5 = run_stage(deck, 5).path.read_text(encoding="utf-8")
    assert "MARQUE-DUR" in t3 and "MARQUE-VOIX" not in t3 and "MARQUE-REPET" not in t3
    assert "MARQUE-DUR" not in t4 and "MARQUE-VOIX" not in t4
    assert "MARQUE-VOIX" in t5 and "MARQUE-REPET" in t5 and "MARQUE-DUR" not in t5


# ── the command line ────────────────────────────────────────────────────────

def test_next_hint_gives_the_exact_next_command_or_says_it_is_done():
    assert stages.next_hint(1, "d", None, False) == "python main.py review d --stage 2"
    assert stages.next_hint(2, "d", "a.txt", True) == "python main.py review d --stage 3 --source a.txt --no-api"
    assert stages.next_hint(4, "d", None, False) == "python main.py review d --stage 5"
    assert stages.next_hint(5, "d", None, False) == "All five stages are done."


def test_the_review_parser_takes_a_stage_and_refuses_rules_only_with_it(deck, monkeypatch):
    parser = main._build_parser()
    assert parser.parse_args(["review", "d", "--stage", "2"]).stage == 2
    assert parser.parse_args(["review", "d", "--stage", "5"]).stage == 5
    with pytest.raises(SystemExit):
        parser.parse_args(["review", "d", "--stage", "6"])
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


def test_stage_five_only_polishes_stage_three_owns_the_content_and_stage_four_the_clarity():
    three, four, five = _prompt(3), _prompt(4), _prompt(5)
    assert "changes the information" in three and "stage 4 (Clarity)" in three
    assert "Comprehension" not in three and "cold" not in three.lower()
    assert "dangling reference" in three                                    # named, as the stage 4 test, not a check of this stage
    assert "POLISHES" in five and "can neither add nor remove a fact" in five
    asked = five.split("What you examine, and nothing else:")[1].split("You do not judge relevance")[0]
    assert all(w not in asked for w in ("gloss", "too thin", "does not match the title", "dangling"))
    assert "does not come back" in three and "does not come back" in five
    assert "reads only the titles" not in _prompt(2) and "You see neither the slides' body text" in _prompt(2)
    for item in ("Links with the neighbouring slides", "One slide, one idea", "Reliability of figures", "Pruning"):
        assert item in three
    assert "first-time reader" in four and "`replace`" in four and "`supply`" in four and "no number and no proper name" in four


def test_a_stage_five_finding_on_a_passage_stages_three_or_four_quote_is_dropped(deck, slide_text, monkeypatch):
    quoted = slide_text[3]
    (deck / "review").mkdir(parents=True, exist_ok=True)
    (deck / "review" / "3_content.md").write_text(f"## 3.1 — slide 3\n« {quoted} »\nPourquoi : w\nPiste : p\n", encoding="utf-8")
    (deck / "review" / "4_clarity.md").write_text("## 4.1 — slide 4\n« la phrase du lecteur à froid »\nPourquoi : w\n", encoding="utf-8")
    covered = stages.covered_quotes(STAGES[5], deck / "review")
    assert len(covered) == 2 and stages.covered_quotes(STAGES[3], deck / "review") == []
    assert stages.covered_quotes(STAGES[4], deck / "review") == []
    on = _f(slides=[3], criterion="language", quote=quoted[:40])
    inside = _f(slides=[3], criterion="language", quote=quoted + " et la suite")
    cold = _f(slides=[4], criterion="language", quote="la phrase du lecteur à froid")
    other = _f(slides=[3], criterion="language", quote="une autre phrase de la slide")
    kept, dropped = stages.drop_covered([on, inside, cold, other], covered)
    assert kept == [other] and dropped == 3
    assert stages.drop_covered([_f(slides=[3])], covered) == ([_f(slides=[3])], 0)     # no quote: nothing to compare


def test_every_stage_asks_for_one_suggestion_never_alternatives():
    for n in STAGES:
        assert "never « or »" in _prompt(n), n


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
    assert "at most ONE `improvement`" in three and "not a target" in three
    assert (PROMPTS / "stage3_merge.md").exists() and "THE SAME" in (PROMPTS / "stage3_merge.md").read_text(encoding="utf-8")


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
    assert "copied word for word between « »" in one and "ready to paste" in one
    for check in ("does the hook slide carry the promise", "do the titles carry the thread", "arrive where the goal says it does"):
        assert check in two


# ── a deck with a plan.md starts at stage 3 ─────────────────────────────────

@pytest.fixture
def with_plan(deck):
    path = deck / "plan.md"
    path.write_text("# Plan\n\nPromesse : trancher.\nQuestion finale : dette pour investir ou plafonnée ?\n", encoding="utf-8")
    yield path
    path.unlink()


def test_stages_one_and_two_are_refused_when_the_deck_has_a_plan(deck, with_plan, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    for n in (1, 2):
        with pytest.raises(StageError, match="starts at stage 3"):
            run_stage(deck, n)
    assert fake.labels == []


def test_stage_three_reads_the_plan_in_place_of_the_files_of_stages_one_and_two(deck, with_plan, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    res = run_stage(deck, 3)
    msg = fake.messages["stage3 slide 3"]
    assert res.path.name == "3_content.md" and "PLAN (plan.md" in msg and "Question finale" in msg
    assert "FILE 1_goal.md" not in msg and "FILE 2_flow.md" not in msg and not fake.errors
    assert res.warning == ""                                       # no earlier stage file to compare the deck with


def test_without_a_plan_stage_three_still_needs_stage_two(deck, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    with pytest.raises(StageError, match="2_flow.md"):
        run_stage(deck, 3)
    assert fake.labels == []


def test_the_later_stages_follow_a_plan_deck_as_usual(deck, with_plan, slide_text, monkeypatch):
    fake = _fake(monkeypatch, slide_text)
    run_stage(deck, 3)
    run_stage(deck, 4)
    run_stage(deck, 5)
    assert "FILE 3_content.md" in fake.messages["stage5 slide 3"] and "PLAN (plan.md" not in fake.messages["stage5 slide 3"]
    assert "PLAN (plan.md" not in fake.messages["stage4 slide 3"]            # the cold reader never sees the plan
