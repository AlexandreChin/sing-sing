"""The nine-slide CADRAGE & LOGIQUE cascade: the step table, the rules that repair or flag an option, the fragments
that rebuild the approved deck (tests/fixtures/cadrage_v2_deck.json, the IMF article), the run with the model call
faked, and the older folders moved aside."""
import copy
import json
import re
from pathlib import Path

import pytest

from agent import cadrage_adapt_agent as agent
from agent.carousel_steps.steps import Option
from models.cadrage_presentation import CadragePresentation
from tests._carousel_steps_fixtures import full

DECK = json.loads(Path("tests/fixtures/cadrage_v2_deck.json").read_text(encoding="utf-8"))
ARTICLE = Path("samples/articles/imf_requilibrer_ia/article.txt").read_text(encoding="utf-8")
PROMPTS = Path("agent/prompts/cadrage_steps")
PLAN = Path("tests/fixtures/cadrage_plan_dette.md").read_text(encoding="utf-8")


def _with_plan(tmp_path: Path, text: str = PLAN) -> None:
    """The author's plan, beside the step folder: the run writes none of its own once it is there."""
    (tmp_path / "plan.md").write_text(text, encoding="utf-8")


def _note(n: dict | None) -> str:
    return f"{'remarque' if n['kind'] == 'remark' else 'source'} | {n['text']}" if n else ""


def _reflex(r: dict) -> dict:
    return {"lens": r["lens"], "question": r["question"], "here": r["here"]}


def option_fields(deck: dict) -> dict[str, dict]:
    """Each step's flat option fields, cut from the finished deck."""
    r, lg, m, s, li, lv, b, h = (deck[k] for k in ("resume", "logique", "moment", "solution", "limites",
                                                    "leviers", "boussole", "hook"))
    rows = lambda items, n: {f"row{i}": (f"{items[i - 1]['label']} | {items[i - 1]['text']}" if i <= len(items) else "")   # noqa: E731
                             for i in range(1, n + 1)}
    prem = b.get("premise") or {}
    return {
        "axe": {**deck["axe"]},
        "resume": {"title": r["title"], "lead": r["lead"], **rows(r["rows"], 4), **_reflex(r["reflex"])},
        "logique": {"title": lg["title"], "lead": lg["lead"],
                    **{f"card{i}": f"{c['tag']} | {c['claim']} | {c['clue']}" for i, c in enumerate(lg["cards"], 1)},
                    **_reflex(lg["reflex"])},
        "moment": {"title": m["title"], "lead": m["lead"], "quote": m["quote"], "reading": m["reading"], **_reflex(m["reflex"])},
        "solution": {"title": s["title"], "lead": s["lead"], **rows(s["rows"], 5), **_reflex(s["reflex"])},
        "limites": {"title": li["title"], "lead": li["lead"],
                    **{f"card{i}": f"{c['claim']} | {c['detail']} | {c['clue']}" for i, c in enumerate(li["cards"], 1)},
                    **_reflex(li["reflex"])},
        "leviers": {"title": lv["title"], "lead": lv["lead"],
                    **{f"lever{i}": f"{x['title']} | {x['detail']}" for i, x in enumerate(lv["levers"], 1)},
                    **{f"lever{i}_note": _note(x.get("note")) for i, x in enumerate(lv["levers"], 1)},
                    **_reflex(lv["reflex"])},
        "boussole": {"title": b["title"], "lead": b["lead"], "pole1": b["pole1"], "pole2": b["pole2"],
                     **{f"{k}{i}": o[k] for i, o in enumerate(b["options"], 1) for k in ("question", "pro", "con")},
                     "premise_title": prem.get("title", ""), "premise_text": prem.get("text", ""),
                     "premise_reading": prem.get("reading", ""), "premise_label": prem.get("label", "")},
        "hook": {k: h.get(k, "") for k in ("title", "signature", "article_title", "article_ref", "tagline")},
        "writing": {"caption": deck["caption"]},
    }


FIELDS = option_fields(DECK)


def opt(step: str, **changes) -> Option:
    return Option(id="a", slot="a", reason="", fields={**FIELDS[step], **changes})


def hard(step, article=None, fragments=None, **changes):
    return agent.field_errors(step, {**FIELDS[step], **changes}, fragments or {}, article)[0]


def flags(step, fragments=None, **changes):
    return agent.field_errors(step, {**FIELDS[step], **changes}, fragments or {}, None)[1]


# ── the step table and the prompts ──────────────────────────────────────────

