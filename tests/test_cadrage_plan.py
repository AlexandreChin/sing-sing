"""The plan of a cadrage_logique deck: what makes a generated plan acceptable, and the model call that writes it
(faked). The pipeline does not parse the plan; these checks only let a generated one repair itself."""
import json
import re
from pathlib import Path

import pytest

from agent import cadrage_adapt_agent as agent
from tests._carousel_steps_fixtures import full

PLAN = Path("tests/fixtures/cadrage_plan_dette.md").read_text(encoding="utf-8")


def test_the_fixture_plan_has_nothing_to_repair():
    assert agent.plan_errors(PLAN) == []


def test_a_missing_label_is_reported():
    text = PLAN.replace("Dans le cadre :", "Autre :")
    assert any("Dans le cadre" in e for e in agent.plan_errors(text))


def test_the_question_ends_in_a_question_mark_within_the_title_cap():
    no_mark = PLAN.replace("Question finale : Dette pour des projets communs, ou plafonnée ?",
                           "Question finale : Dette pour des projets communs, ou plafonnée")
    assert any("« ? »" in e for e in agent.plan_errors(no_mark))
    too_long = PLAN.replace("ou plafonnée ?", "ou plafonnée " + "x" * 60 + " ?")
    assert any("max" in e for e in agent.plan_errors(too_long))


def test_the_table_needs_slides_one_to_eight_in_order():
    missing = "\n".join(line for line in PLAN.splitlines() if not re.match(r"\|\s*5\s*\|", line))
    assert any("slides 1 to 8" in e for e in agent.plan_errors(missing))
    swapped = re.sub(r"^\|\s*3\s*\|", "| 9 |", PLAN, flags=re.M)
    assert any("slides 1 to 8" in e for e in agent.plan_errors(swapped))


def test_the_table_needs_a_title_and_a_lead_column_and_a_cell_for_each_column():
    no_lead = PLAN.replace("| Lead |", "| Autre |")
    assert any("« Lead » column" in e for e in agent.plan_errors(no_lead))
    short_row = re.sub(r"^(\|\s*5\s*\|.*?)\|\s*[^|]*\|\s*article\s*\|\s*$", r"\1| article |", PLAN, flags=re.M)
    assert short_row != PLAN and any("one cell per column" in e for e in agent.plan_errors(short_row))


def test_the_plan_prompt_asks_for_a_draft_title_and_lead_and_the_slide_steps_take_them():
    plan = (agent._PROMPTS / "plan.md").read_text(encoding="utf-8")
    assert "| Idée portée | Titre | Lead | Passe à la suivante |" in plan
    shared = (agent._PROMPTS / "0_shared.md").read_text(encoding="utf-8")
    assert "`Titre` et un `Lead`" in shared


def test_the_plan_prompt_is_filled_with_the_caps():
    text = agent.fill_caps((agent._PROMPTS / "plan.md").read_text(encoding="utf-8"))
    assert "{{cap" not in text and str(agent._CAPS[("boussole", "title")]) in text


def test_generate_plan_sends_the_axe_and_the_prompt_and_returns_the_plan(monkeypatch):
    seen = {}

    def fake(message, schema, validator, no_api=False, label="", system=None):
        seen.update(message=message, label=label, no_api=no_api, errors=validator({"plan": PLAN}))
        return {"plan": PLAN}

    monkeypatch.setattr(agent, "_call_with_retry", fake)
    axe = {"axe": {"variable": "Le niveau de dette jugé acceptable"}}
    out = agent.generate_plan(full(), axe, "TEXTE DE L'ARTICLE", no_api=True)
    assert out == PLAN
    assert seen["label"] == "plan" and seen["no_api"] is True and seen["errors"] == []
    assert "TEXTE DE L'ARTICLE" in seen["message"]
    assert json.dumps(axe, ensure_ascii=False, indent=2) in seen["message"]
    assert "LE PLAN" in seen["message"] and "{{cap" not in seen["message"]


# ── the review of the plan, wired into the plan step and the CLI ────────────

