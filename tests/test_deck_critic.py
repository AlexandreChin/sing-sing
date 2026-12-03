"""The deck reviewer: the Markdown manifest, the slide view read from rendered HTML, the checks that need no model, and
the model passes with the call faked (a finding whose quote is not on the slide is sent back; the report has its parts)."""
import json
import shutil
from pathlib import Path

import pytest

from extractors.cadrage import extract
from models.cadrage_presentation import CadragePresentation
from renderer.instagram_carousel import cadrage as renderer
from tests._carousel_steps_fixtures import full
from tools import deck_critic as critic
from tools import deck_manifest as mf
from tools.deck_view import Element, SlideView, view_deck

DECK = json.loads(Path("tests/fixtures/cadrage_v2_deck.json").read_text(encoding="utf-8"))
ARTICLE = Path("samples/articles/imf_requilibrer_ia/article.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def deck_dir(tmp_path_factory):
    root = tmp_path_factory.mktemp("deck") / "article" / "cadrage_logique"
    renderer.generate_html(extract(full(), CadragePresentation.model_validate(DECK)), root / "html")
    (root.parent.parent / "article.txt").write_text(ARTICLE, encoding="utf-8")
    return root


# ── manifest ────────────────────────────────────────────────────────────────

def test_a_folder_gets_a_default_manifest_with_its_source(deck_dir):
    m = mf.load(deck_dir)
    assert [s.path.name for s in m.slides][:3] == ["01_hook.html", "02_resume.html", "03_logique.html"] and len(m.slides) == 9
    assert m.source == (deck_dir.parent.parent / "article.txt").resolve()


def test_the_manifest_is_markdown_with_purposes_and_notes(tmp_path):
    (tmp_path / "a.html").write_text("<p>x</p>")
    (tmp_path / "b.html").write_text("<p>y</p>")
    (tmp_path / "src.txt").write_text("source")
    md = ("# Deck: Mixed\n\nsource: src.txt\nlanguage: fr\n\n## 1. a.html\npurpose: Open the deck.\n\n"
          "## 2. `b.html`\nwritten for another deck\n")
    m = mf.parse(md, tmp_path)
    assert m.title == "Mixed" and m.source.name == "src.txt"
    assert [(s.n, s.path.name, s.purpose) for s in m.slides] == [(1, "a.html", "Open the deck."), (2, "b.html", "")]
    assert m.slides[1].notes == ["written for another deck"]


def test_a_missing_slide_or_source_is_named(tmp_path):
    with pytest.raises(mf.ManifestError, match="nope.html"):
        mf.parse("# Deck: x\n\n## 1. nope.html\n", tmp_path)
    with pytest.raises(mf.ManifestError, match="no slide"):
        mf.parse("# Deck: x\n", tmp_path)
    (tmp_path / "a.html").write_text("<p>x</p>")
    with pytest.raises(mf.ManifestError, match="source"):
        mf.parse("# Deck: x\nsource: none.txt\n\n## 1. a.html\n", tmp_path)


def test_the_generated_manifest_loads_back(deck_dir):
    m = mf.load(deck_dir)
    (deck_dir / "deck.md").write_text(mf.to_markdown(m), encoding="utf-8")
    again = mf.load(deck_dir / "deck.md")
    assert [s.path for s in again.slides] == [s.path for s in m.slides] and again.source == m.source


# ── the slide view ──────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def views(deck_dir):
    return critic.clean(view_deck(mf.load(deck_dir)))


def test_the_view_reads_the_slide_in_order_without_the_chrome(views):
    hook = views[0].text()
    assert hook.index("compléter") < hook.index("Daron Acemoglu") < hook.index("Rééquilibrer")
    for v in views:
        text = " ".join(e.text for e in v.elements)
        assert "Sing Sing" not in text and "/ 9" not in text, v.file


def test_the_view_tells_a_title_from_small_print(views):
    roles = {e.text: e.role for e in views[2].elements}
    assert roles["Un lien rompu"] == "title"
    assert any(r in ("label", "small-print") for r in roles.values())


def test_every_slide_has_text(views):
    assert all(len(v.elements) >= 3 for v in views)


# ── the checks that need no model ───────────────────────────────────────────

def test_the_approved_deck_breaks_no_rule(views):
    assert critic.rule_findings(views, ARTICLE) == []


def test_a_repeated_text_a_placeholder_and_a_false_quote_are_found(views):
    import copy
    v = copy.deepcopy(views)
    v[4].elements[0].text = "Les gains ne se partagent pas seuls : quand les machines font le travail"
    v[1].elements[1].text = "Les gains ne se partagent pas seuls : quand les machines font le travail"
    v[5].elements[1].text = "Une phrase {{ lead }} oubliée"
    v[3].elements[1].text = "« Une citation longue que personne n'a jamais écrite dans cet article »"
    why = " ".join(f.why for f in critic.rule_findings(v, ARTICLE))
    assert "déjà sur la slide" in why and "gabarit" in why and "mot pour mot" in why


def test_rule_findings_is_the_hard_checks_then_the_advisory_ones(views):
    import copy
    v = copy.deepcopy(views)
    v[4].elements[0].text = "Les gains ne se partagent pas seuls : quand les machines font le travail"
    v[1].elements[1].text = "Les gains ne se partagent pas seuls : quand les machines font le travail"
    v[5].elements[1].text = "Une phrase {{ lead }} oubliée"
    v[3].elements[1].text = "« Une citation longue que personne n'a jamais écrite dans cet article »"
    assert critic.rule_findings(v, ARTICLE) == critic.hard_rule_findings(v, ARTICLE) + critic.advisory_findings(v)
    assert all(f.criterion != "voice" for f in critic.hard_rule_findings(v, ARTICLE))

# ── the model passes, the call faked ────────────────────────────────────────

class Fake:
    def __init__(self, bad_quote_once=False, bare_deck=False):
        self.labels, self.bad, self.bare_deck = [], bad_quote_once, bare_deck

    def __call__(self, message, schema, validator, no_api=False, label="", system=None):
        self.labels.append(label)
        if label == "deck":
            data = {"verdicts": [{"criterion": c, "rating": "mixed", "summary": f"{c} ok"} for c in critic.CRITERIA],
                    "findings": [{"slide": 3, "criterion": "flow", "severity": "problem", "quote": "Un lien rompu",
                                  "why": "Le fil se rompt.", "suggestion": "Ajouter une transition."}],
                    "recommendations": [{"action": "Revoir la slide 3", "slides": [3], "why": "fil"}],
                    "overall": "Un carrousel qui tient."}
            if self.bare_deck:      # the model forgets the transitions and skips the reason of a weak one: the validator says so
                self.deck_errors = validator({**data, "transitions": [{"from_slide": 1, "hands_over": "x", "holds": "weak"}]})
            data["transitions"] = [{"from_slide": n, "hands_over": f"ce que {n} laisse à {n + 1}", "holds": "yes" if n != 3 else "weak",
                                    "why": "" if n != 3 else "La slide 4 change de sujet sans le dire."} for n in range(1, 9)]
        else:
            n = int(label.split()[1])
            quote = "Texte introuvable" if self.bad and n == 3 and not self.seen_bad else "Un lien rompu"
            if quote == "Texte introuvable":
                self.seen_bad = True
                self.errors = validator({"works": [], "findings": [{"criterion": "language", "severity": "problem",
                                                                    "quote": quote, "why": "x"}]})
            data = {"works": ["Le titre dit l'essentiel."], "purpose_inferred": "p",
                    "findings": ([{"criterion": "language", "severity": "improvement", "quote": quote, "why": "w",
                                   "suggestion": "s"}] if n == 3 else [])}
        return data

    seen_bad = False
    errors: list = []
    deck_errors: list = []


def test_a_review_runs_one_call_per_slide_and_one_for_the_deck(deck_dir, monkeypatch):
    fake = Fake()
    monkeypatch.setattr(critic, "_call_with_retry", fake)
    rep = critic.review(deck_dir)
    assert sorted(fake.labels[:-1]) == sorted(f"slide {i}" for i in range(1, 10)) and fake.labels[-1] == "deck"
    assert rep.ran_model and rep.deck.verdicts and len(rep.slides) == 9


def test_a_finding_whose_quote_is_not_on_the_slide_is_sent_back(deck_dir, monkeypatch):
    fake = Fake(bad_quote_once=True)
    monkeypatch.setattr(critic, "_call_with_retry", fake)
    critic.review(deck_dir)
    assert any("not on the slide" in e for e in fake.errors)


def test_the_report_has_its_parts_in_french(deck_dir, monkeypatch):
    monkeypatch.setattr(critic, "_call_with_retry", Fake())
    md = critic.to_markdown(critic.review(deck_dir))
    for part in ("## En bref", "## Verdict par critère", "## Enchaînements entre slides", "| 3 → 4 |", "| fragile |", "## Recommandations", "## Fil et vue d'ensemble",
                 "## Slide par slide", "**Ce qui fonctionne**", "**Ce qui peut être amélioré**", "Rien à signaler"):
        assert part in md, part


def test_rules_only_calls_no_model(deck_dir, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no model call expected")
    monkeypatch.setattr(critic, "_call_with_retry", boom)
    rep = critic.review(deck_dir, rules_only=True)
    assert not rep.ran_model and rep.deck is None


def test_a_deck_mixed_from_two_folders_is_reviewed_in_the_manifest_order(deck_dir, tmp_path, monkeypatch):
    a, b = deck_dir / "html", tmp_path / "other"
    b.mkdir()
    shutil.copy(a / "05_solution.html", b / "04_pieges.html")
    md = (f"# Deck: Mixte\n\nsource: {deck_dir.parent.parent / 'article.txt'}\n\n## 1. {a / '01_hook.html'}\n"
          f"purpose: Accrocher.\n\n## 2. {b / '04_pieges.html'}\n\n## 3. {a / '08_boussole.html'}\n")
    (tmp_path / "deck.md").write_text(md, encoding="utf-8")
    monkeypatch.setattr(critic, "_call_with_retry", Fake())
    rep = critic.review(tmp_path / "deck.md")
    assert [s["file"] for s in rep.slides] == ["01_hook.html", "04_pieges.html", "08_boussole.html"]
    assert rep.slides[0]["purpose"] == "Accrocher." and rep.slides[0]["inferred"] is False
    assert rep.slides[1]["inferred"] is True


# ── wording that reads as machine-written ───────────────────────────────────

def _with_text(views, edits):
    import copy
    v = copy.deepcopy(views)
    for (slide, i), text in edits.items():
        v[slide].elements[i].text = text
        v[slide].elements[i].role = "text"
    return v


def test_the_lexicon_loads_and_a_malformed_entry_is_refused(tmp_path):
    assert len(critic.load_tells()) >= 10
    bad = tmp_path / "tells.yml"
    bad.write_text("phrases:\n  - pattern: 'x'\n", encoding="utf-8")
    with pytest.raises(ValueError):
        critic.load_tells(bad)


def test_a_stock_phrase_and_an_antithesis_are_quoted_with_a_rewrite(views):
    v = _with_text(views, {(1, 1): "Il est important de noter que les gains se concentrent.",
                           (2, 1): "Ce n'est pas un détail, c'est le cœur du sujet."})
    found = [f for f in critic.voice_findings(v) if f.criterion == "voice"]
    quotes = " | ".join(f.quote.lower() for f in found)
    assert "il est important de noter" in quotes and "ce n'est pas un détail" in quotes
    assert all(f.severity == "improvement" and f.why and f.slide for f in found)


def test_wording_inside_guillemets_is_the_sources_and_is_not_judged(views):
    v = _with_text(views, {(1, 1): "L'auteur écrit : « Il est important de noter que dans un monde où tout change »."})
    assert critic.voice_findings(v) == []


def test_too_many_dashes_and_a_repeated_opening_are_found(views):
    sentence = "Les gains de productivité ne se partagent pas seuls dans cette économie"
    v = _with_text(views, {(1, 1): "a — b — c — d — e", (2, 1): sentence + " un", (3, 1): sentence + " deux", (4, 1): sentence + " trois"})
    why = " ".join(f.why for f in critic.voice_findings(v))
    assert "tirets cadratins" in why and "même début de phrase" in why


def test_a_real_list_is_not_a_reflex_but_five_of_them_are(views):
    one = _with_text(views, {(1, 1): "Locataires, étudiants et familles sont touchés."})
    assert critic.voice_findings(one) == []
    five = _with_text(views, {(i, 1): "Locataires, étudiants et familles sont touchés." for i in range(1, 6)})
    assert sum("Locataires" in f.quote and "Énumération" in f.why for f in critic.voice_findings(five)) == 5


def test_voice_is_a_criterion_of_the_report_and_its_checks_run_without_a_model(deck_dir, monkeypatch):
    assert "voice" in critic.CRITERIA and critic._LABEL["voice"] == "Naturel"

    def boom(*a, **k):
        raise AssertionError("no model call expected")
    monkeypatch.setattr(critic, "_call_with_retry", boom)
    assert critic.review(deck_dir, rules_only=True).rules == []


# ── the slide view keeps a block's own text beside block children ───────────

def test_a_title_keeps_its_own_words_when_a_block_follows_it_in_the_same_span(tmp_path):
    from playwright.sync_api import sync_playwright
    from tools.deck_view import view_slide
    page_html = tmp_path / "s.html"
    page_html.write_text(
        "<html><body style='font-size:24px'><p>Ils agissent sur la répartition des gains.</p>"
        "<span class='t'>Mesurer la <strong>répartition</strong><small style='display:block'>Publier chaque année la part des salaires.</small>"
        "<div class='look'><span>Existe déjà : l'OIT publie cette part.</span></div></span></body></html>", encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        texts = [e.text for e in view_slide(browser.new_page(viewport={"width": 1080, "height": 1350}), 1, page_html).elements]
        browser.close()
    assert any(t.startswith("Mesurer la répartition Publier") for t in texts), texts
    assert "répartition" not in texts


# ── how a slide is built: cards, echoes, the line under the title ───────────

def test_the_view_groups_the_lines_of_a_card_so_a_clue_stays_with_its_claim(views):
    logique = [e for e in views[2].elements if e.group >= 0]
    assert [len({e.group for e in logique if e.group == g}) for g in sorted({e.group for e in logique})] == [1, 1, 1]
    assert [sum(1 for e in logique if e.group == g) for g in sorted({e.group for e in logique})] == [3, 3, 3]   # tag, claim, clue
    boussole = [e for e in views[7].elements if e.group >= 0]
    assert len({e.group for e in boussole}) == 2 and all(e.group in (0, 1) for e in boussole)                  # a card, not its pro and con rows
    assert all(e.bottom > e.top for e in views[2].elements)
    assert "bloc 1" in views[2].text() and "bloc" not in views[0].text()


def _slide(n, *lines):
    """lines: (role, text, top, bottom)"""
    return SlideView(n, f"{n:02d}.html", "", [Element(r, t, 30, 400, top, bottom) for r, t, top, bottom in lines], [])


def test_a_word_echoed_by_a_label_a_heading_and_a_line_is_flagged_but_a_topic_word_in_running_text_is_not():
    echo = _slide(8, ("title", "Le partage doit-il être obligatoire ?", 200, 300),
                  ("text", "Des engagements volontaires, ou des règles imposées.", 320, 360),
                  ("label", "ENGAGEMENTS VOLONTAIRES", 600, 630), ("heading", "L'engagement ?", 700, 740))
    flagged = critic.echo_findings([echo])
    assert [f.why.split("«")[1].split("»")[0].strip() for f in flagged] == ["engagements"] and flagged[0].slide == 8
    topic = _slide(6, ("title", "Les limites de la solution", 200, 300), ("text", "Le salaire dépend du rapport de force.", 400, 440),
                   ("text", "Une baisse des prix ne change pas le salaire.", 500, 540), ("text", "Comparer le salaire à la productivité.", 600, 640))
    assert critic.echo_findings([topic]) == []


def _content(n, lead_gap=20, lead=True):
    lines = [("heading", "UN SUJET", 195, 236), ("title", f"Titre {n}", 270, 340)]
    if lead:
        lines.append(("text", f"Une ligne sous le titre {n}.", 340 + lead_gap, 380 + lead_gap))
    lines.append(("text", "Le corps de la slide, plus bas.", 560, 600))
    return _slide(n, *lines)


def test_a_slide_without_the_line_under_its_title_is_flagged_when_the_others_have_one():
    deck = [_content(n) for n in range(2, 8)] + [_content(8, lead=False)]
    found = critic.layout_findings(deck)
    assert [(f.slide, f.criterion) for f in found] == [(8, "flow")] and "6 sur 7" in found[0].why
    assert critic.layout_findings([_content(n) for n in range(2, 8)]) == []
    assert critic.layout_findings([_content(2), _content(3), _content(4, lead=False)]) == []        # too few slides to compare


def test_a_title_to_line_gap_unlike_the_others_is_flagged():
    deck = [_content(n) for n in range(2, 8)] + [_content(8, lead_gap=38)]
    found = critic.layout_findings(deck)
    assert [f.slide for f in found] == [8] and "38 px" in found[0].why and "20 px" in found[0].why


def test_the_fixture_deck_builds_every_slide_alike_and_echoes_nothing(views):
    assert critic.layout_findings(views) == [] and critic.echo_findings(views) == []


def test_the_prompts_ask_for_what_the_rules_cannot_see():
    slide = (Path("agent/prompts/deck_critic/slide.md")).read_text(encoding="utf-8")
    deck = (Path("agent/prompts/deck_critic/deck.md")).read_text(encoding="utf-8")
    for needle in ("bloc N", "ligne de repère", "en-tête de carte", "références pendantes", "mécanisme", "« lesquels »", "plus forte que celle du média"):
        assert needle in slide, needle
    assert "Cohérence interne" in slide and "existe déjà" in slide and "pour chaque bloc" in slide
    assert "contradiction ou une tension entre deux slides" in deck and "devance ou répète" in deck


def test_the_original_imf_mock_is_flagged_for_what_was_fixed_in_it():
    mock = Path("samples/articles/imf_requilibrer_ia/article/cadrage_logique_v2_mock")
    found = critic.rule_findings(critic.clean(view_deck(mf.load(mock))), None)
    words = {f.why.split("«")[1].split("»")[0].strip() for f in found if f.slide == 8 and "revient dans" in f.why}
    assert {"engagements", "règles"} <= words                                  # lead, pole and card header said the same words
    assert any(f.slide == 4 and f.criterion == "flow" and "sans elle" in f.why for f in found)   # no line under the slide-4 title


def test_the_deck_pass_must_judge_every_hand_over_between_consecutive_slides(deck_dir, monkeypatch):
    fake = Fake(bare_deck=True)
    monkeypatch.setattr(critic, "_call_with_retry", fake)
    rep = critic.review(deck_dir)
    assert any("missing from_slide 2, 3, 4, 5, 6, 7, 8" in e for e in fake.deck_errors)      # one per pair: 8 for 9 slides, only 1 given
    assert any("from_slide 1 is weak or missing and needs a why" in e for e in fake.deck_errors)
    assert len(rep.deck.transitions) == 8
    deck_prompt = Path("agent/prompts/deck_critic/deck.md").read_text(encoding="utf-8")
    assert "CHAQUE paire de slides consécutives" in deck_prompt and "obligatoire pour `weak` et `no`" in deck_prompt