def test_the_nine_steps_come_in_slide_order_after_the_axe():
    assert agent.STEP_NAMES == ["axe", "resume", "logique", "moment", "solution", "limites", "leviers", "boussole", "hook"]
    assert [s.n for s in agent.STEPS] == list(range(1, 11)) and agent.STEPS[-1].name == "writing"


def test_every_step_has_its_prompt():
    for s in agent.STEPS:
        assert (PROMPTS / f"{s.n}_{s.name}.md").exists(), s.name


def test_the_shared_prompt_lists_every_step():
    shared = (PROMPTS / "0_shared.md").read_text(encoding="utf-8")
    for name in ("L'axe", "Le résumé", "La logique", "Le moment", "La solution", "Les limites", "Les leviers",
                 "La boussole", "L'accroche", "La rédaction"):
        assert name in shared, name
    assert "Dix étapes" in shared and "9 slides" in shared


def test_the_shared_prompt_tells_every_step_how_to_use_the_plan():
    shared = (PROMPTS / "0_shared.md").read_text(encoding="utf-8")
    for rule in ("Écris POUR la ligne de ta slide", "Ne reprends jamais l'idée qu'une autre slide porte",
                 "Reprends ce que la ligne précédente te passe", "Garde le degré de certitude du média", "Question finale"):
        assert rule in shared, rule


def test_a_prompt_never_types_a_cap():
    """Every cap is written `{{cap:step.field}}` and filled from the rules, so a prompt cannot drift from them."""
    for path in PROMPTS.glob("*.md"):
        assert not re.search(r"≤\s*\d", path.read_text(encoding="utf-8")), path.name


def test_every_cap_a_prompt_names_exists():
    caps = agent.prompt_caps()
    for path in PROMPTS.glob("*.md"):
        for name in agent._CAP.findall(path.read_text(encoding="utf-8")):
            assert name in caps, (path.name, name)


def test_the_prompts_are_filled_with_the_caps():
    text = agent._prompt(agent.STEP_BY_NAME["resume"])
    assert "{{cap" not in text and str(agent._PART_CAPS[("resume", "row")][1]) in text


# ── fragments and assembly ──────────────────────────────────────────────────

def test_fragments_rebuild_the_deck():
    frags = {s.name: agent.to_fragment(s, opt(s.name)) for s in agent.STEPS}
    pres = CadragePresentation.model_validate(agent.assemble(frags))
    want = CadragePresentation.model_validate(DECK)
    assert pres.is_v2 and _no_icons(pres.model_dump()) == _no_icons(want.model_dump())


def _no_icons(value):
    """The fixture names the icons the renderer gives by default; the agent leaves them to it."""
    if isinstance(value, dict):
        return {k: _no_icons(v) for k, v in value.items() if k != "icon"}
    return [_no_icons(v) for v in value] if isinstance(value, list) else value


def test_an_empty_fifth_row_or_note_is_left_out():
    frag = agent.to_fragment(agent.STEP_BY_NAME["solution"], opt("solution", row5=""))
    assert len(frag["solution"]["rows"]) == 4
    frag = agent.to_fragment(agent.STEP_BY_NAME["leviers"], opt("leviers"))
    assert [("note" in x) for x in frag["leviers"]["levers"]] == [False, False, True]


def test_a_deck_without_a_premise_has_no_premise_block():
    frag = agent.to_fragment(agent.STEP_BY_NAME["boussole"],
                             opt("boussole", premise_title="", premise_text="", premise_reading=""))
    assert "premise" not in frag["boussole"]


def test_the_axe_fragment_keeps_the_premise():
    frag = agent.to_fragment(agent.STEP_BY_NAME["axe"], opt("axe"))
    assert frag["axe"]["premise"] == DECK["axe"]["premise"]


# ── hard rules ──────────────────────────────────────────────────────────────

def test_the_approved_deck_breaks_no_hard_rule_and_no_flag():
    done: dict[str, dict] = {}
    for s in agent.STEPS:
        h, f = agent.field_errors(s.name, FIELDS[s.name], done, ARTICLE)
        assert h == [] and f == [], (s.name, h, f)
        done[s.name] = agent.to_fragment(s, opt(s.name))


def test_the_axe_needs_four_fields_and_two_distinct_positions_but_no_premise():
    assert hard("axe") == [] and hard("axe", premise="") == []
    assert any("position2" in e for e in hard("axe", position2=FIELDS["axe"]["position1"]))
    assert any("title" in e and "empty" in e for e in hard("axe", title=""))


