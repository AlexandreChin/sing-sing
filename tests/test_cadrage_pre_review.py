"""The pre-review of a finished cadrage deck: find the field behind a quoted passage, repair what adds no fact, list the
rest, and the orchestration in `produce`, with the model call faked."""
import asyncio
from pathlib import Path

import pytest

import main
import tools.deck_cold_read as cold
from agent import cadrage_adapt_agent as agent
from agent import cadrage_pre_review as pre
from extractors.cadrage import extract
from renderer.instagram_carousel import cadrage as renderer
from tests._carousel_steps_fixtures import full
from tests.test_cadrage_v2_agent import ARTICLE, PLAN, FakeCalls
from tools.deck_cold_read import ClarityGap


@pytest.fixture
def deck(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "_call_with_retry", FakeCalls())
    base = tmp_path / "article"
    fmt = base / "cadrage_logique"
    fmt.mkdir(parents=True)
    (base.parent / "article.txt").write_text(ARTICLE, encoding="utf-8")
    (fmt / "plan.md").write_text(PLAN, encoding="utf-8")
    pres = agent.adapt(full(), steps_dir=fmt / "adapt_steps", article_text=ARTICLE.strip())
    renderer.generate_html(extract(full(), pres), fmt / "html")
    return fmt


def _gap(quote, severity="bloquant", fix="replace", suggestion="Une ligne plus simple.", kind="phrase"):
    return ClarityGap(quote=quote, kind=kind, severity=severity, why="devine", fix=fix, suggestion=suggestion)


def _card_claim(steps):
    """The claim of the first limites card, as the slide shows it (no `**`)."""
    sf, _ = agent._load(steps, agent.STEP_BY_NAME["limites"])
    picked = next(o for o in sf.options if o.id == sf.picked[0])
    return picked.fields["card1"].split(" | ")[0].replace("**", ""), picked.fields["card1"]


def test_a_quote_is_found_in_the_one_field_that_holds_it_even_through_bold_markers(deck):
    steps = deck / "adapt_steps"
    claim, raw = _card_claim(steps)
    assert pre.locate(steps, claim) == [("limites.card1", raw)]
    assert pre.locate(steps, "un passage que aucun champ ne contient") == []


def test_replace_in_swaps_the_quote_and_keeps_the_rest_of_the_field():
    value = "Une **limite** nette | Le détail | **OCDE** : la part des salaires"
    assert pre.replace_in(value, "Une limite nette", "Une autre") == "Une autre | Le détail | **OCDE** : la part des salaires"


def test_only_a_blocking_replacement_that_has_a_field_is_repairable(deck):
    steps = deck / "adapt_steps"
    claim, _ = _card_claim(steps)
    reps = pre.plan_repairs(steps, [(6, _gap(claim)), (6, _gap(claim, severity="mineur")),
                                    (6, _gap(claim, fix="supply", suggestion="Dire ce qui manque.")),
                                    (6, _gap("passage introuvable"))])
    assert [bool(r.skipped) for r in reps] == [False, True, True, True]
    assert "mineur" in reps[1].skipped and "fait" in reps[2].skipped and "aucun champ" in reps[3].skipped
    assert reps[0].field == "limites.card1" and reps[0].after.startswith("Une ligne plus simple. |")


def _says(text):
    """A stand-in for the rewrite call: it writes `text` for any passage."""
    return lambda full, steps, article, r, no_api: text


def test_a_repair_goes_through_fix_with_the_text_the_rewrite_call_wrote(deck):
    steps = deck / "adapt_steps"
    claim, _ = _card_claim(steps)
    bad = pre.plan_repairs(steps, [(6, _gap(claim))])
    assert pre.apply_repairs(full(), steps, ARTICLE.strip(), bad, rewrite_fn=_says("Nous devons agir.")) == []
    assert "règle" in bad[0].skipped                                        # checked once more before the write
    good = pre.plan_repairs(steps, [(6, _gap(claim, suggestion="Ce que le lecteur a suggéré."))])
    assert pre.apply_repairs(full(), steps, ARTICLE.strip(), good, rewrite_fn=_says("Une ligne plus simple.")) == good
    assert good[0].text == "Une ligne plus simple."
    assert agent.adapt(full(), steps_dir=steps, article_text=ARTICLE.strip()).limites.cards[0].claim == "Une ligne plus simple."
    assert '"event": "fix"' in (deck / "choices.jsonl").read_text(encoding="utf-8")


def test_a_failing_rewrite_call_skips_that_repair_and_goes_on(deck):
    steps = deck / "adapt_steps"
    claim, _ = _card_claim(steps)
    reps = pre.plan_repairs(steps, [(6, _gap(claim))])

    def boom(*a):
        raise RuntimeError("réseau")
    assert pre.apply_repairs(full(), steps, ARTICLE.strip(), reps, rewrite_fn=boom) == []
    assert "réécriture impossible : réseau" in reps[0].skipped


