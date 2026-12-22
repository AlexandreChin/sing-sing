"""The review of a plan and its axe: the table reader, what a finding must contain, the report, what the author keeps,
and the prompt staying free of any archetype (the model call is faked)."""
import json
import re
from pathlib import Path

import pytest

from tools import plan_review as pr

PLAN = Path("tests/fixtures/plan_review_plan.md").read_text(encoding="utf-8")
AXE = [("variable", "Le niveau de partage"), ("position1", "Partage obligatoire"),
       ("position2", "Partage volontaire"), ("thesis", "Sans règle commune, les gains iront à ceux qui possèdent l'IA."),
       ("premise", "Le marché ne corrige pas l'écart.")]


def parts(**kw):
    base = dict(test="une idée par slide", evidence="trois idées séparées par des points-virgules",
                consequence="le lecteur ne sait pas laquelle la slide suivante illustre",
                suggestion="l'écart se creuse et le marché ne le corrige pas")
    return {**base, **kw}


def review(**kw):
    data = {"verdict": "Le plan tient presque.",
            "slides": [{"n": n} for n in range(1, 9)]}
    data.update(kw)
    return pr.PlanReview.model_validate(data)


def with_findings(findings: dict[int, list[dict]], **kw):
    slides = [{"n": n, "claim": f"idée {n}", "relation": "donc", "findings": findings.get(n, [])} for n in range(1, 9)]
    return review(slides=slides, **kw)


# ── the table ───────────────────────────────────────────────────────────────

def test_the_table_is_read_whatever_its_padding_and_column_order():
    t = pr.parse_table(PLAN)
    assert sorted(t.rows) == list(range(1, 9))
    assert pr.cell(t, 3, "idea") == "l'écart se creuse ; le marché ne le corrige pas ; un fonds le répartit"
    assert pr.cell(t, 2, "title") == "Ce que propose l'auteur"
    assert pr.cell(t, 8, "handover") == "—"


def test_a_plan_without_title_columns_has_no_title_cell():
    old = "\n".join(re.sub(r"\|[^|]*\|[^|]*(\|[^|]*\|[^|]*\|)$", r"\1", l) if l.startswith("|") else l
                    for l in PLAN.splitlines())
    t = pr.parse_table(old)
    assert pr.cell(t, 3, "title") is None and pr.cell(t, 3, "idea")


def test_set_cell_changes_only_that_cell():
    t = pr.parse_table(PLAN)
    out = pr.set_cell(PLAN, t, 3, "idea", "un fonds répartit l'écart")
    t2 = pr.parse_table(out)
    assert pr.cell(t2, 3, "idea") == "un fonds répartit l'écart"
    assert pr.cell(t2, 3, "title") == "Le marché ne suffit pas" and pr.cell(t2, 4, "idea") == pr.cell(t, 4, "idea")
    assert out.count("\n") == PLAN.count("\n")


# ── what a finding must contain ─────────────────────────────────────────────

def errors(r, source=None):
    return pr.review_errors(r, PLAN, AXE, source)


def test_a_review_with_nothing_to_fix_is_valid():
    assert errors(with_findings({})) == []


def test_a_finding_needs_its_four_parts():
    r = with_findings({3: [dict(element="idea", **parts(consequence=""))]})
    assert any("consequence" in e for e in errors(r))


def test_a_suggestion_cannot_bring_a_number_or_a_name_the_plan_does_not_hold():
    r = with_findings({4: [dict(element="idea", **parts(suggestion="un écart de 37 % chez Google"))]})
    assert any("37" in e and "brings" in e for e in errors(r))


def test_a_suggestion_must_differ_from_the_text_and_hold_no_pipe():
    same = with_findings({4: [dict(element="idea", **parts(suggestion="un chiffre sur l'écart de revenus"))]})
    assert any("current text" in e for e in errors(same))
    pipe = with_findings({4: [dict(element="idea", **parts(suggestion="a | b"))]})
    assert any("«|»" in e.replace(" ", "") for e in errors(pipe))


def test_a_finding_needs_a_field_that_has_text():
    r = with_findings({1: [dict(element="title", **parts())]})    # the cover has no title cell
    assert any("no text" in e for e in errors(r))


