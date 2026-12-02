"""The CADRAGE & LOGIQUE carousel, version 2: nine slides that make the article itself visible
(its card on the hook, « de l'article » kickers) and end every content slide on a reflex box.
The deck in tests/fixtures/cadrage_v2_deck.json is the one approved by hand for
samples/articles/imf_requilibrer_ia (the mock it was built from lives in cadrage_logique_v2_mock/)."""
import copy
import html
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from models.cadrage_presentation import CadragePresentation

DECK = json.loads(Path("tests/fixtures/cadrage_v2_deck.json").read_text(encoding="utf-8"))
V1_DECK = json.loads(Path("tests/fixtures/cadrage_deck.json").read_text(encoding="utf-8"))


# ── model ───────────────────────────────────────────────────────────────────

def test_the_v2_deck_validates():
    pres = CadragePresentation.model_validate(DECK)
    assert pres.is_v2
    assert [r.label for r in pres.resume.rows][0] == "Le constat"
    assert pres.boussole.premise.title.startswith("Au nom de")


def test_a_seven_slide_deck_still_validates_and_is_not_v2():
    pres = CadragePresentation.model_validate(V1_DECK)
    assert not pres.is_v2
    assert pres.constat is not None


def test_the_premise_label_is_the_default_unless_the_deck_gives_one():
    from renderer.instagram_carousel import cadrage as renderer
    from extractors.cadrage import extract
    from tests._carousel_steps_fixtures import full
    import tempfile
    def render(label):
        deck = copy.deepcopy(DECK)
        deck["boussole"]["premise"]["label"] = label
        out = Path(tempfile.mkdtemp()) / "html"
        renderer.generate_html(extract(full(), CadragePresentation.model_validate(deck)), out)
        return html.unescape((out / "08_boussole.html").read_text(encoding="utf-8"))
    assert "La question qui départage vraiment" in render("")
    custom = render("Le devoir de justice, ou le marché ?")
    assert "Le devoir de justice, ou le marché ?" in custom and "La question qui départage vraiment" not in custom


def test_a_deck_is_complete_in_one_version_or_the_other():
    deck = copy.deepcopy(DECK)
    del deck["leviers"]
    with pytest.raises(ValidationError):
        CadragePresentation.model_validate(deck)
    with pytest.raises(ValidationError):
        CadragePresentation.model_validate({"hook": DECK["hook"]})


def test_every_content_slide_of_v2_carries_a_reflex():
    pres = CadragePresentation.model_validate(DECK)
    for name in ("resume", "logique", "moment", "solution", "limites", "leviers"):
        assert getattr(pres, name).reflex.question, name


def test_the_premise_block_is_optional():
    deck = copy.deepcopy(DECK)
    deck["boussole"].pop("premise")
    assert CadragePresentation.model_validate(deck).boussole.premise is None


# ── render ──────────────────────────────────────────────────────────────────

from extractors.cadrage import extract  # noqa: E402
from renderer.instagram_carousel import cadrage as renderer  # noqa: E402
from tests._carousel_steps_fixtures import full  # noqa: E402

SLIDES = ["01_hook", "02_resume", "03_logique", "04_moment", "05_solution", "06_limites", "07_leviers",
          "08_boussole", "09_cta"]


def _render(tmp_path, deck=DECK, analysis=None):
    doc = extract(analysis or full(), CadragePresentation.model_validate(deck))
    paths = renderer.generate_html(doc, tmp_path / "html")
    return {p.stem: html.unescape(p.read_text(encoding="utf-8")).replace("⁠", "") for p in paths}


def test_nine_slides_are_rendered_in_order(tmp_path):
    assert list(_render(tmp_path)) == SLIDES


def test_the_hook_shows_the_quote_its_signature_and_the_articles_card(tmp_path):
    hook = _render(tmp_path)["01_hook"]
    assert "L'intelligence artificielle doit <strong>compléter</strong> les travailleurs, et non les remplacer." in hook
    assert "« L'intelligence" in hook.replace(" ", " ")   # the title is a quote: set in « »
    assert "— Daron Acemoglu et Simon Johnson" in hook
    assert "Rééquilibrer l'intelligence artificielle" in hook and "FMI · Finance & Development · déc. 2023" in hook
    assert "art-card" in hook and "à vous de trancher" in hook


def test_every_content_slide_ends_on_its_reflex_box_and_the_bird_perches_on_it(tmp_path):
    texts = _render(tmp_path)
    for name in ("02_resume", "03_logique", "04_moment", "05_solution", "06_limites", "07_leviers"):
        body = texts[name].split("<body>")[1]
        assert body.count('class="reflex"') == 1 and "data-perch" in body, name
        assert "Ici&nbsp;:" not in body, name
    # the arbitrage has no reflex box: the bird sits on the pointer
    body = texts["08_boussole"].split("<body>")[1]
    assert 'class="reflex"' not in body and "data-perch" not in body and "pointer" in body


def test_the_kickers_name_the_article(tmp_path):
    texts = _render(tmp_path)
    for name, kicker in (("02_resume", "Ce que dit l'article"), ("03_logique", "Le raisonnement de l'article"),
                         ("04_moment", "Un exemple de l'article"), ("05_solution", "La solution de l'article"),
                         ("06_limites", "Au-delà de l'article"), ("07_leviers", "Pour prolonger l'article"),
                         ("08_boussole", "Le choix à faire")):
        assert kicker in texts[name], name


def test_the_kickers_follow_the_medium(tmp_path):
    analysis = full()
    analysis.article_metadata.medium = "video"
    texts = _render(tmp_path, analysis=analysis)
    assert "Au-delà de la vidéo" in texts["06_limites"] and "Ce que dit la vidéo" in texts["02_resume"]


def test_only_what_comes_from_outside_the_article_is_tagged_to_verify(tmp_path):
    texts = _render(tmp_path)
    assert texts["03_logique"].count("à vérifier") == 0       # in the article's own frame
    assert texts["06_limites"].count('class="ver"') == 2
    assert texts["07_leviers"].count('class="ver"') == 1


def test_the_premise_block_italicises_titles_and_vanishes_when_empty(tmp_path):
    with_reading = copy.deepcopy(DECK)      # a new deck leaves the reading empty; the renderer still draws one (older decks)
    with_reading["boussole"]["premise"]["reading"] = "Rawls (*Théorie de la justice*) : partager les fruits de la coopération."
    texts = _render(tmp_path, with_reading)
    assert "Au nom de <strong>quoi</strong>" in texts["08_boussole"]
    assert "<em>Théorie de la justice</em>" in texts["08_boussole"]
    deck = copy.deepcopy(DECK)
    deck["boussole"].pop("premise")
    assert "premise" not in _render(tmp_path / "b", deck)["08_boussole"].split("<body>")[1]


def test_a_row_without_an_icon_takes_the_slides_default(tmp_path):
    deck = copy.deepcopy(DECK)
    for row in deck["solution"]["rows"]:
        row["icon"] = ""
    assert _render(tmp_path, deck)["05_solution"].count('<div class="row">') == 5


def test_an_old_seven_slide_deck_still_renders_seven_slides(tmp_path):
    texts = _render(tmp_path, V1_DECK)
    assert list(texts) == ["01_hook", "02_constat", "03_these", "04_angle_mort", "05_depassement", "06_boussole", "07_cta"]
