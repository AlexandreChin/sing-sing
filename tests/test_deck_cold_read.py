"""The cold read: what the model is given for slide k (slides 1…k and nothing else), the quote check, the file it writes, and the
CLI flag, with the model call faked."""
import asyncio
import re
from pathlib import Path

import pytest

import main
from tests.test_deck_review_stages import ARTICLE, deck, deck_dir  # noqa: F401  (fixtures)
from tools import deck_cold_read as cold
from tools import deck_critic as critic
from tools import deck_manifest as mf
from tools.deck_cold_read import Gap, build_message, quote_errors, run_cold_read
from tools.deck_view import view_deck


@pytest.fixture(scope="module")
def views(deck_dir):
    return critic.clean(view_deck(mf.load(deck_dir)))


class FakeRead:
    def __init__(self, views, bad_quote=False, silent=False):
        self.labels, self.messages, self.errors = [], {}, []
        self.first = {v.n: v.elements[0].text for v in views}
        self.bad, self.silent = bad_quote, silent

    def __call__(self, message, schema, validator, no_api=False, label="", system=None):
        self.labels.append(label)
        self.messages[label] = message
        n = int(label.split()[-1])
        gaps = [] if self.silent else [{"quote": "Texte introuvable" if self.bad else self.first[n], "kind": "terme", "severity": "bloquant", "why": "w"}]
        data = {"understood": f"Compris {n}", "gaps": gaps}
        self.errors += validator(data)
        return data


def _fake(monkeypatch, views, **kw):
    fake = FakeRead(views, **kw)
    monkeypatch.setattr(cold, "_call_with_retry", fake)
    return fake


def _slides_in(message: str) -> list[int]:
    return [int(n) for n in re.findall(r"^SLIDE (\d+)$", message, flags=re.M)]


def test_the_message_for_slide_k_holds_slides_one_to_k_and_never_a_later_one(views):
    for k in (0, 3, len(views) - 1):
        assert _slides_in(build_message(views, k)) == list(range(1, k + 2))


def test_the_reader_is_given_no_source_plan_purpose_or_file_name(views):
    msg = build_message(views, 4)
    assert "SLIDES ALREADY READ:" in msg and "SLIDE TO READ:" in msg
    for leak in ("CAROUSEL OUTLINE", "SOURCE MEDIA", "Purpose", "But :", ".html", "Notes du manifeste"):
        assert leak not in msg, leak
    assert ARTICLE[200:300] not in msg


def test_the_first_slide_is_read_with_nothing_before_it(views):
    assert "(none" in build_message(views, 0)


def test_the_prompt_types_no_character_cap():
    assert not re.search(r"≤\s*\d", Path("agent/prompts/deck_critic/cold_read.md").read_text(encoding="utf-8"))


def test_a_quote_that_is_not_on_the_slide_is_sent_back():
    assert quote_errors([Gap(quote="un texte absent", kind="terme", severity="mineur", why="w")], "le texte de la slide")
    assert quote_errors([Gap(quote="", kind="terme", severity="mineur", why="w")], "le texte de la slide")
    assert quote_errors([Gap(quote="texte de la", kind="lien", severity="mineur", why="w")], "le texte de la slide") == []


def test_one_call_per_slide_and_a_file_that_says_what_was_understood_and_guessed(deck, views, monkeypatch):
    fake = _fake(monkeypatch, views)
    res = run_cold_read(deck)
    text = res.path.read_text(encoding="utf-8")
    read = [v for v in views if not cold.is_fixed(v)]
    assert res.path == deck / "review" / "cold_read.md" and res.count == len(read) < len(views)
    assert sorted(fake.labels) == sorted(f"cold read slide {v.n}" for v in read) and not fake.errors
    assert all(f"Compris : Compris {v.n}" in text for v in read)
    assert text.count("**terme non défini · bloquant**") == len(read) and "Écarts relevés" in text
    assert "ne propose aucune correction" in text and "Suggestion" not in text


def test_a_gap_without_a_severity_is_refused():
    with pytest.raises(Exception):
        Gap(quote="q", kind="terme", why="w")
    with pytest.raises(Exception):
        Gap(quote="q", kind="terme", severity="grave", why="w")


def test_blocking_gaps_come_first_then_by_kind_and_the_tally_counts_each_level(views):
    gaps = [Gap(quote="a", kind="terme", severity="mineur", why="w1"), Gap(quote="b", kind="lien", severity="bloquant", why="w2"),
            Gap(quote="c", kind="idee", severity="mineur", why="w3"), Gap(quote="d", kind="phrase", severity="bloquant", why="w4")]
    text = cold.render("D", views[:1], [cold.SlideRead(understood="u", gaps=gaps)])
    order = [text.index(f"« {q} »") for q in "dbca"]     # blocking first (phrase before lien), then minor (idee before terme)
    assert order == sorted(order)
    assert "Écarts relevés : 4 (2 bloquants, 2 mineurs)" in text


def test_the_prompt_defines_both_severities():
    text = Path("agent/prompts/deck_critic/cold_read.md").read_text(encoding="utf-8")
    assert "`bloquant`" in text and "`mineur`" in text and "`severity`" in text


def test_the_call_to_action_slide_is_not_read_but_the_file_says_so(deck, views, monkeypatch):
    fake = _fake(monkeypatch, views)
    last = views[-1]
    assert cold.is_fixed(last) and last.file.endswith("_cta.html") and not any(cold.is_fixed(v) for v in views[:-1])
    text = run_cold_read(deck).path.read_text(encoding="utf-8")
    assert f"cold read slide {last.n}" not in fake.labels
    assert f"## Slide {last.n}" in text and "Non lue : slide fixe du gabarit" in text and f"Compris {last.n}" not in text


def test_the_prompt_tells_the_reader_which_lines_of_the_first_slide_are_fixed():
    text = Path("agent/prompts/deck_critic/cold_read.md").read_text(encoding="utf-8")
    assert "fixed elements of the template" in text and "source pill" in text and "signature of the article's author" in text


def test_a_deck_with_nothing_to_guess_says_so(deck, views, monkeypatch):
    _fake(monkeypatch, views, silent=True)
    res = run_cold_read(deck)
    assert res.count == 0 and "Écarts relevés : 0" in res.path.read_text(encoding="utf-8")


def test_a_bad_quote_is_reported_to_the_retry_loop(deck, views, monkeypatch):
    fake = _fake(monkeypatch, views, bad_quote=True)
    run_cold_read(deck)
    assert fake.errors and all("not on the slide text" in e for e in fake.errors)


def test_the_cold_read_changes_nothing_in_the_deck(deck, views, monkeypatch):
    before = {p.name: p.read_bytes() for p in (deck / "html").glob("*.html")}
    _fake(monkeypatch, views)
    run_cold_read(deck)
    assert before == {p.name: p.read_bytes() for p in (deck / "html").glob("*.html")}


def test_the_flag_runs_the_pass_and_does_not_combine_with_a_stage(deck, views, monkeypatch, capsys):
    _fake(monkeypatch, views)
    parser = main._build_parser()
    asyncio.run(main.cmd_review(parser.parse_args(["review", str(deck), "--cold-read"])))
    assert "écart(s) relevé(s)" in capsys.readouterr().out and (deck / "review" / "cold_read.md").exists()
    with pytest.raises(SystemExit) as e:
        asyncio.run(main.cmd_review(parser.parse_args(["review", str(deck), "--cold-read", "--stage", "1"])))
    assert e.value.code == 2
