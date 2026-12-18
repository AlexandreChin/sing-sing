"""Clarity rules of the CADRAGE & LOGIQUE cascade, written from the author's corrections on the Aeon deck
(samples/articles/aeon_no_one_is_self_made): worked examples read by the steps, a clarity rule in the shared prompt,
and one advisory flag (two options of a step that repeat each other's wording)."""
import pytest

from agent import cadrage_adapt_agent as agent
from agent.carousel_steps.steps import Option
from tests._carousel_steps_fixtures import full

PROMPTS = agent._PROMPTS


# ── examples ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["axe", "solution", "limites", "leviers", "boussole"])
def test_a_step_with_corrections_has_worked_examples(name):
    text = agent.examples_for(agent.STEP_BY_NAME[name])
    assert "## Retenus" in text and "## Écartés (et pourquoi)" in text


def test_a_step_without_examples_gets_an_empty_string():
    assert agent.examples_for(agent.STEP_BY_NAME["resume"]) == ""


def test_the_examples_never_type_a_cap():
    for path in (PROMPTS / "examples").glob("*.md"):
        assert "≤" not in path.read_text(encoding="utf-8"), path.name


def test_the_message_carries_the_examples_of_its_step(monkeypatch, tmp_path):
    class Stop(Exception):
        pass

    seen: list[str] = []

    def call(message, *a, **kw):
        seen.append(message)
        raise Stop

    monkeypatch.setattr(agent, "_call_with_retry", call)
    with pytest.raises(Stop):
        agent.adapt(full(), steps_dir=tmp_path / "adapt_steps", stop_after="axe")
    assert "EXEMPLES (décisions passées de l'auteur)" in seen[0]
    assert agent.examples_for(agent.STEP_BY_NAME["axe"]).strip()[:60] in seen[0]


# ── the shared prompt ───────────────────────────────────────────────────────

def test_the_shared_prompt_asks_for_plain_words_and_one_idea():
    shared = (PROMPTS / "0_shared.md").read_text(encoding="utf-8")
    assert "Clarté" in shared
    for rule in ("une seule idée", "Un mot abstrait", "Une prudence par phrase", "Jamais de décor inventé"):
        assert rule in shared, rule


def test_the_shared_prompt_no_longer_asks_for_hedges_everywhere():
    shared = (PROMPTS / "0_shared.md").read_text(encoding="utf-8")
    assert "formule les risques avec « peut », « risque de »" not in shared


# ── two options saying the same thing ───────────────────────────────────────

def _option(oid: str, **fields) -> Option:
    return Option(id=oid, slot="a", reason="r", fields=fields)


def test_two_options_with_the_same_ideas_are_flagged_each_naming_the_other():
    a = _option("a", title="A", lever1="Regarder le parcours | La décision lit le chemin suivi en plus du résultat",
                lever2="Tenir compte du départ | Un résultat se lit selon les conditions d'obtention")
    b = _option("b", title="B", lever1="Regarder le parcours | La décision lit le chemin suivi, en plus du résultat",
                lever2="Tenir compte du départ | Le résultat se lit selon les conditions d'obtention")
    agent.similar_option_flags([a, b])
    assert any("option b" in f for f in a.flags) and any("option a" in f for f in b.flags)


def test_options_with_different_ideas_are_not_flagged():
    a = _option("a", title="A", lever1="Anonymiser la sélection | Un jury évalue des dossiers sans nom ni école",
                lever2="Aider avant l'effort | Des bourses égalisent l'accès avant le concours")
    b = _option("b", title="B", lever1="Tirer au sort les places | Parmi les candidats qualifiés, un tirage départage",
                lever2="Ouvrir plusieurs voies | Plusieurs entrées mènent au même poste")
    agent.similar_option_flags([a, b])
    assert a.flags == [] and b.flags == []


def test_the_reflex_and_the_title_do_not_count_in_the_comparison():
    a = _option("a", title="Même titre", lens="Logique", question="Qui décide ?", here="Le jury.",
                lever1="Anonymiser la sélection | Un jury évalue des dossiers")
    b = _option("b", title="Même titre", lens="Logique", question="Qui décide ?", here="Le jury.",
                lever1="Tirer au sort les places | Un tirage départage les candidats")
    agent.similar_option_flags([a, b])
    assert a.flags == [] and b.flags == []


# ── the author's corrections of the Aeon deck, as generation rules ──────────

def test_the_shared_prompt_carries_the_three_wording_rules():
    text = (PROMPTS / "0_shared.md").read_text(encoding="utf-8")
    assert "Une image ne sert que si la slide la présente" in text
    assert "Chaque phrase a un acteur ou un objet concret" in text
    assert "Une cause dit son mécanisme" in text
    assert "≤" not in text


@pytest.mark.parametrize("line", ["La décision lit le chemin suivi.", "Le résultat pèse sur les familles.",
                                  "Le critère juge le parcours."])
def test_an_abstract_subject_with_a_human_verb_is_a_hard_error(line):
    from tests.test_cadrage_v2_agent import hard
    assert any("sujet abstrait" in e.lower() or "verbe humain" in e.lower()
               for e in hard("resume", lead=line))


def test_the_same_wording_inside_a_quote_is_kept():
    from tests.test_cadrage_v2_agent import hard
    assert not any("verbe humain" in e.lower() for e in hard("resume", lead="Selon l'auteur : « la décision lit le chemin »."))


def test_a_concrete_subject_passes():
    from tests.test_cadrage_v2_agent import hard
    assert not any("verbe humain" in e.lower() for e in hard("resume", lead="Le jury lit le chemin suivi."))
