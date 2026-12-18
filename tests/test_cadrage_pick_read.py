"""The cold reader at each cadrage pick: it reads the picked slide after the slides before it, from the step's fields,
and its gaps come back as advisory ⚠ lines."""
import asyncio

import pytest

import main
import tools.deck_cold_read as cold
from agent import cadrage_adapt_agent as agent
from agent import cadrage_pick_read as pick_read
from tests.test_cadrage_v2_agent import ARTICLE, PLAN, FakeCalls
from tests._carousel_steps_fixtures import full


@pytest.fixture
def steps(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "_call_with_retry", FakeCalls())
    fmt = tmp_path / "stem" / "cadrage_logique"
    fmt.mkdir(parents=True)
    (fmt / "plan.md").write_text(PLAN, encoding="utf-8")
    agent.adapt(full(), steps_dir=fmt / "adapt_steps", article_text=ARTICLE.strip())
    return fmt / "adapt_steps"


@pytest.fixture(autouse=True)
def no_clue_check(monkeypatch):
    """The clue check has its own tests (test_cadrage_clue_check.py): here only the cold reader is under test."""
    monkeypatch.setattr(main, "_clue_check_warnings", lambda *a, **k: [])


class Spy:
    def __init__(self, gaps=()):
        self.messages, self.gaps = [], list(gaps)

    def __call__(self, message, schema, validator, no_api=False, label="", system=None):
        self.messages.append((label, message))
        data = {"understood": "x", "gaps": self.gaps}
        assert validator(data) == []
        return data


def test_a_slide_is_read_after_the_slides_before_it_and_nothing_after(steps, monkeypatch):
    spy = Spy()
    monkeypatch.setattr(cold, "_call_with_retry", spy)
    assert pick_read.read_pick(steps, "solution") == []
    (label, message), = spy.messages
    assert label == "cold read solution"
    read, current = message.split("SLIDES ALREADY READ:")[1].split("SLIDE TO READ:")
    assert "SLIDE 2" in read and "SLIDE 3" in read and "SLIDE 4" in read      # résumé, logique, moment
    assert "SLIDE 6" not in read and "SLIDE 6" not in current                 # nothing after
    assert current.strip().startswith("SLIDE 5")
    assert PLAN.strip()[:60] not in message and ARTICLE.strip()[:60] not in message      # no plan, no source


def test_the_hook_is_read_with_no_earlier_slide(steps, monkeypatch):
    spy = Spy()
    monkeypatch.setattr(cold, "_call_with_retry", spy)
    pick_read.read_pick(steps, "hook")
    assert "(none: this is the first slide)" in spy.messages[0][1]


def test_the_axe_and_the_caption_are_not_read(steps, monkeypatch):
    spy = Spy()
    monkeypatch.setattr(cold, "_call_with_retry", spy)
    assert pick_read.read_pick(steps, "axe") == [] and pick_read.read_pick(steps, "writing") == []
    assert spy.messages == []


def test_gaps_come_back_as_warnings_blocking_first(steps, monkeypatch):
    quote = next(t for t in pick_read._strings(agent._load(steps, agent.STEP_BY_NAME["limites"])[0].fragment) if len(t) > 8)
    gaps = [{"quote": quote, "kind": "terme", "severity": "mineur", "why": "pas défini"},
            {"quote": quote, "kind": "phrase", "severity": "bloquant", "why": "vague"}]
    monkeypatch.setattr(cold, "_call_with_retry", Spy(gaps))
    out = pick_read.read_pick(steps, "limites")
    assert len(out) == 2 and "bloquant" in out[0] and "mineur" in out[1] and "slide 6" in out[0]


def test_choose_prints_the_reader_warnings_and_never_blocks(steps, monkeypatch, capsys):
    monkeypatch.setattr(pick_read, "read_pick", lambda *a, **k: ["lecture à froid, slide 6 : vague"])
    fmt = steps.parent
    (fmt.parent / "analysis.json").write_text(full().model_dump_json(), encoding="utf-8")
    (fmt.parent / "stem.txt").write_text(ARTICLE.strip(), encoding="utf-8")
    sf, _ = agent._load(steps, agent.STEP_BY_NAME["limites"])
    args = main._build_parser().parse_args(["choose", str(fmt), "limites", "--pick", sf.picked[0], "--no-api"])
    asyncio.run(main.cmd_choose(args))
    assert "⚠ lecture à froid, slide 6 : vague" in capsys.readouterr().err


def test_a_reader_error_is_a_warning_not_a_failure(steps, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("réseau")
    monkeypatch.setattr(pick_read, "read_pick", boom)
    out = main._pick_read_warnings(str(steps.parent), steps, "limites", True)
    assert out == ["lecture à froid ignorée : réseau"]


def test_no_read_flag_skips_the_reader(steps, monkeypatch, capsys):
    monkeypatch.setattr(pick_read, "read_pick", lambda *a, **k: pytest.fail("should not read"))
    fmt = steps.parent
    (fmt.parent / "analysis.json").write_text(full().model_dump_json(), encoding="utf-8")
    (fmt.parent / "stem.txt").write_text(ARTICLE.strip(), encoding="utf-8")
    sf, _ = agent._load(steps, agent.STEP_BY_NAME["limites"])
    args = main._build_parser().parse_args(["choose", str(fmt), "limites", "--pick", sf.picked[0], "--no-read"])
    asyncio.run(main.cmd_choose(args))