def test_an_axe_finding_names_a_field_of_the_axe_once():
    r = with_findings({}, axe=[dict(field="theory", **parts()), dict(field="thesis", **parts()),
                                dict(field="thesis", **parts())])
    msgs = " ".join(errors(r))
    assert "unknown field 'theory'" in msgs and "twice" in msgs


def test_joined_axe_fields_need_as_many_parts():
    r = with_findings({}, axe=[dict(field="position1+position2", **parts(suggestion="Rompre"))])
    assert any("2 parts" in e for e in errors(r))


def test_the_review_has_one_entry_per_slide_and_a_ceiling_on_findings():
    r = review(slides=[{"n": 1}])
    assert any("one entry for each" in e for e in errors(r))
    many = with_findings({n: [dict(element="idea", **parts(suggestion=f"idée corrigée {n}"))] for n in range(2, 9)},
                         axe=[dict(field=f, **parts(suggestion=f"axe corrigé {f}")) for f, _ in AXE])
    assert errors(many) == [] and pr.review_errors(many, PLAN, AXE, None, limit=5)[-1].startswith("12 findings")


def test_a_relation_is_a_word_or_two_and_a_claim_is_short():
    slides = [{"n": n, "claim": "x" * 91 if n == 2 else "ok", "relation": "annonce (comment le capitalisme empêche la paix)" if n == 1 else "donc"}
              for n in range(1, 9)]
    msgs = " ".join(errors(review(slides=slides)))
    assert "slide 1: `relation`" in msgs and "slide 2: `claim`" in msgs


# ── the report ──────────────────────────────────────────────────────────────

def sample():
    return with_findings(
        {3: [dict(element="idea", **parts()),
             dict(element="handover", **parts(test="la slide suivante reprend ce que celle-ci lui laisse",
                                                  suggestion="un exemple de l'écart de revenus"))],
         4: [dict(element="title", **parts(suggestion="L'écart en chiffres", together_with="slide 4, idée"))]},
        axe=[dict(field="position1+position2", **parts(suggestion="Rendre obligatoire / Laisser libre")),
             dict(field="thesis", **parts(suggestion="Selon l'auteur, les gains iront d'abord à ceux qui possèdent l'IA."))],
        titles_alone=dict(**parts(suggestion="voir les titres proposés")),
        missing_steps=[dict(after_slide=4, text="rien ne dit pourquoi un fonds répartit.", see="slide 5, idée")])


def test_the_report_follows_the_agreed_layout():
    md = pr.render(sample(), PLAN, AXE, "Partager les gains", axe_fix_prefix="fix axe.")
    assert md.index("## GLOBAL") < md.index("### Titres lus seuls") < md.index("### Axe · thesis") < md.index("## SLIDE PAR SLIDE")
    assert "**Verdict.** Le plan tient presque. 6 constat(s)." in md
    assert "### Slide 3 · idée 3" in md
    assert "- **Idée** — Actuel : l'article en quatre lignes ✓" in md     # slide 2 has no finding: shown with ✓
    assert "- **Lien 3 → 4** ✗" in md and "(donc)" in md
    assert "- **Titre** — hors revue." in md                                  # the cover: no title cell
    assert "Étape manquante entre 4 et 5" in md and "Voir : slide 5, idée." in md
    assert "*À appliquer avec :* slide 4, idée" in md
    assert "`fix axe.position1 \"…\"`; `fix axe.position2 \"…\"`" in md
    assert md.count("**Pourquoi :**") == 6 and "Conséquence :" in md
    assert "Partage obligatoire / Partage volontaire" in md                   # the current text is the plan's, not the model's


def test_the_last_slide_has_no_link():
    md = pr.render(sample(), PLAN, AXE)
    assert "Lien 8" not in md and "Lien 7 → 8" in md


# ── what the author kept ────────────────────────────────────────────────────

def write(tmp_path):
    plan_path = tmp_path / "plan.md"
    plan_path.write_text(PLAN, encoding="utf-8")
    pr.write_review(plan_path, sample(), PLAN, AXE, "Partager les gains")
    return plan_path


