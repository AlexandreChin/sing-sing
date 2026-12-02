"""Every capped field of the nine-slide cadrage deck at its cap, rendered: nothing may pass the page number, cut
sideways or run into the reflex box. The words are ordinary French (at most six letters), like the validated deck's
own longest texts: a pathological unbreakable word is not what a model writes."""
import json
import random
import re
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from agent import cadrage_adapt_agent as agent
from extractors.cadrage import extract
from models.cadrage_presentation import CadragePresentation
from renderer.instagram_carousel import cadrage as renderer
from tests._carousel_steps_fixtures import full

DECK = json.loads(Path("tests/fixtures/cadrage_v2_deck.json").read_text(encoding="utf-8"))
_WORDS = ("le gain va aux gens que les prix ont fait peu pour tout une part dans ce qui reste mais sans la loi "
          "des biens plus de vente droit des cas où il faut voir en haut du rôle selon son coût vrai juste "
          "sous un rapport entre eux dont ils sont par fois bien très tous cela même après avant depuis").split()


def _chars(rng: random.Random, n: int) -> str:
    """Ordinary words, joined by spaces, exactly `n` characters."""
    out = ""
    while len(out) < n:
        word = rng.choice(_WORDS)
        out = f"{out} {word}".strip()
    out = out[:n].rstrip()
    return out + "x" * (n - len(out)) if len(out) < n else out


def worst_case_deck(seed: int = 0) -> dict:
    """The approved deck, every capped text replaced by words of exactly its cap."""
    rng = random.Random(seed)
    cap = lambda step, name: agent._CAPS[(step, name)]   # noqa: E731
    d = json.loads(json.dumps(DECK))
    put = lambda target, key, step, name: target.__setitem__(key, _chars(rng, cap(step, name)))   # noqa: E731
    for s in ("resume", "logique", "moment", "solution", "limites", "leviers"):
        put(d[s], "title", s, "title")
        if "lead" in d[s]:
            put(d[s], "lead", s, "lead")
        put(d[s]["reflex"], "question", s, "question")
        put(d[s]["reflex"], "here", s, "here")
    d["moment"]["quote"] = _chars(rng, cap("moment", "quote"))
    d["moment"]["reading"] = _chars(rng, cap("moment", "reading"))
    parts = agent._PART_CAPS
    for row in d["resume"]["rows"]:
        row["label"], row["text"] = (_chars(rng, n) for n in parts[("resume", "row")])
    # five rows: three long texts and two of one line; an even seed keeps the five, an odd one drops the fifth, all long
    rows = d["solution"]["rows"]
    for i, row in enumerate(rows):
        row["label"], row["text"] = (_chars(rng, n) for n in parts[("solution", "row")])
        if seed % 2 == 0 and i in (1, 3):
            row["label"], row["text"] = _chars(rng, agent._LONG_LABEL - 2), _chars(rng, agent._LONG_ROW - 2)
    if seed % 2:
        del rows[4]
    for c in d["logique"]["cards"]:
        c["tag"], c["claim"], c["clue"] = (_chars(rng, n) for n in parts[("logique", "card")])
    # the pairs of cards that use the whole room (6 lines of claims and details, 3 to 4 of clues): the approved deck's own, and two others
    pairs = [((54, 92, 115), (57, 54, 50)), ((57, 66, 115), (48, 49, 56)), ((57, 66, 115), (52, 49, 56))]
    for c, (a, b, clue) in zip(d["limites"]["cards"], rng.sample(list(pairs[seed % 3]), 2)):
        c["claim"], c["detail"], c["clue"] = _chars(rng, a), _chars(rng, b), _chars(rng, clue)
    for lever in d["leviers"]["levers"]:
        lever["title"], lever["detail"] = (_chars(rng, n) for n in parts[("leviers", "lever")])
    d["leviers"]["levers"][2]["note"] = {"kind": "source", "text": _chars(rng, parts[("leviers", "lever_note")][1])}
    b = d["boussole"]
    for k in ("title", "lead", "pole1", "pole2"):
        put(b, k, "boussole", k)
    for i, o in enumerate(b["options"], 1):
        for k in ("question", "pro", "con"):
            put(o, k, "boussole", f"{k}{i}")
    for k in ("title", "text", "reading", "label"):
        put(b["premise"], k, "boussole", f"premise_{k}")
    for k in ("title", "signature", "article_title", "article_ref"):
        put(d["hook"], k, "hook", k)
    first = _chars(rng, 29)
    d["hook"]["tagline"] = first + "\n" + _chars(rng, cap("hook", "tagline") - 30)
    for k in ("title", "variable", "position1", "position2", "thesis", "premise"):
        put(d["axe"], k, "axe", k)
    d["moment"]["lead"] = _chars(rng, cap("moment", "lead"))      # drawn last, so the other fields keep their seeded words
    return d


