"""`fix` on a cadrage_logique deck rebuilds adapt.json and extract.json in the deck folder and re-renders;
`--no-render` skips the render only."""
import asyncio
import json

import pytest

import main
from agent import cadrage_adapt_agent as agent
from tests.test_cadrage_v2_agent import ARTICLE, PLAN, FakeCalls
from tests._carousel_steps_fixtures import full

FIELD, NEW = "limites.card1", "Une autre limite | Un détail | **OCDE** : la part des salaires"


@pytest.fixture
def deck(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "_call_with_retry", FakeCalls())
    base = tmp_path / "stem"
    fmt = base / "cadrage_logique"
    fmt.mkdir(parents=True)
    (base / "analysis.json").write_text(full().model_dump_json(), encoding="utf-8")
    (base / "stem.txt").write_text(ARTICLE.strip(), encoding="utf-8")
    (fmt / "plan.md").write_text(PLAN, encoding="utf-8")
    agent.adapt(full(), steps_dir=fmt / "adapt_steps", article_text=ARTICLE.strip())
    rendered = []
    import renderer.instagram_carousel.cadrage as r
    monkeypatch.setattr(r, "render_from_json", lambda extract, out, pdf=False: rendered.append((extract, out)))
    return fmt, rendered


def _fix(fmt, *extra):
    args = main._build_parser().parse_args(["fix", str(fmt), FIELD, NEW, "--no-read", *extra])
    asyncio.run(main.cmd_fix(args))


def test_fix_rebuilds_the_json_and_renders_in_the_deck_folder(deck):
    fmt, rendered = deck
    _fix(fmt)
    assert "Une autre limite" in (fmt / "extract.json").read_text(encoding="utf-8")
    assert "Une autre limite" in json.loads((fmt / "adapt.json").read_text(encoding="utf-8"))["limites"]["cards"][0]["claim"]
    assert rendered == [(fmt / "extract.json", fmt)]
    assert not list(fmt.parent.glob("analysis_*"))


def test_no_render_rebuilds_the_json_only(deck, capsys):
    fmt, rendered = deck
    _fix(fmt, "--no-render")
    assert "Une autre limite" in (fmt / "extract.json").read_text(encoding="utf-8")
    assert rendered == []
    assert "--no-render" in capsys.readouterr().err
