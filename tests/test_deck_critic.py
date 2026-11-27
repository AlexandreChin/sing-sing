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
from tools.deck_view import view_deck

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


# ── the model passes, the call faked ────────────────────────────────────────

class Fake:
    def __init__(self, bad_quote_once=False):
        self.labels, self.bad = [], bad_quote_once

    def __call__(self, message, schema, validator, no_api=False, label="", system=None):
        self.labels.append(label)
        if label == "deck":
            data = {"verdicts": [{"criterion": c, "rating": "mixed", "summary": f"{c} ok"} for c in critic.CRITERIA],
                    "findings": [{"slide": 3, "criterion": "flow", "severity": "problem", "quote": "Un lien rompu",
                                  "why": "Le fil se rompt.", "suggestion": "Ajouter une transition."}],
                    "recommendations": [{"action": "Revoir la slide 3", "slides": [3], "why": "fil"}],
                    "overall": "Un carrousel qui tient."}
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
    for part in ("## En bref", "## Verdict par critère", "## Recommandations", "## Fil et vue d'ensemble",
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