def _capture(monkeypatch, answer):
    seen = {}

    def fake(message, schema, validator, no_api=False, label="", system=None):
        seen.update(message=message, label=label, errors=validator({"text": answer}))
        return {"text": answer}
    monkeypatch.setattr(pre, "_call_with_retry", fake)
    return seen


def test_the_rewrite_call_is_given_the_field_and_told_the_cap_when_it_is_exceeded(deck, monkeypatch):
    steps = deck / "adapt_steps"
    sf, _ = agent._load(steps, agent.STEP_BY_NAME["solution"])
    q = next(o for o in sf.options if o.id == sf.picked[0]).fields["question"]
    r = pre.plan_repairs(steps, [(5, _gap(q))])[0]
    assert r.field == "solution.question"
    long = "Une question bien plus longue que la place que la slide lui laisse, qui ajoute des mots sans rien dire de plus ?"
    seen = _capture(monkeypatch, long)
    assert pre.rewrite(full(), steps, ARTICLE.strip(), r) == long
    assert seen["label"] == "repair solution.question" and q in seen["message"] and "PASSAGE TO REPLACE" in seen["message"]
    assert any("solution.question is" in e and "max" in e for e in seen["errors"])         # the retry loop shows this to the model


def test_the_rewrite_call_refuses_a_number_a_name_or_the_passage_unchanged(deck, monkeypatch):
    steps = deck / "adapt_steps"
    sf, _ = agent._load(steps, agent.STEP_BY_NAME["solution"])
    q = next(o for o in sf.options if o.id == sf.picked[0]).fields["question"]
    r = pre.plan_repairs(steps, [(5, _gap(q))])[0]
    seen = _capture(monkeypatch, "Qui gagne 42 % ?")
    pre.rewrite(full(), steps, ARTICLE.strip(), r)
    assert any("adds" in e and "42" in e for e in seen["errors"])
    seen = _capture(monkeypatch, q)
    pre.rewrite(full(), steps, ARTICLE.strip(), r)
    assert any("not the passage itself" in e for e in seen["errors"])


def test_a_listed_suggestion_that_would_break_a_cap_gets_a_warning_and_no_command(deck):
    steps = deck / "adapt_steps"
    sf, _ = agent._load(steps, agent.STEP_BY_NAME["solution"])
    q = next(o for o in sf.options if o.id == sf.picked[0]).fields["question"]
    long = "Une question bien plus longue que la place que la slide lui laisse, qui ajoute des mots sans rien dire de plus ?"
    rep = pre.plan_repairs(steps, [(5, _gap(q, suggestion=long))], full(), ARTICLE.strip())[0]
    assert "max" in rep.breaks
    text = pre.report("d", deck, pre.Reading([], [], []), [rep], [], 1, 1, repaired=False)
    assert "casse une règle" in text and "Commande" not in text
    ok = pre.plan_repairs(steps, [(5, _gap(q, suggestion="Qui décide ?"))], full(), ARTICLE.strip())[0]
    assert ok.breaks == "" and "Commande" in pre.report("d", deck, pre.Reading([], [], []), [ok], [], 1, 1, repaired=False)


def test_read_gives_the_rule_findings_and_the_reader_gaps_of_the_rendered_deck(deck, monkeypatch):
    seen = []

    def fake(message, schema, validator, no_api=False, label="", system=None):
        seen.append(label)
        n = int(label.split()[-1])
        data = {"understood": "u", "gaps": []}
        assert validator(data) == []
        return data
    monkeypatch.setattr(cold, "_call_with_retry", fake)
    r = pre.read(deck)
    assert sorted(seen) == sorted(f"stage4 slide {i}" for i in range(1, 9)) and r.gaps == []
    seen.clear()
    pre.read(deck, only={6})
    assert seen == ["stage4 slide 6"]


def _run(monkeypatch, deck, repair, gaps_before, gaps_after=None):
    calls = {"read": [], "rebuild": 0}

    def read(fmt, no_api=False, only=None):
        calls["read"].append(only)
        return pre.Reading([], [], gaps_before if only is None else gaps_after)

    async def rebuild(*a, **k):
        calls["rebuild"] += 1
    monkeypatch.setattr(pre, "read", read)
    monkeypatch.setattr(main, "_rebuild_deck", rebuild)
    monkeypatch.setattr(pre, "rewrite", lambda *a, **k: "Une limite plus simple.")      # no model call
    monkeypatch.setattr(pre.apply_repairs, "__defaults__", (False, pre.rewrite))
    asyncio.run(main._pre_review(deck, full(), ARTICLE.strip(), repair=repair, no_api=True))
    return calls