def test_a_cap_is_hard_in_characters_without_the_gold_marks():
    cap = agent._CAPS[("resume", "title")]
    assert any("resume.title" in e for e in hard("resume", title="x" * (cap + 1)))
    assert hard("resume", title="**" + "x" * cap + "**") == []
    assert any("limites.lead" in e for e in hard("limites", lead="mot " * 31))


def test_a_part_of_a_row_or_a_card_has_its_own_cap():
    assert any("row1" in e and "part 1" in e for e in hard("resume", row1="x" * 21 + " | texte"))
    assert any("card1" in e and "part 3" in e for e in hard("limites", card1="a | b | " + "x" * 126))


def test_two_tall_limits_cards_leave_no_room():
    tall = "x " * 28 + "| " + "y " * 33 + "| " + "z " * 25
    errors = hard("limites", card1=tall, card2=tall)
    assert any("no room" in e for e in errors)
    assert not any("no room" in e for e in hard("limites"))      # the approved pair: one short card, one tall


def test_a_fifth_solution_row_leaves_room_for_three_long_rows_only():
    long = "Un libellé assez long | " + "mot " * 15
    short = "Court | un texte court"
    assert hard("solution", row1=long, row2=long, row3=long, row4=short, row5=short) == []
    assert any("no room" in e for e in hard("solution", row1=long, row2=long, row3=long, row4=long, row5=short))
    assert hard("solution", row1=long, row2=long, row3=long, row4=long, row5="") == []      # four rows: room for all


def test_a_row_a_card_a_lever_need_all_their_parts():
    assert any("row2" in e for e in hard("resume", row2="Le constat"))
    assert any("card2" in e for e in hard("logique", card2="Pourquoi | une phrase"))
    assert any("card1" in e for e in hard("limites", card1="Une limite | détail"))
    assert any("lever1" in e for e in hard("leviers", lever1="Négocier"))


def test_four_rows_of_the_resume_and_the_solution_are_required_but_not_the_fifth():
    assert any("row4 is empty" in e for e in hard("resume", row4=""))
    assert any("row4 is empty" in e for e in hard("solution", row4=""))
    assert hard("solution", row5="") == []


def test_a_lever_note_is_typed_and_only_one_is_allowed():
    assert any("lever3_note" in e for e in hard("leviers", lever3_note="Existe déjà : l'OIT"))
    assert any("one note" in e for e in hard("leviers", lever1_note="source | **OIT** : la part des salaires"))
    assert hard("leviers", lever3_note="") == []


def test_the_reflex_is_complete_with_a_known_lens_and_a_question():
    for step in ("resume", "logique", "moment", "solution", "limites", "leviers"):
        assert any(f"{step}.lens is empty" in e for e in hard(step, lens=""))
        assert any("lens must be" in e for e in hard(step, lens="Biais"))
        assert any("must end with" in e for e in hard(step, question="Qu'est-ce que cela change"))
        assert any("here is empty" in e for e in hard(step, here=""))
    assert any("capital" in e for e in hard("resume", here="le constat se mesure."))
    assert hard("leviers", lens="Qui agit") == []


def test_the_moment_quote_and_the_hook_title_are_the_authors_words():
    assert hard("moment", ARTICLE) == [] and hard("hook", ARTICLE) == []
    assert any("word for word" in e for e in hard("moment", ARTICLE, quote="Une phrase que l'article ne contient pas."))
    assert any("word for word" in e for e in hard("hook", ARTICLE, title="L'IA doit servir tout le monde."))


def test_an_ellipsis_lets_a_quote_skip_a_passage():
    quote = DECK["moment"]["quote"].split(" car elle")[0].rstrip() + " … " + "déplacer le travail"
    assert agent._in_source(quote, ARTICLE)
    assert not agent._in_source("inventé … déplacer le travail", ARTICLE)


def test_the_verbatim_check_waits_for_the_source():
    assert hard("moment", None, quote="Une phrase quelconque.") == []


def test_the_hook_tagline_is_on_two_lines_and_the_first_signature_is_required():
    assert any("two lines" in e for e in hard("hook", tagline="L'argument, ses angles morts : **à vous de trancher**."))
    assert any("signature is empty" in e for e in hard("hook", signature=""))
    assert hard("hook", article_ref="") == []


def test_the_premise_block_goes_whole_or_not_at_all():
    assert any("go together" in e for e in hard("boussole", premise_text=""))
    assert any("premise block" in e for e in hard("boussole", premise_title="", premise_text=""))
    assert hard("boussole", premise_title="", premise_text="", premise_reading="", premise_label="") == []
    assert hard("boussole", premise_reading="") == []


