"""The plan of a cadrage_logique deck: what makes a generated plan acceptable, and the model call that writes it
(faked). The pipeline does not parse the plan; these checks only let a generated one repair itself."""
import json
import re
from pathlib import Path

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