def test_with_the_repair_asked_it_repairs_rereads_the_changed_slide_and_reports_before_and_after(deck, monkeypatch, capsys):
    steps = deck / "adapt_steps"
    claim, _ = _card_claim(steps)
    calls = _run(monkeypatch, deck, True, [(6, _gap(claim)), (3, _gap("x", fix="supply", suggestion="Dire quoi."))], gaps_after=[])
    err = capsys.readouterr().err
    assert calls["read"] == [None, {6}] and calls["rebuild"] == 1
    assert "2 blocking gap(s) before repair, 1 after; 1 repaired" in err and "repaired slide 6" in err
    report = (deck / "review" / "pre_review.md").read_text(encoding="utf-8")
    assert "## Réparées" in report and "## À traiter" in report and "il manque un fait" in report


def test_without_the_repair_it_only_lists_and_leaves_the_picks_alone(deck, monkeypatch, capsys):
    steps = deck / "adapt_steps"
    claim, raw = _card_claim(steps)
    calls = _run(monkeypatch, deck, False, [(6, _gap(claim))])
    err = capsys.readouterr().err
    assert calls["read"] == [None] and calls["rebuild"] == 0 and "0 repaired" in err and "⚠ slide 6" in err
    assert _card_claim(steps)[1] == raw
    report = (deck / "review" / "pre_review.md").read_text(encoding="utf-8")
    assert f"python main.py fix {deck} limites.card1" in report


def test_a_failing_reader_is_a_warning_not_a_failure(deck, monkeypatch, capsys):
    def boom(*a, **k):
        raise RuntimeError("réseau")
    monkeypatch.setattr(pre, "read", boom)
    asyncio.run(main._pre_review(deck, full(), ARTICLE.strip(), repair=True, no_api=True))
    assert "pre-review skipped: RuntimeError: réseau" in capsys.readouterr().err


def test_locate_prints_the_field_or_exits_1(deck, capsys):
    claim, raw = _card_claim(deck / "adapt_steps")
    asyncio.run(main.cmd_locate(main._build_parser().parse_args(["locate", str(deck), claim])))
    assert capsys.readouterr().out == f"limites.card1\t{raw}\n"
    with pytest.raises(SystemExit) as e:
        asyncio.run(main.cmd_locate(main._build_parser().parse_args(["locate", str(deck), "rien de tel"])))
    assert e.value.code == 1


def test_the_produce_parser_takes_no_pre_review_and_the_repair_is_opt_in():
    parser = main._build_parser()
    assert parser.parse_args(["produce", "a.txt", "--render", "--no-pre-review"]).no_pre_review
    assert not parser.parse_args(["produce", "a.txt", "--render"]).repair_pre_review         # lists only, by default
    assert parser.parse_args(["produce", "a.txt", "--render", "--repair-pre-review"]).repair_pre_review


# ── honest counts: compass pro/con lines, no invented bold marks ────────────

def _pro1(steps):
    sf, _ = agent._load(steps, agent.STEP_BY_NAME["boussole"])
    return next(o for o in sf.options if o.id == sf.picked[0]).fields["pro1"].replace("**", "")


def test_a_compass_pro_or_con_line_is_an_icon_line_and_no_other_line_is(deck):
    steps = deck / "adapt_steps"
    claim, _ = _card_claim(steps)
    assert pre.is_icon_line(steps, _pro1(steps)) and not pre.is_icon_line(steps, claim)
    assert not pre.is_icon_line(steps, "un passage que aucun champ ne contient")


def test_the_reader_s_gap_on_a_compass_line_is_left_out_of_the_reading(deck, monkeypatch):
    steps = deck / "adapt_steps"
    pro, claim = _pro1(steps), _card_claim(steps)[0]

    def fake(message, schema, validator, no_api=False, label="", system=None):
        n = int(label.split()[-1])
        data = {"understood": "u", "gaps": ([{"quote": pro, "kind": "phrase", "severity": "bloquant", "why": "w", "fix": "replace",
                                              "suggestion": "Autre."}] if n == 8 else
                                             [{"quote": claim, "kind": "phrase", "severity": "bloquant", "why": "w", "fix": "replace",
                                               "suggestion": "Autre."}] if n == 6 else [])}
        assert validator(data) == []
        return data
    monkeypatch.setattr(cold, "_call_with_retry", fake)
    assert [n for n, _ in pre.read(deck).gaps] == [6]


def test_the_rewrite_call_may_keep_the_bold_marks_of_the_passage_but_not_add_any(deck, monkeypatch):
    steps = deck / "adapt_steps"
    claim, raw = _card_claim(steps)
    r = pre.plan_repairs(steps, [(6, _gap(claim))])[0]
    assert pre._marks(r.before, claim) == 2                                 # one bold expression in the passage
    seen = _capture(monkeypatch, "**Une** limite **plus** claire.")
    pre.rewrite(full(), steps, ARTICLE.strip(), r)
    assert any("new ones" in e for e in seen["errors"])
    seen = _capture(monkeypatch, "Une limite **plus claire**.")
    pre.rewrite(full(), steps, ARTICLE.strip(), r)
    assert not any("new ones" in e for e in seen["errors"])