def test_the_premise_label_is_optional_capped_and_goes_with_the_block():
    assert hard("boussole", premise_label="") == []
    assert hard("boussole", premise_label="Le devoir de justice, ou le marché ?") == []
    assert any("premise_label" in e for e in hard("boussole", premise_label="x" * 39))
    assert any("premise block" in e for e in hard("boussole", premise_title="", premise_text="", premise_reading="",
                                                  premise_label="Une autre ligne"))
    frag = agent.to_fragment(agent.STEP_BY_NAME["boussole"], opt("boussole", premise_label="Une autre ligne"))
    assert frag["boussole"]["premise"]["label"] == "Une autre ligne"


def test_the_deck_never_says_nous_outside_a_quotation():
    assert any("nous" in e.lower() for e in hard("resume", lead="Nous avons lu l'article."))
    assert any("notre" in e.lower() for e in hard("limites", lead="Notre lecture de la solution."))
    assert hard("resume", lead="L'auteur écrit : « nous devons agir ». Il **propose**.") == []
    assert hard("moment", quote="nous devons agir") == []      # the author's own words


def test_an_accusing_word_is_hard_unless_quoted():
    assert any("accusing" in e for e in hard("limites", lead="Un discours trompeur sur les gains."))
    assert hard("limites", lead="L'auteur évoque un « mensonge » collectif.") == []


def test_the_caption_needs_four_hashtags_and_a_length():
    assert hard("writing") == []
    assert any("hashtag" in e for e in hard("writing", caption=DECK["caption"].replace("#IA", "")))
    assert any("words" in e for e in hard("writing", caption="Trop court. #a #b #c #d"))


# ── flags ───────────────────────────────────────────────────────────────────

def _fragments_until(step: str) -> dict:
    out = {}
    for s in agent.STEPS:
        if s.name == step:
            break
        out[s.name] = agent.to_fragment(s, opt(s.name))
    return out


def test_a_reflex_question_that_repeats_an_earlier_one_is_flagged_not_blocked():
    fr = _fragments_until("solution")
    same = DECK["resume"]["reflex"]["question"]
    assert hard("solution", fragments=fr, question=same) == []
    assert any("repeats the reflex of resume" in f for f in flags("solution", fr, question=same))


def test_a_lens_already_on_two_slides_is_flagged_not_blocked():
    fr = _fragments_until("limites")      # « Causalité » is already the lens of the moment and of the solution
    assert hard("limites", fragments=fr, lens="Causalité") == []
    assert any("already the lens of two slides" in f for f in flags("limites", fr, lens="Causalité"))
    assert not any("lens" in f for f in flags("limites", fr))     # twice is allowed


def test_a_clue_that_concludes_is_flagged_not_blocked():
    card = "Le point de départ | L'automatisation remplace du travail. | Cela prouve que le travail disparaît."
    assert hard("logique", card1=card) == []
    assert any("reads as a conclusion" in f for f in flags("logique", card1=card))


_AEON_CLAIM = "L'essai ne dit rien de **l'effort** à conditions égales | Dans les mêmes conditions, l'effort peut différer : l'essai n'en dit rien | "
_AEON_PAY = "Sans mérite, qui décide de qui est **payé ou promu** ? | L'essai propose du soutien, pas de règle de paie ni de promotion | "


def test_a_limites_clue_of_the_same_theme_but_not_of_the_detail_is_flagged():
    old = _AEON_CLAIM + "**Insee** : enquêtes sur les parcours scolaires et professionnels selon le milieu d'origine"
    assert hard("limites", card1=old) == []
    assert any("shares no word with the claim" in f for f in flags("limites", card1=old))


def test_a_limites_clue_that_checks_the_detail_is_not_flagged():
    for card in (_AEON_CLAIM + "**Études sur les fratries** : à famille égale, frères et sœurs aux parcours différents",
                 _AEON_PAY + "**Edward Lazear** : « Performance Pay and Productivity » (2000), l'effet de la paie à la performance"):
        assert not any("clue" in f for f in flags("limites", card1=card))


def test_a_limites_clue_narrower_than_its_claim_is_flagged():
    card = _AEON_PAY + "**Cour des comptes** : dispositifs de rémunération et de promotion dans le service public"
    assert any("narrower than the claim" in f and "service public" in f for f in flags("limites", card1=card))
    wide = "Sans mérite, qui décide du **service public** payé ? | Le détail dit la paie. | **Cour des comptes** : la paie dans le service public"
    assert not any("narrower" in f for f in flags("limites", card1=wide))     # the claim carries the word itself