def _fake_review(**kw):
    from tools import plan_review as pr
    slides = [{"n": n, "claim": f"idée {n}", "relation": "donc"} for n in range(1, 9)]
    slides[2]["findings"] = [dict(element="idea", test="une idée par slide", evidence="trois idées en une ligne",
                                  consequence="la slide suivante n'en illustre qu'une",
                                  suggestion="cause, risque et dette instrument se suivent")]
    return pr.PlanReview.model_validate({"verdict": "Presque.", "slides": slides, **kw})


def test_the_plan_is_reviewed_when_it_is_written(monkeypatch, tmp_path, capsys):
    from tests.test_cadrage_v2_agent import ARTICLE, FakeCalls
    from tools import plan_review as pr
    monkeypatch.setattr(agent, "_call_with_retry", FakeCalls())
    seen = {}

    def run(plan, axe, source, rules, no_api, columns=pr.DEFAULT_COLUMNS):
        seen.update(plan=plan, axe=dict(axe), source=source, rules=rules, no_api=no_api)
        return _fake_review()

    monkeypatch.setattr(pr, "run_review", run)
    steps = tmp_path / "adapt_steps"
    assert agent.adapt(full(), steps_dir=steps, article_text=ARTICLE, no_api=True) is None
    assert (tmp_path / "plan.md").exists()
    md = (tmp_path / "review" / "plan_review.md").read_text(encoding="utf-8")
    assert "### Slide 3 · idée 3" in md and "cause, risque et dette instrument se suivent" in md
    assert seen["plan"].strip() == PLAN.strip() and seen["source"] == ARTICLE and seen["no_api"] is True
    assert "thesis" in seen["axe"] and "neutral words of equal weight" in seen["rules"]
    err = capsys.readouterr().err
    assert "Revue du plan" in err and "plan-review" in err and "--apply" in err


def test_a_failed_review_never_stops_the_plan(monkeypatch, tmp_path, capsys):
    from tests.test_cadrage_v2_agent import ARTICLE, FakeCalls
    monkeypatch.setattr(agent, "_call_with_retry", FakeCalls())
    steps = tmp_path / "adapt_steps"
    assert agent.adapt(full(), steps_dir=steps, article_text=ARTICLE) is None
    assert (tmp_path / "plan.md").exists() and not (tmp_path / "review").exists()
    err = capsys.readouterr().err
    assert "la revue du plan a échoué" in err and "Awaiting the plan" in err


def test_plan_review_apply_writes_the_kept_findings_and_logs_them(monkeypatch, tmp_path, capsys):
    import asyncio

    import main
    from tools import plan_review as pr
    fmt = tmp_path / "cadrage_logique"
    (fmt / "adapt_steps").mkdir(parents=True)
    (fmt / "plan.md").write_text(PLAN, encoding="utf-8")
    axe = [("thesis", "Une thèse.")]
    review = _fake_review(axe=[dict(field="thesis", test="la thèse répond à la question", evidence="elle donne la réponse",
                                    consequence="le lecteur n'a rien à trancher", suggestion="Selon lui, une thèse.")])
    pr.write_review(fmt / "plan.md", review, PLAN, axe, "dette", axe_fix_prefix="fix axe.")
    args = main._build_parser().parse_args(["plan-review", str(fmt), "--apply"])
    asyncio.run(main.cmd_plan_review(args))
    out = capsys.readouterr().out
    assert "1 constat(s) appliqué(s)" in out and f'fix {fmt} axe.thesis "Selon lui, une thèse."' in out
    new = pr.parse_table((fmt / "plan.md").read_text(encoding="utf-8"))
    assert pr.cell(new, 3, "idea") == "cause, risque et dette instrument se suivent"
    log = [json.loads(l) for l in (fmt / "choices.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[-1]["event"] == "plan_review" and log[-1]["applied"] == ["slide 3 idea"]
    with pytest.raises(SystemExit):                       # applied once
        asyncio.run(main.cmd_plan_review(args))


def test_plan_review_is_for_cadrage_only(tmp_path):
    import asyncio

    import main
    other = tmp_path / "temps_long"
    other.mkdir()
    with pytest.raises(SystemExit):
        asyncio.run(main.cmd_plan_review(main._build_parser().parse_args(["plan-review", str(other)])))