def test_applying_an_untouched_review_applies_every_slide_suggestion(tmp_path):
    plan_path = write(tmp_path)
    res = pr.apply_review(plan_path)
    assert sorted(res.done) == ["slide 3 handover", "slide 3 idea", "slide 4 title"]
    t = pr.parse_table(res.plan)
    assert pr.cell(t, 3, "idea") == "l'écart se creuse et le marché ne le corrige pas"
    assert pr.cell(t, 4, "title") == "L'écart en chiffres"
    assert (dict(res.axe)["position1"], dict(res.axe)["position2"]) == ("Rendre obligatoire", "Laisser libre")
    assert Path(plan_path).read_text(encoding="utf-8") == PLAN            # nothing is written until write_applied


def test_a_deleted_block_is_refused_and_a_rewritten_suggestion_is_applied(tmp_path):
    plan_path = write(tmp_path)
    md, _ = pr.paths(plan_path)
    text = md.read_text(encoding="utf-8")
    start = text.index("<!-- plan-review key=slide:3:handover -->")
    end = text.index("<!-- plan-review key=slide:4:title -->")
    text = text[:start] + text[end:]                                      # delete the 3 → 4 block
    text = text.replace("l'écart se creuse et le marché ne le corrige pas", "un fonds répartit l'écart")
    md.write_text(text, encoding="utf-8")
    res = pr.apply_review(plan_path)
    assert "slide 3 handover" in res.refused and "slide 3 idea" in res.edited
    assert pr.cell(pr.parse_table(res.plan), 3, "idea") == "un fonds répartit l'écart"
    assert pr.cell(pr.parse_table(res.plan), 3, "handover") == "un exemple de l'écart"


def test_a_cell_the_author_already_changed_is_left_alone(tmp_path):
    plan_path = write(tmp_path)
    t = pr.parse_table(PLAN)
    plan_path.write_text(pr.set_cell(PLAN, t, 3, "idea", "ma propre version"), encoding="utf-8")
    res = pr.apply_review(plan_path)
    assert "slide 3 idea" in res.stale
    assert pr.cell(pr.parse_table(res.plan), 3, "idea") == "ma propre version"


def test_a_review_is_applied_once(tmp_path):
    plan_path = write(tmp_path)
    pr.write_applied(plan_path, pr.apply_review(plan_path))
    with pytest.raises(pr.PlanReviewError, match="already applied"):
        pr.apply_review(plan_path)


def test_the_review_state_survives_a_json_round_trip(tmp_path):
    plan_path = write(tmp_path)
    _, state = pr.paths(plan_path)
    keys = [i["key"] for i in json.loads(state.read_text(encoding="utf-8"))["items"]]
    assert keys == ["titles", "axe:position1+position2", "axe:thesis", "slide:3:idea", "slide:3:handover", "slide:4:title"]


# ── the model call and the prompt ───────────────────────────────────────────

def test_the_message_holds_the_axe_the_plan_the_source_and_the_extra_rules():
    msg = pr.build_message(PLAN, AXE, "TEXTE DE LA SOURCE", "Règle propre à ce type.")
    for part in ("AXE :", "variable: Le niveau de partage", "PLAN :", "| 3 | Logique", "SOURCE :", "TEXTE DE LA SOURCE",
                 "EXTRA RULES :", "Règle propre à ce type.", "LIMIT : at most 20"):
        assert part in msg


def test_run_review_calls_the_model_with_a_validator(monkeypatch):
    seen = {}

    def fake(message, schema, validator, no_api=False, label="", system=None):
        data = with_findings({}).model_dump()
        seen.update(label=label, no_api=no_api, errors=validator(data), schema=schema)
        return data

    monkeypatch.setattr(pr, "_call_with_retry", fake)
    out = pr.run_review(PLAN, AXE, None, "", no_api=True)
    assert seen["label"] == "plan review" and seen["no_api"] is True and seen["errors"] == []
    assert out.verdict == "Le plan tient presque."


ARCHETYPE_WORDS = ("cadrage", "logique", "boussole", "moment", "leviers", "limites", "slide 8", "slides 6", "slide 9",
                   "temps long", "anatomie", "trois regards")


def test_the_prompt_names_no_archetype_no_slide_number_and_types_no_cap():
    text = pr._PROMPT.read_text(encoding="utf-8").lower()
    assert [w for w in ARCHETYPE_WORDS if w in text] == []
    assert "≤" not in text and "{{cap" not in text
    assert not re.search(r"\bslides? \d", text)