def test_the_clue_check_is_for_limites_only():
    """A logique clue is the media's landmark for the step, not a source to check: it may share no word with its claim."""
    card = "Le point de départ | L'automatisation remplace du travail. | **Effet d'entraînement** : la thèse des techno-optimistes."
    assert not any("shares no word" in f for f in flags("logique", card1=card))


def test_two_clues_that_say_the_same_thing_are_flagged():
    a = "Le point de départ | Une phrase. | **Caisses automatiques** : moins de caissiers, pas d'embauche."
    b = "Pourquoi | Une autre phrase. | **Caisses automatiques** : moins de caissiers, pas d'embauche."
    assert any("say the same thing" in f for f in flags("logique", card1=a, card2=b))


def test_an_off_axis_lead_is_flagged_not_blocked():
    fr = {"axe": {"axe": FIELDS["axe"]}}
    assert any("shares no key word with the axis" in f
               for f in flags("limites", fr, lead="Les pandas géants mangent du bambou."))
    assert not any("axis" in f for f in flags("limites", fr))


# ── the run, the model call faked ───────────────────────────────────────────

class FakeCalls:
    def __init__(self):
        self.labels, self.errors = [], {}

    def __call__(self, user_message, schema, validator, no_api=False, label="", system=None):
        self.labels.append(label)
        if label == "plan":
            self.errors[label] = validator({"plan": PLAN})
            return {"plan": PLAN}
        fields = copy.deepcopy(FIELDS[label])
        data = ({"options": [{**fields, "reason": "r"}, {**fields, "reason": "r2"}, {**fields, "reason": "r3"}],
                 "recommended": [0]} if label != "writing" else fields)
        self.errors[label] = validator(data)
        return data


@pytest.fixture
def fake(monkeypatch):
    calls = FakeCalls()
    monkeypatch.setattr(agent, "_call_with_retry", calls)
    return calls


def test_unattended_runs_ten_steps_and_rebuilds_the_deck(fake, tmp_path):
    _with_plan(tmp_path)
    pres = agent.adapt(full(), steps_dir=tmp_path / "adapt_steps", article_text=ARTICLE)
    assert fake.labels == [s.name for s in agent.STEPS]
    assert all(e == [] for e in fake.errors.values())
    assert pres.is_v2 and _no_icons(pres.model_dump()) == _no_icons(CadragePresentation.model_validate(DECK).model_dump())


def test_guided_pauses_at_the_axe(fake, tmp_path, capsys):
    assert agent.adapt(full(), steps_dir=tmp_path / "adapt_steps", guided=True) is None
    assert fake.labels == ["axe"]
    assert agent.pending_step(tmp_path / "adapt_steps") == "axe"
    assert "[axe]" in capsys.readouterr().out


def test_a_pick_then_a_fix_rewrites_one_field_without_regenerating(fake, tmp_path):
    _with_plan(tmp_path)
    steps = tmp_path / "adapt_steps"
    agent.adapt(full(), steps_dir=steps)
    before = list(fake.labels)
    agent.fix(full(), steps, "limites.card1", "Une autre limite | Un détail | **OCDE** : la part des salaires")
    assert fake.labels == before
    pres = agent.adapt(full(), steps_dir=steps)
    assert fake.labels == before                      # the later steps were re-stamped, not rerun
    assert pres.limites.cards[0].claim == "Une autre limite"


def test_fix_reaches_the_axe_and_the_reflex(fake, tmp_path):
    _with_plan(tmp_path)
    steps = tmp_path / "adapt_steps"
    agent.adapt(full(), steps_dir=steps)
    before = list(fake.labels)
    agent.fix(full(), steps, "axe.premise", "Les gains doivent être partagés équitablement.")
    agent.fix(full(), steps, "moment.question", "Qui profite de ce que la caisse fait économiser ?")
    assert fake.labels == before
    pres = agent.adapt(full(), steps_dir=steps)
    assert pres.axe.premise.endswith("équitablement.") and pres.moment.reflex.question.startswith("Qui profite")


def test_a_later_step_receives_the_axe(fake, tmp_path, monkeypatch):
    _with_plan(tmp_path)
    messages = []
    monkeypatch.setattr(agent, "_call_with_retry",
                        lambda msg, *a, **kw: messages.append(msg) or fake(msg, *a, **kw))
    agent.adapt(full(), steps_dir=tmp_path / "adapt_steps", stop_after="resume")
    assert FIELDS["axe"]["position2"] in messages[1].split("CHOIX FIXÉS (ne les réécris pas) :")[1]