_MEASURE = """() => { const slide = document.querySelector('.slide');
  const skip = '.slide-num, .progress-track, .progress-bar, .slide-watermark, .brand, .ss-wire, [class*="brand"]';
  const hook = !!slide.querySelector('.cover-head');     // the hook draws a photo or a pattern to the page's edge
  const content = [...slide.querySelectorAll(hook ? '.cover-head, .sig, .art-card, .art-card *, .tagline, .src-pill' : '*')]
      .filter(e => !e.closest(skip) && e.getBoundingClientRect().height > 0 && !e.matches('svg *'));
  const bottom = Math.max(0, ...content.map(e => e.getBoundingClientRect().bottom));
  const stage = document.querySelector('.stage'), reflex = document.querySelector('.reflex');
  const stageBottom = stage ? Math.max(0, ...[...stage.querySelectorAll('*')].filter(e => e.getBoundingClientRect().height > 0)
      .map(e => e.getBoundingClientRect().bottom)) : 0;
  const cut = [...slide.querySelectorAll('.stage *, .reflex *')].filter(e => !e.closest('svg') && e.scrollWidth > e.clientWidth + 1)
      .map(e => e.className.baseVal === undefined ? e.className : '');
  return {bottom, stageBottom, reflexTop: reflex ? reflex.getBoundingClientRect().top : null, cut,
          page: document.documentElement.scrollWidth}; }"""


def _measure(tmp_path, deck: dict) -> dict[str, dict]:
    from renderer.shoot import _FIT, FIT_CAP, FIT_MARGIN
    doc = extract(full(), CadragePresentation.model_validate(deck))
    renderer.generate_html(doc, tmp_path)
    measured = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        for f in sorted(tmp_path.glob("*.html")):
            page.set_content(f.read_text(encoding="utf-8"), wait_until="load")
            page.evaluate("document.fonts.ready")
            page.evaluate(_FIT, [FIT_MARGIN, FIT_CAP])
            measured[f.stem] = page.evaluate(_MEASURE)
        browser.close()
    return measured


def test_the_worst_case_sits_exactly_at_its_caps():
    cap = lambda step, name: agent._CAPS[(step, name)]   # noqa: E731
    for seed in range(6):
        d = worst_case_deck(seed)
        CadragePresentation.model_validate(d)
        assert len(d["resume"]["title"]) == cap("resume", "title") and len(d["moment"]["quote"]) == cap("moment", "quote")
        assert len(d["boussole"]["premise"]["text"]) == cap("boussole", "premise_text")
        cards = d["limites"]["cards"]
        errors = agent.field_errors("limites", {f"card{i}": f"{c['claim']} | {c['detail']} | {c['clue']}"
                                                for i, c in enumerate(cards, 1)}, {}, None)[0]
        assert [e for e in errors if "lines" in e or "characters" in e] == [], seed


def test_the_validated_deck_is_inside_the_caps_the_worst_case_renders_at():
    """The caps are the approved deck's longest texts plus a margin: the deck breaks none of them."""
    for s in agent.STEPS:
        fields = __import__("tests.test_cadrage_v2_agent", fromlist=["FIELDS"]).FIELDS[s.name]
        errors = [e for e in agent.field_errors(s.name, fields, {}, None)[0] if "characters" in e or "lines" in e]
        assert errors == [], (s.name, errors)


@pytest.mark.parametrize("seed", range(8))
def test_every_field_at_its_cap_fits_its_slide(tmp_path, seed):
    m = _measure(tmp_path, worst_case_deck(seed))
    assert list(m) == ["01_hook", "02_resume", "03_logique", "04_moment", "05_solution", "06_limites",
                       "07_leviers", "08_boussole", "09_cta"]
    for stem, s in m.items():
        if stem == "09_cta":
            continue                      # fixed copy, the optimized sign-off
        assert s["page"] <= 1080, (stem, "horizontal overflow", s["page"])
        if stem != "04_moment":           # its quote mark is drawn past the page, in the approved deck too
            assert s["bottom"] <= 1306, (stem, "passes the foot", s["bottom"])
        assert s["cut"] == [], (stem, "text cut sideways", s["cut"])
        if s["reflexTop"] is not None:      # +2: the reflex box of a one-line slide sits at 1184.5, a rounding apart
            assert s["stageBottom"] <= s["reflexTop"] + 2, (stem, "runs into the reflex box", s["stageBottom"], s["reflexTop"])


