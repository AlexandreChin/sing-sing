"""The clue check at each cadrage pick or fix of the limites step: the clues read against their card, advisory ⚠."""
import asyncio

import pytest

import main
from agent import cadrage_adapt_agent as agent
from agent import cadrage_clue_check as clue_check
from tests.test_cadrage_pick_read import steps      # noqa: F401  (the fixture: a cadrage deck written with the model call faked)
from tests.test_cadrage_v2_agent import ARTICLE
from tests._carousel_steps_fixtures import full


class Spy:
    def __init__(self, verdicts=()):
        self.messages, self.verdicts = [], list(verdicts)

    def __call__(self, message, schema, validator, no_api=False, label="", system=None):
        self.messages.append((label, message))
        data = {"verdicts": self.verdicts}
        assert validator(data) == []
        return data


def _good(card):
    return {"card": card, "on_subject": True, "same_population": True, "role": "appuie", "why": ""}


def test_each_card_is_sent_with_its_claim_detail_and_clue_and_nothing_else(steps, monkeypatch):
    spy = Spy([_good(1), _good(2)])
    monkeypatch.setattr(clue_check, "_call_with_retry", spy)
    assert clue_check.check_pick(steps, "limites") == []
    (label, message), = spy.messages
    cards = agent._load(steps, agent.STEP_BY_NAME["limites"])[0].fragment["limites"]["cards"]
    assert label == "clue check limites" and message.count("CARTE ") == len(cards)
    assert all(c["claim"].replace("**", "") in message and c["clue"].replace("**", "") in message for c in cards)
    assert "**" not in message.split("CARTE 1")[1]


def test_a_clue_that_answers_misses_the_subject_or_narrows_comes_back_as_a_warning(steps, monkeypatch):
    bad = {"card": 2, "on_subject": False, "same_population": False, "role": "répond", "why": "Propose le tirage au sort."}
    monkeypatch.setattr(clue_check, "_call_with_retry", Spy([_good(1), bad]))
    (line,) = clue_check.check_pick(steps, "limites")
    assert "carte 2" in line and "ne porte pas sur ce que dit le détail" in line
    assert "ne vise pas la population du claim" in line and "répond à l'objection" in line and "tirage au sort" in line


def test_a_card_out_of_range_is_sent_back_to_the_model(steps, monkeypatch):
    spy = Spy([_good(7)])
    monkeypatch.setattr(clue_check, "_call_with_retry", spy)
    with pytest.raises(AssertionError):        # the Spy asserts the validator accepts the data: here it refuses card 7
        clue_check.check_pick(steps, "limites")


def test_only_the_limites_clues_are_checked(steps, monkeypatch):
    monkeypatch.setattr(clue_check, "_call_with_retry", lambda *a, **k: pytest.fail("should not call"))
    for step in ("axe", "logique", "solution", "hook", "writing"):
        assert clue_check.check_pick(steps, step) == []


def _run(steps, monkeypatch, *extra):
    fmt = steps.parent
    (fmt.parent / "analysis.json").write_text(full().model_dump_json(), encoding="utf-8")
    (fmt.parent / "stem.txt").write_text(ARTICLE.strip(), encoding="utf-8")
    sf, _ = agent._load(steps, agent.STEP_BY_NAME["limites"])
    args = main._build_parser().parse_args(["choose", str(fmt), "limites", "--pick", sf.picked[0], "--no-api", *extra])
    asyncio.run(main.cmd_choose(args))


def test_choose_prints_the_clue_warnings_and_no_read_skips_them(steps, monkeypatch, capsys):
    monkeypatch.setattr(main, "_pick_read_warnings", lambda *a, **k: [])
    monkeypatch.setattr(clue_check, "check_pick", lambda *a, **k: ["repère de la carte 1 (limites) : répond"])
    _run(steps, monkeypatch)
    assert "⚠ repère de la carte 1 (limites) : répond" in capsys.readouterr().err
    monkeypatch.setattr(clue_check, "check_pick", lambda *a, **k: pytest.fail("should not check"))
    _run(steps, monkeypatch, "--no-read")


def test_a_check_error_is_a_warning_not_a_failure(steps, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("réseau")
    monkeypatch.setattr(clue_check, "check_pick", boom)
    assert main._clue_check_warnings(str(steps.parent), steps, "limites", True) == ["contrôle des repères ignoré : réseau"]