def test_the_message_carries_the_filled_caps(fake, tmp_path, monkeypatch):
    messages = []
    monkeypatch.setattr(agent, "_call_with_retry",
                        lambda msg, *a, **kw: messages.append(msg) or fake(msg, *a, **kw))
    agent.adapt(full(), steps_dir=tmp_path / "adapt_steps", stop_after="axe")
    assert "{{cap" not in messages[0] and f"≤{agent._CAPS[('axe', 'variable')]}" in messages[0]


def test_choose_refuses_a_step_without_options(fake, tmp_path):
    with pytest.raises(agent.ChoiceError):
        agent.choose(full(), tmp_path / "adapt_steps", "writing", ["a"], {})


def test_fix_names_a_known_field(fake, tmp_path):
    with pytest.raises(agent.ChoiceError):
        agent.fix(full(), tmp_path / "adapt_steps", "invisible.statement", "x")


def test_every_option_field_can_be_fixed():
    for s in agent.STEPS[:-1]:
        for name in s.option_model.model_fields:
            assert f"{s.name}.{name}" in agent._FIELD_OWNER
    assert "caption" in agent._FIELD_OWNER


# ── older folders ───────────────────────────────────────────────────────────

def test_a_folder_of_the_seven_slide_cascade_is_moved_aside(tmp_path):
    steps = tmp_path / "adapt_steps"
    steps.mkdir()
    old = ["1_axe.json", "1_axe.sha256", "2_constat.json", "3_these.json", "4_angle_mort.json", "5_depassement.json",
           "6_boussole.json", "6_boussole.sha256", "7_hook.json", "8_writing.json"]
    for name in old:
        (steps / name).write_text("{}")
    agent._retire_legacy(steps)
    assert sorted(p.name for p in (steps / "stale_v1").iterdir()) == sorted(old)
    assert [p.name for p in steps.iterdir()] == ["stale_v1"]


def test_a_folder_from_before_the_axe_is_moved_aside(tmp_path):
    steps = tmp_path / "adapt_steps"
    steps.mkdir()
    for name in ("1_constat.json", "1_constat.sha256", "2_these.json", "7_writing.json"):
        (steps / name).write_text("{}")
    agent._retire_legacy(steps)
    assert sorted(p.name for p in (steps / "stale_legacy").iterdir()) == [
        "1_constat.json", "1_constat.sha256", "2_these.json", "7_writing.json"]


def test_a_nine_slide_folder_is_left_alone(fake, tmp_path):
    _with_plan(tmp_path)
    steps = tmp_path / "adapt_steps"
    agent.adapt(full(), steps_dir=steps)
    before = sorted(p.name for p in steps.iterdir())
    agent._retire_legacy(steps)
    assert sorted(p.name for p in steps.iterdir()) == before


def test_a_seven_slide_folder_regenerates_from_the_axe(fake, tmp_path):
    steps = tmp_path / "adapt_steps"
    steps.mkdir()
    (steps / "1_axe.json").write_text("{}")
    (steps / "2_constat.json").write_text("{}")
    assert agent.adapt(full(), steps_dir=steps, guided=True) is None
    assert fake.labels == ["axe"]
    assert (steps / "stale_v1" / "2_constat.json").exists()


def test_a_picked_step_is_not_compared_with_its_own_reflex():
    fr = {**_fragments_until("solution"), "solution": agent.to_fragment(agent.STEP_BY_NAME["solution"], opt("solution"))}
    assert not any("repeats the reflex" in f for f in flags("solution", fr))


# ── the plan: written after the axe, read before every other step ──────────

def test_an_unattended_run_writes_the_plan_after_the_axe_and_stops(fake, tmp_path, capsys):
    steps = tmp_path / "adapt_steps"
    assert agent.adapt(full(), steps_dir=steps, article_text=ARTICLE) is None
    assert fake.labels == ["axe", "plan"]
    assert (tmp_path / "plan.md").read_text(encoding="utf-8").strip() == PLAN.strip()
    assert not (steps / "2_resume.json").exists()
    assert "Awaiting the plan" in capsys.readouterr().err


