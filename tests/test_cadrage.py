"""The CADRAGE & LOGIQUE carousel, seven-slide version: the model and the HTML it renders. The deck in
tests/fixtures/cadrage_deck.json is the one approved for samples/videos/figaro_orientation_scolaire. It is no
longer what the agent writes (see tests/test_cadrage_v2.py and tests/test_cadrage_v2_agent.py), but older decks
still load and render."""
import html
import json
from pathlib import Path

from extractors.cadrage import extract
from models.cadrage_presentation import CadragePresentation
from renderer.instagram_carousel import cadrage as renderer
from tests._carousel_steps_fixtures import full

DECK = json.loads(Path("tests/fixtures/cadrage_deck.json").read_text(encoding="utf-8"))

AXE = {"title": "Évaluer chaque année ou plus rarement", "variable": "la fréquence de l'évaluation",
       "position1": "évaluer chaque année", "position2": "évaluer plus rarement",
       "thesis": "L'évaluation annuelle protège les élèves."}


def test_a_deck_without_an_axe_still_validates():
    assert CadragePresentation.model_validate({k: v for k, v in DECK.items() if k != "axe"}).axe is None


def test_a_deck_keeps_its_axe():
    pres = CadragePresentation.model_validate(DECK | {"axe": AXE})
    assert pres.axe.position2 == "évaluer plus rarement"


def test_the_deck_validates():
    pres = CadragePresentation.model_validate(DECK)
    assert [f.value for f in pres.constat.figures] == ["95%", "21%", "× 8", "0,5 Md€"]
    assert [n.kind for n in pres.angle_mort.notes] == ["remark", "source"]


def test_seven_slides_are_rendered(tmp_path):
    doc = extract(full(), CadragePresentation.model_validate(DECK))
    paths = renderer.generate_html(doc, tmp_path / "html")
    assert [p.stem for p in paths] == ["01_hook", "02_constat", "03_these", "04_angle_mort",
                                       "05_depassement", "06_boussole", "07_cta"]
    texts = {p.stem: html.unescape(p.read_text(encoding="utf-8")) for p in paths}
    assert "Décryptage d'une prise de position" in texts["01_hook"]
    assert "0,5 Md€" in texts["02_constat"]
    assert texts["03_these"].count('class="src"') == 2
    assert "Un <strong>destin social</strong> qui se fige davantage" in texts["04_angle_mort"].replace("⁠", "")
    assert "Raymond Boudon" in texts["04_angle_mort"] and texts["04_angle_mort"].count('class="card"') == 2
    assert "pointer" in texts["06_boussole"] and "data-perch" not in texts["06_boussole"].split("<body>")[1]
    assert "Vous jugez." in texts["07_cta"]