@pytest.mark.parametrize("seed", range(3))
def test_the_hook_on_a_photo_keeps_the_article_card_inside_it(tmp_path, seed):
    """The photo layout (a `background.*` beside the analysis): every hook field at its cap, the card must stay inside the
    photo and the tagline must clear « Glissez »."""
    from PIL import Image
    root = tmp_path / "deck"
    root.mkdir()
    Image.new("RGB", (300, 200), (90, 70, 60)).save(root / "background.png")
    doc = extract(full(), CadragePresentation.model_validate(worst_case_deck(seed)))
    renderer.generate_html(doc, root / "cadrage_logique" / "html")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        page.set_content((root / "cadrage_logique" / "html" / "01_hook.html").read_text(encoding="utf-8"), wait_until="load")
        page.evaluate("document.fonts.ready")
        m = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect();
          return {zoneBottom: r('.photo-zone').bottom, cardBottom: r('.art-card').bottom, cardTop: r('.art-card').top,
                  sigBottom: r('.sig').bottom, taglineBottom: r('.tagline').bottom, swipeTop: r('.swipe').top,
                  artLines: (e => Math.round(e.getBoundingClientRect().height / (parseFloat(getComputedStyle(e).fontSize) * 1.12)))(document.querySelector('.art-title')),
                  inside: document.querySelector('.photo-zone').contains(document.querySelector('.art-card'))}; }""")
        browser.close()
    assert m["inside"], "the card is not inside the photo"
    assert m["artLines"] <= 2, ("the article's title takes more than two lines", m)
    assert m["cardTop"] >= m["sigBottom"] - 1 and m["cardBottom"] <= m["zoneBottom"], m
    assert m["taglineBottom"] <= m["swipeTop"] - 8, ("the tagline runs into « Glissez »", m)


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("size", [(1280, 720), (1000, 1000)])
def test_the_hook_with_a_capture_keeps_the_title_clear_of_it(tmp_path, seed, size):
    """The capture layout (an `image.*` beside the analysis, drawn as a card): with the longest title the hook takes, the
    picture must not cover the title, the title must clear the signature, and the tagline must clear « Glissez »."""
    from PIL import Image
    root = tmp_path / "deck"
    root.mkdir()
    Image.new("RGB", size, (200, 160, 40)).save(root / "image.png")
    doc = extract(full(), CadragePresentation.model_validate(worst_case_deck(seed)))
    renderer.generate_html(doc, root / "cadrage_logique" / "html")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        page.set_content((root / "cadrage_logique" / "html" / "01_hook.html").read_text(encoding="utf-8"), wait_until="load")
        page.evaluate("document.fonts.ready")
        m = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect();
          return {shotBottom: r('.shot').bottom, headTop: r('.cover-head').top, headBottom: r('.cover-head').bottom,
                  headScroll: document.querySelector('.cover-head').scrollHeight - document.querySelector('.cover-head').clientHeight,
                  sigTop: r('.sig').top, taglineBottom: r('.tagline').bottom, swipeTop: r('.swipe').top,
                  artLines: (e => Math.round(e.getBoundingClientRect().height / (parseFloat(getComputedStyle(e).fontSize) * 1.12)))(document.querySelector('.art-title'))}; }""")
        browser.close()
    assert m["headTop"] >= m["shotBottom"] - 1, ("the picture covers the title", m)
    assert m["headScroll"] <= 8, ("the title is cut", m)     # a few px are the glyphs' own overflow; a squeezed title shows 20 or more
    assert m["headBottom"] <= m["sigTop"] + 1, ("the title runs into the signature", m)
    assert m["artLines"] <= 2, ("the article's title takes more than two lines", m)
    assert m["taglineBottom"] <= m["swipeTop"] + 1, ("the tagline runs into « Glissez »", m)     # its own 24px of padding is the gap


def test_a_deck_without_a_background_picture_says_so(tmp_path, capsys):
    root = tmp_path / "deck"
    root.mkdir()
    doc = extract(full(), CadragePresentation.model_validate(DECK))
    renderer.generate_html(doc, root / "cadrage_logique" / "html")
    assert "no background picture" in capsys.readouterr().err