def test_a_guided_run_writes_the_plan_once_the_axe_is_picked_and_stops(fake, tmp_path, capsys):
    steps = tmp_path / "adapt_steps"
    assert agent.adapt(full(), steps_dir=steps, guided=True, article_text=ARTICLE) is None
    assert fake.labels == ["axe"] and not (tmp_path / "plan.md").exists()      # the axe awaits its pick first
    agent.choose(full(), steps, "axe", ["a"], {}, article_text=ARTICLE)
    assert agent.adapt(full(), steps_dir=steps, guided=True, article_text=ARTICLE) is None
    assert fake.labels == ["axe", "plan"] and (tmp_path / "plan.md").exists()
    assert "Awaiting the plan" in capsys.readouterr().err
    assert not (steps / "2_resume.json").exists()


def test_a_rerun_with_the_plan_present_goes_on_and_writes_no_new_plan(fake, tmp_path):
    steps = tmp_path / "adapt_steps"
    agent.adapt(full(), steps_dir=steps, stop_after="axe", article_text=ARTICLE)
    (tmp_path / "plan.md").write_text(PLAN, encoding="utf-8")
    pres = agent.adapt(full(), steps_dir=steps, article_text=ARTICLE)
    assert pres is not None and "plan" not in fake.labels
    assert fake.labels[:2] == ["axe", "resume"]


def test_an_empty_plan_is_written_again(fake, tmp_path):
    steps = tmp_path / "adapt_steps"
    (tmp_path / "plan.md").write_text("  \n", encoding="utf-8")
    assert agent.adapt(full(), steps_dir=steps) is None
    assert fake.labels == ["axe", "plan"] and (tmp_path / "plan.md").read_text(encoding="utf-8").strip()


def test_a_later_step_receives_the_plan_as_text(fake, tmp_path, monkeypatch):
    _with_plan(tmp_path)
    messages = []
    monkeypatch.setattr(agent, "_call_with_retry",
                        lambda msg, *a, **kw: messages.append(msg) or fake(msg, *a, **kw))
    agent.adapt(full(), steps_dir=tmp_path / "adapt_steps", stop_after="resume")
    axe_message, resume_message = messages
    assert "PLAN (fixé par l'auteur" not in axe_message
    assert "PLAN (fixé par l'auteur" in resume_message and PLAN.strip() in resume_message
    chosen = resume_message.split("CHOIX FIXÉS (ne les réécris pas) :")[1].split("PLAN (fixé")[0]
    assert '"plan"' not in chosen


def test_an_edited_plan_reruns_the_later_steps_and_keeps_the_axe(fake, tmp_path):
    _with_plan(tmp_path)
    steps = tmp_path / "adapt_steps"
    agent.adapt(full(), steps_dir=steps, stop_after="resume")
    assert fake.labels == ["axe", "resume"]
    (tmp_path / "plan.md").write_text(PLAN.replace("Dette pour des projets communs", "Dette pour investir"),
                                      encoding="utf-8")
    agent.adapt(full(), steps_dir=steps, stop_after="resume")
    assert fake.labels == ["axe", "resume", "resume"]
    assert any(p.name.startswith("stale_") for p in steps.iterdir())


def test_the_same_plan_reruns_nothing(fake, tmp_path):
    _with_plan(tmp_path)
    steps = tmp_path / "adapt_steps"
    agent.adapt(full(), steps_dir=steps)
    agent.adapt(full(), steps_dir=steps)
    assert fake.labels == [s.name for s in agent.STEPS]


def test_choose_refuses_a_step_after_the_axe_when_there_is_no_plan(fake, tmp_path):
    steps = tmp_path / "adapt_steps"
    agent.adapt(full(), steps_dir=steps, stop_after="axe")
    with pytest.raises(agent.ChoiceError, match="no plan"):
        agent.choose(full(), steps, "resume", ["a"], {})


def test_with_no_folder_the_plan_is_generated_and_used(fake):
    pres = agent.adapt(full(), article_text=ARTICLE)
    assert pres is not None and fake.labels[:3] == ["axe", "plan", "resume"]


# ── wording the author refuses: a number reference, a recurring formula, a lever's limit, a generic tag ──

def test_a_card_step_or_slide_is_never_cited_by_its_number():
    for text in ("Dans la carte 2, cherchez le mot.", "L'étape 2 suppose un effort.", "Voir la slide 5.", "À la carte 3 : un chiffre."):
        assert any("by its number" in e for e in hard("moment", here=text)), text
    assert not any("by its number" in e for e in hard("moment", here="Regardez la période (2017-2025)."))


