"""Clarity at generation time: an option with a blocking gap is rewritten once, with the article, under the hard rules."""
import pytest

import main
from agent import cadrage_adapt_agent as agent
from agent import cadrage_option_clarity as oc
from tools.deck_cold_read import Gap, SlideRead
from tests.test_cadrage_pre_review import ARTICLE, deck, full  # noqa: F401  (the fixture deck)


def _option(steps):
    sf, _ = agent._load(steps, agent.STEP_BY_NAME["limites"])
    return agent.STEP_BY_NAME["limites"], next(o for o in sf.options if o.id == sf.picked[0])


def _fragments(steps):
    out = {}
    for s in agent.STEPS:
        sf, _ = agent._load(steps, s)
        if sf is not None and sf.picked and sf.fragment and s.name != "limites":
            out[s.name] = sf.fragment
    return out


def _reader(monkeypatch, gaps):
    seen = {}

    def fake(earlier, current, label, no_api):
        seen.update(earlier=earlier, current=current, label=label)
        return SlideRead(understood="u", gaps=gaps)
    monkeypatch.setattr(oc, "read_text", fake)
    return seen


def test_the_reader_gets_the_earlier_slides_and_this_slide_only(deck, monkeypatch):
    steps = deck / "adapt_steps"
    step, option = _option(steps)
    seen = _reader(monkeypatch, [])
    assert oc.blocking_gaps(step, option, _fragments(steps), True) == []
    assert seen["current"].startswith("SLIDE 6") and all(e.startswith("SLIDE ") and not e.startswith("SLIDE 6") for e in seen["earlier"])
    assert "plan" not in seen["earlier"] and seen["label"] == f"clarity limites {option.id}"


def test_only_blocking_gaps_count(deck, monkeypatch):
    steps = deck / "adapt_steps"
    step, option = _option(steps)
    _reader(monkeypatch, [Gap(quote="a", kind="terme", severity="mineur", why="w"),
                          Gap(quote="b", kind="idee", severity="bloquant", why="w")])
    assert [g.quote for g in oc.blocking_gaps(step, option, _fragments(steps), True)] == ["b"]


def test_an_option_with_a_gap_is_rewritten_and_one_without_is_left(deck, monkeypatch):
    steps = deck / "adapt_steps"
    step, option = _option(steps)
    before = dict(option.fields)
    _reader(monkeypatch, [])
    assert oc.clarify(step, [option], _fragments(steps), ARTICLE, True) == 0 and option.fields == before
    _reader(monkeypatch, [Gap(quote="x", kind="idee", severity="bloquant", why="w")])
    new = {**before, "card1": before["card1"].replace("**", "") + " "}
    monkeypatch.setattr(oc, "rewrite_option", lambda *a: new)
    assert oc.clarify(step, [option], _fragments(steps), ARTICLE, True) == 1 and option.fields == new


def test_a_failing_rewrite_keeps_the_option_and_does_not_raise(deck, monkeypatch, capsys):
    steps = deck / "adapt_steps"
    step, option = _option(steps)
    before = dict(option.fields)
    _reader(monkeypatch, [Gap(quote="x", kind="idee", severity="bloquant", why="w")])

    def boom(*a):
        raise RuntimeError("réseau")
    monkeypatch.setattr(oc, "rewrite_option", boom)
    assert oc.clarify(step, [option], _fragments(steps), ARTICLE, True) == 0 and option.fields == before
    assert "ignored: RuntimeError: réseau" in capsys.readouterr().err


def test_the_rewrite_is_given_the_article_and_the_gaps_and_checked_against_the_hard_rules(deck, monkeypatch):
    steps = deck / "adapt_steps"
    step, option = _option(steps)
    seen = {}

    def fake(message, schema, validator, no_api=False, label="", system=None):
        data = {**option.fields, "card1": "x" * 300}
        seen.update(message=message, label=label, errors=validator(data))
        return data
    monkeypatch.setattr(oc, "_call_with_retry", fake)
    gap = Gap(quote="q", kind="terme", severity="bloquant", why="Qui est Liezi ?")
    oc.rewrite_option(step, option, [gap], _fragments(steps), ARTICLE, True)
    assert ARTICLE.strip() in seen["message"] and "Qui est Liezi ?" in seen["message"] and seen["label"] == f"clarify limites {option.id}"
    assert any("max" in e for e in seen["errors"])                   # the retry loop tells the model the cap


def test_a_compass_pro_or_con_line_is_not_a_gap(monkeypatch):
    from agent.cadrage_adapt_agent import Option, STEP_BY_NAME
    step = STEP_BY_NAME["boussole"]
    option = Option(id="a", slot="a", reason="r", fields={"title": "T ?", "pro1": "Réussir ne dit plus la valeur", "con1": "c"})
    monkeypatch.setattr(oc, "read_text", lambda *a: SlideRead(understood="u", gaps=[
        Gap(quote="Réussir ne dit plus la valeur", kind="phrase", severity="bloquant", why="w"),
        Gap(quote="T ?", kind="question", severity="bloquant", why="w")]))
    monkeypatch.setattr("agent.cadrage_adapt_agent.to_fragment", lambda s, o: o.fields)
    assert [g.quote for g in oc.blocking_gaps(step, option, {}, True)] == ["T ?"]


def test_the_flag_is_off_by_default_and_the_parsers_take_it():
    assert agent.CLARIFY is False
    p = main._build_parser()
    for argv in (["produce", "a.txt", "--clarify"], ["adapt", "a.json", "--clarify"], ["choose", "d", "axe", "--more", "--clarify"]):
        assert p.parse_args(argv).clarify
    assert not p.parse_args(["produce", "a.txt"]).clarify