def test_a_recurring_formula_is_refused_outside_quotes_and_allowed_inside():
    assert any("argument en petit" in e for e in hard("moment", reading="**C'est l'argument en petit** : le déficit vient des recettes."))
    assert any("portent sur la manière" in e for e in hard("boussole", premise_text="Ces arguments portent sur la manière. Si le gain suit, la dette monte."))
    assert any("rien n'y oblige" in e for e in hard("leviers", here="Tous trois reposent sur l'accord : rien n'y oblige."))
    assert not any("argument en petit" in e for e in hard("moment", reading="Le texte dit : « c'est l'argument en petit »."))


def test_the_media_own_words_are_not_checked_for_formulas():
    assert not any("uses" in e for e in hard("moment", quote="Ces arguments portent sur la manière."))
    assert not any("uses" in e for e in hard("hook", title="Rien ne les impose."))


def test_a_lever_says_how_it_acts_never_its_limit():
    assert any("never its limit" in e for e in hard("leviers", lever1="Un comité | Cadre la dette. Dépend de son mandat."))
    assert any("never its limit" in e for e in hard("leviers", lever2="Une règle | Fixe un plafond, mais bride les projets."))
    assert any("never its limit" in e for e in hard("leviers", lever3="Une revoyure | Révise le rythme ; suppose un accord."))
    assert not any("never its limit" in e for e in hard("leviers", lever1="Un comité | Un comité indépendant fixe chaque année le plafond de dette."))


def test_a_generic_card_tag_is_flagged_not_blocked():
    card = "Le **mécanisme** | L'écart se creuse. | **2017** : un chiffre."
    assert hard("logique", card1=card) == [] or not any("generic" in e for e in hard("logique", card1=card))
    assert any("generic role" in f for f in flags("logique", card1=card))
    assert not any("generic role" in f for f in flags("logique", card1="L'**écart** de revenus | L'écart se creuse. | **2017** : un chiffre."))


# ── a reflex names something precise of its own slide, and asks what the slide does not show ──

def test_a_reflex_that_would_fit_any_article_is_refused():
    generic = dict(question="Qu'est-ce qui se vérifie, et qu'est-ce qui se choisit ?",
                   here="Le constat se mesure, l'explication est une lecture, la solution un choix.")
    assert any("generic" in e for e in hard("resume", **generic))


def test_a_reflex_that_names_a_figure_or_term_of_the_slide_passes():
    precise = dict(question="Que vérifier dans les profits, et que choisir ?",
                   here="La hausse des profits se vérifie ; égaliser l'imposition est un choix.")
    assert not any("generic" in e for e in hard("resume", **precise))


def test_a_question_restating_the_slide_is_flagged_not_blocked():
    fields = dict(quote="Un déficit plus élevé pousserait à de nouveaux efforts budgétaires.",
                  question="Un déficit plus élevé pousse-t-il à de nouveaux efforts budgétaires ?",
                  here="La phrase enchaîne un déficit plus élevé et de nouveaux efforts.")
    assert not any("restates" in e for e in hard("moment", **fields))
    assert any("restates what the slide already says" in f for f in flags("moment", **fields))
    asking = dict(fields, question="D'où vient le chiffre de ces efforts budgétaires ?")
    assert not any("restates" in f for f in flags("moment", **asking))


# ── the hook: a source line that says something, a promise that is a phrase ──

def test_the_article_title_may_not_repeat_the_hook_title():
    title = "**La dette** doit être un instrument au service de nos objectifs collectifs"
    assert any("repeats the hook title" in e for e in hard("hook", title=title,
               article_title="« La dette doit être un instrument au service de nos objectifs collectifs »"))
    assert not any("repeats" in e for e in hard("hook", title=title, article_title="Entretien avec Eric Heyer"))


def test_the_first_tagline_line_is_a_phrase_not_a_list_of_words():
    assert any("list of words" in e for e in hard("hook", tagline="Déficit, dette, investir :\n**à vous de trancher**."))
    assert not any("list of words" in e for e in hard("hook", tagline="Comprendre le risque d'engrenage :\n**à vous de trancher**."))


def test_the_summary_reflex_is_never_the_catch_all_lens():
    fields = dict(lens="Fait ou opinion", question="Que vérifier dans les profits, et que choisir ?",
                  here="La hausse des profits se vérifie ; égaliser l'imposition est un choix.")
    assert any("fits any summary" in e for e in hard("resume", **fields))
    assert not any("fits any summary" in e for e in hard("resume", **dict(fields, lens="Sources")))
    assert not any("fits any summary" in e for e in hard("logique", **fields))
