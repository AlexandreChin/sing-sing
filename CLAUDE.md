# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`sing-sing` is a Python 3.14 agent that analyzes news articles and turns the analysis into a publishable Instagram carousel. It runs a multi-step Claude analysis (via the Anthropic API, `claude-opus-4-6`), then adapts, trims, and renders the result into PNG slides.

## Commands

```bash
# Install / sync dependencies
uv add <package>
uv sync

# Full pipeline: analyze → adapt → extract → render
python main.py produce <article.txt> [--format instagram_carousel_optimized] [--no-api] [--render] [--instructions-file <path>] [--stop-after <step>] [--guided]

# The other carousel archetype, CADRAGE & LOGIQUE (9 slides, for opinion pieces) — same loop,
# steps: axe resume logique moment solution limites leviers boussole hook (then `writing`, no pause);
# after the axe the run writes <fmt_dir>/plan.md and stops: correct it by hand, then rerun the same command
python main.py produce <video.txt> --format cadrage_logique --guided [--no-api] [--render] [--medium …] [--title …] [--source …]

# The TEMPS LONG archetype (7 slides, for a position that the perspective of time helps analyse; steps: axe position tournants episodes lecture pieges hook, then `writing`, no pause)
python main.py produce <article.txt> --format temps_long --guided [--no-api] [--render] [--medium …] [--title …] [--source …]

# The ANATOMIE D'UN CHIFFRE archetype (6 slides, for a statistic, a poll, a ranking; steps: axe chiffres recit angle_mort lectures hook, then `writing`, no pause)
python main.py produce <article.txt> --format anatomie_chiffre --guided [--no-api] [--render] [--medium …] [--title …] [--source …]

# The TROIS REGARDS archetype (7 slides, for a large social phenomenon read through one discipline; steps: axe position prismes tensions hook, then `writing`, no pause)
python main.py produce <article.txt> --format trois_regards --guided [--no-api] [--render] [--medium …] [--title …] [--source …]
python main.py choose <fmt_dir> prismes --pick p1a,p2c,p3b          # one option per prism slot
python main.py choose <fmt_dir> prismes --more --prism <p1|p2|p3|prism-id> [--remark "…"]   # regenerate one prism only
python main.py fix    <fmt_dir> prismes.<slot>.<field> "<text>"     # e.g. prismes.p2.head1, prismes.p2.answer3, tensions.view2_3, position.card3

# Individual stages
python main.py analyze <article.txt> [--instructions "..."] [--instructions-file <path>]
python main.py adapt   <analysis.json>   [--format <fmt>] [--no-api] [--stop-after <step>] [--guided]
python main.py extract <analysis.json> <presentation.json> [--format <fmt>] [--render]
python main.py render  <extract.json> [<output_dir>] [--format <fmt>]

# Guided carousel adapt (steps: question enjeu idees moments contexte socle hook)
python main.py choose <fmt_dir> <step> --pick a,b [--edit ID=TEXT] [--reason "…"]   # or --more [--remark "…"]
python main.py fix    <fmt_dir> <field> "<text>"      # rewrite one deck field, no regeneration
# cadrage_logique only: `fix` then rebuilds adapt.json + extract.json and re-renders into <fmt_dir> (--no-render batches several
# fixes), and `choose`/`fix` run the cold reader on the slide (advisory ⚠, one call; --no-read skips it, --no-api for the local CLI)
python main.py locate <fmt_dir> "<quote>"             # cadrage_logique: the <step>.<field> that holds a passage of a slide
python main.py check  <extract.json> [--reader] [--no-api]

# Find source material (free-to-read French news feeds)
python main.py fetch                       # list latest candidates from every feed
python main.py fetch --list-sources        # the 13 feed slugs
python main.py fetch -s lapresse -s reporterre --limit 10
python main.py fetch <article-url>         # scrape into samples/articles/<slug>.txt

# Review a finished carousel — any archetype, or slides mixed from several (report only, nothing is changed)
python main.py review <deck folder | deck.md> [--source <article.txt>] [--rules-only] [--no-api] [--out <dir>]
python main.py review <deck folder> --write-manifest      # writes deck.md: edit it, then review it
python main.py review <deck folder | deck.md> --stage {1,2,3,4,5} [--source <article.txt>] [--no-api]   # staged review, global to detail: writes review/N_*.md to edit, then run the next stage
python main.py review <deck folder | deck.md> --cold-read [--no-api]   # a reader's pass: slides in swipe order, no source or plan; writes review/cold_read.md (what was understood, what had to be guessed)

# Utilities
python main.py simplify <analysis.json>              # reduce an existing carousel
python main.py validate <analysis.json>              # node-graph integrity checks
python main.py verify   <analysis.json> [--claim N]  # find sources for/against claims
python main.py graph    <analysis.json> [out.html]   # render the node graph
```

Always use `uv add` to install new packages — never `pip install`.

## Architecture

```
main.py                            CLI dispatcher for all subcommands
agent/
  full_analysis_agent.py           analyze_for_full_analysis — 9-step pipeline (steps/ 1–9), cached per step
  steps/step1_scan.py … step9_guide.py
  carousel_steps/                  steps.py / store.py / run.py — the 8 guided adapt steps (prompts/carousel_steps/)
  instagram_carousel_adapt_agent.py    adapt(): ArticleFullAnalysis → carousel presentation, assembled from the 8 guided steps
  instagram_carousel_simplify_agent.py simplify_carousel(): shrink an existing carousel
  newsletter_adapt_agent.py            adapt(): ArticleFullAnalysis → newsletter prose
  cadrage_adapt_agent.py               adapt() for cadrage_logique: its own guided steps (prompts/cadrage_steps/), choose/more/fix;
                                       writes plan.md after the axe (generate_plan) and stops until the author has corrected it
  temps_long_adapt_agent.py            adapt() for temps_long: its own guided steps (prompts/temps_long_steps/), choose/more/fix; write order per move
  temps_long_verify.py                 web check of the picked reference points (tournants, episodes)
  temps_long_deck_check.py             `check` for a temps_long deck: cross-slide rules
  anatomie_chiffre_adapt_agent.py      adapt() for anatomie_chiffre: its own guided steps (prompts/anatomie_chiffre_steps/), choose/more/fix
  trois_regards_adapt_agent.py         adapt() for trois_regards: its own guided steps (prompts/trois_regards_steps/), choose/more/fix; one pick per prism slot
  cadrage_pick_read.py                 the cold reader on one cadrage slide at each pick/fix (text from the step's fields, only the earlier slides, advisory ⚠)
  cadrage_pre_review.py                the pre-review of a rendered cadrage deck (rules + stage 4 reader, repairs, `locate`), run by `produce --render`
  tells.py                             the author's refused wording (ai_tells.yml): read by `review` and, for `hard: true` entries, by cadrage generation
  trois_regards_prisms.py              PRISMS: the 7 prisms (name, definition, lens icon)
  trois_regards_verify.py              web check of the sources named in the clues (indices) of the picked tensions grid
  media_trend_agent.py
  prompts/deck_critic/             slide.md / deck.md: the prompts of the carousel reviewer
extractors/
  registry.py                      FORMATS: format name → (adapt agent, extractor, renderer) modules
  instagram_carousel.py            extract(): trim to the 3 most-decisive review dimensions + 1 go_further (both carousel formats)
  newsletter.py                    extract(): passthrough → NewsletterDocument
  cadrage.py                       extract(): passthrough → CadrageDocument
  temps_long.py                    extract(): passthrough → TempsLongDocument
  anatomie_chiffre.py              extract(): passthrough → AnatomieChiffreDocument
  trois_regards.py                 extract(): passthrough → TroisRegardsDocument
renderer/
  instagram_carousel/              the carousel renderer + shared helpers:
    _shared.py                     _env / _weighted_quality / _LOGO_DATA_URL / TYPE_FR (shared)
    optimized.py                   10-slide optimized deck
    cadrage.py                     the CADRAGE & LOGIQUE renderer (templates/article_carousel_cadrage_v2/ for slides 1–8, the optimized CTA as slide 9; v1/ for older 7-slide decks)
    temps_long.py                  the TEMPS LONG renderer (templates/article_carousel_temps_long_v1/ for slides 2–6; slides 1 and 7 are the optimized hook and CTA)
    anatomie_chiffre.py            the ANATOMIE D'UN CHIFFRE renderer (templates/article_carousel_anatomie_chiffre_v1/ for slides 2–5, reusing the cadrage `_argument.css` and notes macro; slides 1 and 6 are the optimized hook and CTA)
    trois_regards.py               the TROIS REGARDS renderer (slide 2 is the temps_long `02_position.html`; templates/article_carousel_trois_regards_v1/ for slides 3–6 (the three « Le prisme … » slides, the tensions grid); slides 1 and 7 are the optimized hook and CTA)
    templates/article_carousel_optimized_v0/  Jinja2 templates → PNG slides (1080×1350)
  newsletter/                      newsletter renderer → Markdown + HTML (rich + email); dark brand
  shoot.py                         Playwright HTML → PNG (carousel slides)
models/
  full_analysis.py                 ArticleFullAnalysis (analysis schema)
  instagram_carousel_presentation.py  InstagramCarouselPresentation / Document
  newsletter_presentation.py       NewsletterPresentation / NewsletterDocument
  cadrage_presentation.py          CadragePresentation / CadrageDocument
  temps_long_presentation.py       TempsLongPresentation / TempsLongDocument
  anatomie_chiffre_presentation.py AnatomieChiffrePresentation / AnatomieChiffreDocument
  trois_regards_presentation.py    TroisRegardsPresentation / TroisRegardsDocument
tools/
  deck_manifest.py                 the Markdown manifest of a deck to review (deck.md) and the default one for a folder
  deck_view.py                     a rendered HTML slide as its elements in reading order (Playwright, no archetype knowledge)
  deck_critic.py                   `review`: rules + one model pass per slide + one for the deck → review.md / review.json
  deck_review_learn.py             `review <folder> --learn`: deletion rates per finding type across decks, draft ai_tells entries (report only)
  deck_review_stages.py            `review --stage N`: the five staged passes → review/N_*.md (prompts: agent/prompts/deck_critic/stage*.md)
  deck_cold_read.py                `review --cold-read`: slides read in swipe order, knowing only the slides already read → review/cold_read.md
  scrape.py, search.py, validate.py, verify.py, graph_generator.py
  feeds.py                         curated free FR news feeds → candidates / fetch
```

**Data flow (`produce`):** `analyze_for_full_analysis(text)` → `ArticleFullAnalysis` JSON → `adapt()` → presentation JSON → `extract()` → trimmed render document (`extract.json`) → `render_from_json()` → PNG slides.

**Carousel adapt, eight guided steps** (`agent/instagram_carousel_adapt_agent.py` assembles the deck;
`agent/carousel_steps/` — `steps.py` the step table, `store.py` files/stamps/log, `run.py` the
options, choices and `fix`; prompts in `agent/prompts/carousel_steps/`, with worked `examples/`).
Slide 8 is written first and everything is written toward it: `question` (« La question »), `enjeu`
(root issue), `idees` (the 3 `essentiel` claims), `moments` (the reading-beat pool, 3 selected),
`contexte` (the repères facts), `socle` (thesis, présupposés, objection), `hook`, then `writing`
(réflexes/answers, slides 2–3, sources, caption — no pause). Steps 1–7 each produce several
**options**, each with its text, a **reason** (↳) and a ★ recommended one; the author picks, edits
or asks for others. The deck rulebook is split in two (`split_rules`): **hard checks** make a generated
step repair itself, but on the author's own pick or rewrite they come back as ⚠ warnings (the author has
the last word; `choose` refuses only slot-rule violations); **editorial flags** are advisory (⚠ on an option, listed
under « editorial (advisory) » by `check`). Every choice, edit and reason is appended to
`<format>/choices.jsonl`; reusable corrections are promoted by hand to `prompts/carousel_steps/examples/`.
Each step gets the earlier ones as fixed context, the article text and only its slice of the analysis
(never review, ethics, blend, distill or guide). Steps are cached in `<format>/adapt_steps/` with an
input hash: a hand-edited or chosen step is kept and the later ones rerun.
- `--guided` stops at each step with no pick (options on stdout, the exact `choose` command on stderr);
  `choose <fmt_dir> <step> --pick a,b [--edit ID=TEXT] [--reason …]` or `--more [--remark …]`, then
  rerun. Without `--guided`, `adapt`/`produce` run unattended on the recommended picks;
  `--stop-after <step>` stops after any of steps 1–7 for review.
- `fix <fmt_dir> <field> "<text>"` rewrites one deck field and re-stamps the steps without regenerating.
- `check <extract.json> [--reader]` runs the hard checks and lists the flags; `--reader` adds the
  model-driven reader and fidelity passes. The skill `.claude/skills/carousel-guided/` drives the loop.
Fields no slide shows (watch_out, strengths, distill_points, payoff, interest, the
*_next_slide_hook…) are no longer produced; they stay in the model as empty defaults so older decks load.

**Reviewing a carousel (`review`, `tools/deck_critic.py`):** archetype-agnostic. It reads the rendered slides
(`html/NN_*.html`) through `tools/deck_view.py`, never the presentation JSON, so it works on any archetype and on decks
mixed from several. A deck folder gets a default manifest; `deck.md` (`# Deck: …`, `source: <article.txt>`, `language: fr`,
then `## 1. path/to/slide.html` each with an optional `purpose:` line and free notes) lets you order slides, pull them from
other decks and state each slide's job (otherwise the model infers it and the report says so). Checks without a model:
empty slide, leftover placeholder, a text repeated verbatim, a long « » passage absent from the source, and wording that reads as machine-written (`voice_findings`: a phrase or
structure from `agent/prompts/deck_critic/ai_tells.yml` — edit that file to add the ones you rewrite by hand —, too many
dashes on a slide, a reflex « A, B et C », the same sentence opening on three slides; « » passages are not judged, advisory
only), and how a slide is built (`echo_findings`: a word repeated by a label, a heading and a line of one slide; `layout_findings`: a slide without the line
under its title when most of the deck has one, or a title-to-line gap unlike the deck's; advisory) (`--rules-only` runs only these). The reader groups the lines of one
card or row (`group`, shown as « bloc N » to the model) and keeps each line's `bottom`. The model reads each slide (relevance to its purpose — a clue that supports its claim, a card header that fits its card, cards that follow one another —, accuracy against the source (a claim stronger than the source's is flagged and the passage cited), language, clarity (dangling references, unglossed terms, lines too thin to state a mechanism, a reflex question consistent with the slide's own title),
internal consistency (inside a block, no line contradicts or makes redundant another: a proposal beside a note saying it already exists),
repetition inside the slide, tone, naturalness — filler emphasis and rhetorical tics, `voice`) and then the whole deck (a verdict on every hand-over between consecutive slides — what slide N leaves to N+1 and whether N+1 takes it up, listed in the report under « Enchaînements entre slides »; value, flow, repetition across slides, rhythm and constructions repeated across slides, contradictions or a question on one slide that pre-empts another's, a verdict per criterion — seven, `voice` = « Naturel » —,
ranked recommendations). Every finding quotes the text it is about, and a quote that is not on the slide is sent back for
repair. The report (`review.md` + `review.json`, in French) has an overview, a verdict per criterion in words (never a
score), recommendations, and per slide what works / what can be improved / what is wrong. Report only. `--no-api` means
the local `claude` CLI, as everywhere else. Roughly one call per slide plus one.

**Staged review (`review --stage N`, `tools/deck_review_stages.py`):** the same reader (rendered HTML, any archetype), run from the
whole deck down to the wording instead of in one flat pass. Five stages (Goal, Flow, Content, Clarity, Wording; English names and prompts, findings written in the deck's language), launched in turn, each writing a file in `review/` beside
the deck: `1_goal.md` (the deck's goal in three elements — promesse, fil (the question it follows), arrivée —, inferred and shown with a
`Suggestion` line under each element to revise: one rewritten line, never alternatives; cap 3; promesse and arrivée start from a line of the deck quoted word for word with its place (checked by `goal_errors`), so their suggestion is a replacement to paste; the file says it sets the target and does not edit the deck: stage 2 checks the slides against it), `2_flow.md` (the
slide-sorter check: the model sees only each slide's **title and subtitle** and the confirmed goal, never the body text or the
source; it writes the story the titles tell, one `### N. Title` per slide with its role, and a `Suggestion` where the structure
breaks — retitle, remove, merge (attached to the first slide), move, add (`after:N`) —; it is the only stage that touches the list of
slides), `3_content.md` (per slide, up to 3 findings each (`Stage.slide_cap`): relevance, logic inside the slide, accuracy against the
source, links to the previous and next slides (both given as read-only context; the fix edits this slide's text), one
idea per slide (cut the second idea, never split: the list of slides is stage 2's), figures (a table of every figure of the deck and
its slides is built without a model and given to each call) and pruning (a shorter version keeping the key points); up to 3 problems and at most 1 improvement per slide, no quota (zero is the normal case); the file opens with a per-slide tally, lists the problems (`## À corriger`) then the optional improvements (`## Améliorations facultatives`, to delete as a whole if unwanted: what stays counts as accepted); one short extra call (`stage3_merge.md`) groups findings that ask for the same correction and the code keeps one, naming the other slides in its `Pourquoi`; stage 3 never judges whether a line is understandable), `4_clarity.md`
(the cold reader, `tools/deck_cold_read.py`: one independent call per slide, CTA slide skipped, the model given slides 1…k and nothing else — no source, plan, stage file or file name — and told to judge each slide as a first-time reader; each gap carries its suggestion in the same call, `fix: replace` (replacement text, which the code refuses if it holds a number or a proper name absent from the slide) or `fix: supply` (says which fact is missing and invents none; the author supplies it); `criterion: clarity`, label « Clarity », a blocking gap is « à corriger », a minor one an optional improvement; no cap; it runs on the deck as corrected after stage 3; it is not built as one multi-turn conversation because `agent/_base.py` has no multi-turn path), `5_wording.md`
(per slide, polish only, no source: language, repeated words, tone, naturalness, plus the voice, echo and layout checks; a rewrite never adds or
removes information, and a finding whose quote overlaps one in `3_content.md` or `4_clarity.md` is dropped by the code, the run says how many). At most
7 findings per file for stage 5. Stages 1–2 judge structure (`Actuel` / `Suggestion` / `Pourquoi`, no quote needed); stages 3–5 quote the passage
(`Pourquoi` / `Suggestion`). One suggestion per finding in every stage (never « ou », never « par exemple »); every slide is named
« slide N (Titre) » and every element by its place and a quote. The author decides by editing the file: keep a finding to accept it,
delete it to reject it, rewrite its `Suggestion` to modify it. There is no parser: stage N is given the files of stages 1…N-1 exactly
as they stand (a missing file of N-1 is refused). Rerunning a stage overwrites its file (the previous one is kept as
`N_*.previous.md`); changing an earlier stage means rerunning the later ones, which start fresh. The review never renders: after
editing the deck run `render` before the next stage. Each run also reports, from the previous stage's file, what the author kept, edited or deleted and which quoted findings are already applied to the deck or still pending (`tools/deck_review_decisions.py`: the generated copy of each file is kept in `review/.generated/`, decisions are appended once per generated version to `review/decisions.jsonl`, and `review <deck> --decisions` prints the tally per stage and criterion; the author's files are never modified). Every run prints the exact next command, and a ⚠ when the deck is unchanged
since the previous stage while that stage's file still holds findings (`review/deck_state.json` keeps a hash of the deck per stage; a
warning, never a refusal). The flat `review` is unchanged. Spec `docs/superpowers/specs/2026-12-03-staged-review-design.md`.
**A deck with a `plan.md`** (cadrage_logique) starts at stage 3: `--stage 1` and `--stage 2` are refused (the plan already settles goal and flow), and stage 3 reads the plan text in place of the files of stages 1–2 (`plan_text`, `earlier_context`). Without a plan all five stages run as above.
**Pre-review** (`agent/cadrage_pre_review.py`, run by `produce --render` for cadrage_logique, `--no-pre-review` skips it): once the deck is rendered, the rules/voice/echo/layout checks and the stage 4 reader run with no author decision. By default it only lists. With `--repair-pre-review`, each blocking gap with `fix: replace` whose quote is in exactly one field is applied through `fix` (a rewrite that breaks a hard rule is skipped), the deck is re-rendered and the changed slides are read again. It is opt-in because on the Aeon deck it did not reduce the blocking count (26 before, 26 after; the model writes replacements without knowing the field caps, and it flags the compass pro/con lines, whose ✓/✗ icons it cannot see). Gaps that need a fact (`supply`) and minor ones are never repaired. Everything left goes to `review/pre_review.md` with the ready `fix` command; the run prints the blocking count before and after. Advisory: a failure is reported, never raised.
**Learning from decisions** (`review <folder> --learn`, `tools/deck_review_learn.py`): `decisions.jsonl` also keeps each finding's quote, its suggestion and, when the author rewrote it, what they wrote instead. The report gives, per stage and criterion, in how many decks most findings were deleted (a type deleted in 4 of the last 5 decks, with at least 4 decks, would be demoted to a one-line note: **the filter is not switched on**) and drafts `ai_tells.yml` entries for a 3-word run quoted in two rewritten or deleted findings. Nothing is written or filtered.

**Cold read (`review <deck> --cold-read`, `tools/deck_cold_read.py`, prompt `agent/prompts/deck_critic/cold_read.md`):** a separate pass, not a numbered stage (stage 4 Clarity reuses the same reader and prompt, with `stage4_clarity.md` appended to ask for a suggestion per gap).
The slides are read in swipe order the way a reader meets them: for slide k the model is given slides 1…k and nothing else (no plan, no
source, no analysis, no review file, no later slide, no declared purpose or file name), so an idea used before it is introduced shows. It writes
`review/cold_read.md`: per slide what it understood, then the gaps (`terme`, `idee`, `lien`, `phrase`, `question`), each with a `severity`
(`bloquant` / `mineur`, required) and a quote that is checked to be on the slide; blocking gaps come first, then by kind. The template's
call-to-action slide (file `…_cta.html`) is not read, and the prompt tells the reader to accept the fixed lines of slide 1 (source pill,
signature, article card). It proposes no fix (it has neither the source nor the author's intent) and changes nothing; `--source` is
ignored and it does not combine with `--stage`. One call per slide, four at a time. The standalone command shows the raw gaps and nothing reads `cold_read.md`. Older review folders keep their old names and are not migrated.

**Instructions (editorial angle):** `--instructions`/`--instructions-file` on `analyze` or `produce`
reach every analysis step and are kept in `analysis.json` (`article_metadata.extra_instructions`),
so the adapt agent leads its prompt with them. `steps/` is stamped with their hash
(`instructions.sha256`); changed instructions move the cached steps to `steps/stale_<hash>/`
and every step reruns.

**Output layout:** one folder per analysis (see `_layout()` in `main.py`):
```
samples/<medium>/<stem>/     (medium = articles | podcasts | videos)
  <stem>.txt               the input (image.png, background.png, instructions.txt beside it)
  analysis.json            ArticleFullAnalysis
  steps/                   step1…step9 cache
  <format>/                e.g. instagram_carousel_optimized/
    adapt_steps/           1_question … 8_writing .json (+ .sha256); stale_legacy/ holds the old 3-stage files
    choices.jsonl          the choice log (picks, edits, reasons)
    adapt.json             InstagramCarouselPresentation
    extract.json           InstagramCarouselDocument
    slides/                NN_*.png
```

**Formats:** registered in `extractors/registry.py`, all fed by the same `analyze`. The carousel has its own `adapt()` copy; the newsletter has its own prose adapt.
- `instagram_carousel_optimized` (default) — 9-slide "lens to read with" deck on the `article_carousel_optimized_v0` templates: Hook (source pill, title, promise) → En bref (lede + the 3 numbered `essentiel` claims; the prose `essentiel_summary` is the fallback) → À savoir, à se demander (`reperes_facts`: 2–3 labelled facts chosen from the analysis's context, then the réflexes) → 3 moments (one réflexe each, its question repeated word for word) → Le socle de l'argument (thesis, présupposés, objection) → Prise de recul (enjeu de fond, « La question », and under it `cta.where_to_look`: 2–3 sources to find answers; the `go_further` items that carry a URL are appended to the post caption by `caption_with_sources()`) → CTA. The bird and the wire: the Sing Sing bird leaves the wordmark and perches on each slide's key element (marked `data-perch` in the template, fixed per slide type: the idées-clés card, the réflexes card, each moment's question, the targeted pillar, the enjeu card); `renderer/shoot.py` measures every perch and draws one gold wire through the whole deck (`wire_paths()`), level along each perch and continuous at every slide edge, so a swipe reads it unbroken. A slide without a perch is crossed along its foot. Before the perches are measured, `shoot.py` fits each slide's foot (`_FIT`): the stage marked `data-fit` is pinned at its title, and the room left above the page number (less 40 px) is shared between the blocks marked `data-gap`, +60 px each at most — spacing only, type sizes never change; question and answer get no extra gap between them. Visual layer: each réflexe wears its lens icon (`CANONICAL_LENSES[…]["icon_svg"]`) on slide 3 and on its moment; a moment may draw one sourced count as people or things (`reading_beats[].pictogram`, max one per deck, never a relative risk); slide 7 draws the présupposés as pillars under the thesis, and the bird perches on the pillar `steel_man.targets` names. On slides 1 and 9 the bird sits at home, beside the wordmark top right (the original logo), and those slides carry no wire: it runs from the first perch to the last, starting and ending at the text column's edge. The renderer builds the slide list conditionally (numbering adapts); reading beats are a candidate pool (`selected`), and the réflexe lenses are derived from the selected beats. The axis: slide 8 (`root_issue` + « La question ») is written first and the deck leads to it — each selected beat carries an `axis_link` (not rendered), and an editorial flag (advisory, not a hard check) marks the hook, an `essentiel` bullet or the slide-7 thesis that shares no key word with slide 8. Quotes from a non-French source show in French (`quote`), with the passage as written in `quote_original`, which the verbatim checks match.
  Clues: each moment's `answer` and each `cta.where_to_look` should name where to check (an institution, a document, a figure, a person quoted); `_clue_errors()` flags one that does not — an editorial flag (advisory), not a hard check.
- `cadrage_logique` — the CADRAGE & LOGIQUE archetype (`docs/carousels_archetypes.md`): 9 slides that *analyse an article*
  (or a video, an interview) and make that visible, in the optimized deck's visual language. Hook (the optimized one with
  the author's signature and the article's card: the title is the author's central claim **word for word**, stored without
  « » — the renderer adds them —, `signature`, `article_title`, `article_ref`, a two-line `tagline` ending « **à vous de
  trancher** ») → Le résumé (slide 2: title, a « Selon X, … » lead, four rows `libellé | texte`: le constat, l'explication, la
  solution, ce qui est en jeu) → La logique (3: the thesis as a thread of three cards `tag | claim | clue`, the clue being the
  article's own landmark, never a conclusion; no numbering) → Le moment (4: ONE example quoted word for word, key words in
  gold, and a reading line tying it to the thesis) → La solution (5: the article's own axes, 4–5 rows `libellé | texte`) →
  Les limites (6, out of frame: two different limits `claim | détail | clue`, the clue an organisation and what one finds there;
  the renderer tags it « à vérifier ») → Les leviers (7, out of frame: three levers `titre | détail` that go beyond the article,
  one optional note) → La boussole (8: the arbitrage — a gauge between two poles, two short questions each with a pro and a con —
  then the premise block « Et pourquoi donc **X** ? » with `premise_text` (what really settles the choice), optional
  `premise_reading` (`*italic*` titles) and optional `premise_label` replacing the line « La question qui départage vraiment »)
  → CTA (9, the optimized one, fixed; it shares the hook's photo). Slides 2–7 end on a **reflex box** (`lens`, `question`,
  `here`, a sentence printed as is; the bird perches on it; slide 8 has the bird on the gauge pointer); the deck draws no gold wire.
  Kickers come from the medium (« Ce que dit l'article » / « la vidéo » / « l'épisode »). Older 7-slide decks (`constat`, `these`,
  `angle_mort`, `depassement` and no `resume`) still load and render with the `article_carousel_cadrage_v1` templates; the
  renderer picks the layout on `presentation.is_v2`. Ten guided steps (`agent/cadrage_adapt_agent.py`, prompts in
  `agent/prompts/cadrage_steps/`): `axe` first — never rendered: a variable the article's solution does NOT fully set (so
  slides 7–8 stay distinct from slide 5), two positions, the thesis, the optional `premise` the last slide questions — then
  `resume`, `logique`, `moment`, `solution`, `limites`, `leviers`, `boussole`, `hook`; `writing` (the caption) follows with no
  pause. **The plan** (`<fmt_dir>/plan.md`, mandatory; spec `docs/superpowers/specs/2026-12-02-plan-and-claims-design.md`): once the
  axe is picked the run writes one page — the promise, the thesis, the deck's final question (it becomes slide 8's title), the
  threads the deck follows, and a table of slides 1–8 (role, the one idea carried, what it hands to the next slide, `article` or
  `hors cadre`) — and stops, guided or not (`generate_plan`, prompt `prompts/cadrage_steps/plan.md`; `plan_errors` only lets a
  generated plan repair itself). The author corrects the file by hand and reruns the same command. There is no parser: the
  pipeline only checks that the file exists and is not empty. Every later step receives its text as a `PLAN` block, its hash is in
  every later step's stamp (editing it reruns the steps after `axe`, as editing a step does), `choose`/`--more` refuse a step
  after the axe when there is no plan, and `0_shared.md` tells each step to write for its own row, never to take up another
  slide's idea, and to keep the article's degree of certainty. Delete `plan.md` to have it written again; a folder written
  before the plan stops after its axe and rebuilds the later steps once a plan is in place. The hook's picture: an `image.*` beside the analysis draws a card; a `background.*` beside it (e.g. `article/background.png`) draws
  the full-bleed photo on slide 1 and again on slide 9, as in the approved IMF deck. The signed hook (signature, the article's card,
  tagline) has its own height budget (`HOOK_TAIL_SIGNED`, `hook_metrics(…, tail, slot_min, char_w)`), guarded by the worst-case render tests. Same guided semantics as the other
  archetypes (options with a reason and a ★, `choose --pick/--edit/--more`,
  `fix <fmt_dir> <step>.<field>` — e.g. `limites.card1`, `moment.question`, `boussole.premise_label` — or `caption`, choice
  log in `choices.jsonl`). Flat option strings: a row `row1`…`row5` (`libellé | texte`), a logique card `card1`…`card3`
  (`tag | claim | clue`), a limites card `card1`/`card2` (`claim | détail | clue`), a lever `lever1`…`lever3` and one note among
  `lever1_note`…`lever3_note`, and on every content step `lens`, `question`, `here`. Hard rules (repair a generated option,
  ⚠ on the author's pick): caps in characters (`**` not counted) — `_CAPS` and `_PART_CAPS`, never typed in a prompt (write
  `{{cap:step.field}}`, filled by `prompt_caps()`; a test refuses a literal « ≤N ») and guarded by the seeded worst-case render
  tests in `tests/test_cadrage_v2_caps.py` (change a cap or a layout, rerun them); required fields; the `a | b | c` formats;
  the hook title and the moment quote must be in the source word for word (an ellipsis may skip a passage); no « nous / notre /
  nos » outside « » (the deck speaks of the article); no accusing word; the lens a canonical one or « Qui agit », the question
  ending in « ? », `here` starting with a capital letter (no « Ici : » prefix); at most one lever note; the premise block all or nothing; the hook
  tagline on two lines; room rules the layout forces (the two limits cards together at most 6 lines of claims and details and 4 of
  clues; with five solution rows at most three may run to two lines); 4 hashtags; **wording rules written from the author's
  corrections** — no card, block, step or slide cited by its number; none of the formulas marked `hard: true` in
  `agent/prompts/deck_critic/ai_tells.yml` (outside « »; `agent/tells.py` loads that list for generation and for `review`, so add a phrase
  you keep rewriting there); a lever's detail says how it acts, never its limit (no « mais », no « ; dépend… »); a reflex (`question` +
  `here`) must name something precise of its own slide, not only the structural words every slide has (`_STRUCTURAL`); the hook's
  `article_title` (cap 84, shown in full, the card shrinks its text to hold two lines) may not repeat the hook title, and the first
  line of the tagline is a phrase, not a list of words (two commas or more). Prompts never quote a sentence for the model to
  copy: the stock phrases found in decks came from the prompts' own examples. Advisory flags: a line sharing no key word
  with the axis; a reflex question repeating an earlier one or restating what its slide already says; a lens already on two slides;
  a generic card tag (« Le mécanisme », « Ce qui en découle »…); a clue reading as a conclusion; two
  clues saying the same thing. Slides 2–5 stay in the article's frame; slides 6–7 rest on the model's general knowledge (no
  figure, no URL, organisations named, unverified). `check` does not cover this format; `review` does (see below). An old
  `adapt_steps/` folder of the 7-slide cascade is moved to `stale_v1/` (and a pre-axe one to `stale_legacy/`) and the deck
  is rewritten from the axe. The caps are the validated deck's longest texts plus a margin, so the approved IMF deck
  (`tests/fixtures/cadrage_v2_deck.json`) breaks none of them. The mock it was built from is
  `samples/articles/imf_requilibrer_ia/article/cadrage_logique_v2_mock/`. Output folder: `<stem>/cadrage_logique/`.
- `temps_long` — the TEMPS LONG archetype (full spec: `docs/temps_long_spec.md`; author-facing description: `docs/carousels_archetypes.md`): use it when the perspective of time is particularly helpful to analyse a position — the media or its author asserts a novelty, a trend, a drift or a return that dated reference points (episodes, texts) can test; without such an assertion it is a poor fit. 7 slides in the optimized deck's visual language: hook (the optimized one, photo included) → position → the lecture slide and the two timelines (episodes, tournants) → pièges → CTA (the optimized one). One word per idea: *critères* (what each camp applies), *signes* (the second camp's), *étiquettes* (the marks on the timelines, « pills » in the code), *ligne* (the limit the question looks for).
  Steps (`agent/temps_long_adapt_agent.py`, prompts in `agent/prompts/temps_long_steps/`): `axe` first — never rendered: the hook's fact, the question the deck tests, the **move** that answers it (`forme`, `seuil`, … — only these two have a template and layout tests), the criteria — then `position`, `lecture`, `episodes`, `tournants`, `pieges`, `hook`, then `writing` (the caption, no pause). The write order depends on the move (`_WRITE_ORDER`): `seuil` writes `lecture` before the timelines, the others after. Same guided semantics as the other archetypes: options with a reason and a ★, `choose --pick/--edit/--more`, `fix <fmt_dir> <step>.<field>` or `caption`, choice log in `choices.jsonl`. Output folder `<stem>/temps_long/`.
  Rules to keep when changing it: (1) a character cap is never typed in a prompt — write `{{cap:step.field}}`, filled from the rules (`prompt_caps()`); a test refuses a literal « ≤N ». (2) Every text field is capped to fit its lines and guarded by the seeded worst-case render tests in `tests/test_temps_long.py`: change a cap or a layout, rerun them. (3) Everything outside the quoted media word is the model's general knowledge: dates only, never a trend figure; the web check after a pick on `tournants` / `episodes` (`agent/temps_long_verify.py`) is advisory. (4) Hard rules repair a generated option and come back as ⚠ on the author's pick; flags are advice. (5) For wording on an early step use `fix`, not `choose --edit` (it re-runs the later steps). (6) `python main.py check <extract.json>` runs the deck-level check (`agent/temps_long_deck_check.py`), no model call. The author's past decisions live in `agent/prompts/temps_long_steps/examples/`.
- `anatomie_chiffre` — the ANATOMIE D'UN CHIFFRE archetype (`docs/carousels_archetypes.md`): 6 slides that follow a striking figure
  (a statistic, a poll, a ranking) and the story the article builds on it, in the optimized deck's visual language — Hook (identical to the optimized one; the title is the raw figure
  in « », the promise « <sujet> : ce que le chiffre dit, et ce qu'on en conclut ») → Les chiffres (slide 2, in the article's frame: 3–4 monospace figure cards
  `valeur | libellé | comparaison` as the article gives them, the title saying what is measured (not the movement), the first the key figure drawn big showing « avant → après » (« 9 → 15 ») with a plain-sentence label, one remark line under it glossing the statistical term (« médian : … »), the optional fourth an overall reference figure drawn small; a recomputed figure must say « calculé ») → Le fil logique (slide 3, in frame: the title is specific to the article — it names the elements of the story the cards unroll (« Actifs en hausse, économie « en G » »), never the key figure again — then 2–3 same-style cards
  `type | texte | remarque`, type `explication` / `interpretation` / `consequence` (each its own), two lines at most, the remark saying the statement's status and what it depends on, never a shortfall; quoted passages verified word for word) → Ce que ces chiffres
  ne comptent pas (slide 4, out of frame, **no digit**: four blind spots of *these* figures — how they are computed, what is missing — each a card with a short assertion as its title (`headN`, ≤36 characters), the same blind spot as a question ending in « ? » (`claimN`) as its comment, and a line saying how to validate or invalidate its assumption (no sources); the title names the article's interpretation as one among others; its `ouvre` pair is not drawn) → Les alternatives (slide 5, out of frame, no digit: a question about the alternative to the article's reading (title ≤30 characters, one line), a lead line sharing the frame of the cards (`lead`, ≤64), then four icon cards
  `nom | hypothèse | chiffre à suivre`, one per alternative of the axe; the hypothesis is one line (≤56) and the last part starts with the bold measure and says, in the conditional, what one would observe if the alternative held — no « validé »; each alternative follows from the blind spots of slide 4 whose `ouvre` pair names it) → CTA (identical to the optimized one; its « Commentez — … » line is fixed: « quelle lecture les séries que vous trouverez
  soutiennent-elles ? »). Six guided steps (`agent/anatomie_chiffre_adapt_agent.py`, prompts in `agent/prompts/anatomie_chiffre_steps/`): `axe` first — never rendered as such, the fact to
  explain, the article's own reading (`article`) and four alternatives (`lecture1`…`lecture4`, each `nom | formule` and explaining the rise, never a mere measurement problem), the fixed context of every later step — then in slide order
  `chiffres`, `recit`, `angle_mort`, `lectures`, `hook`; `writing` (the caption) follows without a pause. Same guided semantics as the other archetypes (options with a reason and a ★,
  `choose --pick/--edit/--more`, `fix <fmt_dir> <step>.<field>` or `caption` — `fix` re-checks the rewritten field and every later step and prints the hard-rule failures as ⚠, like `choose` —, choice log in `choices.jsonl`). Flat option strings: a figure `fig1`…`fig4` (`fig1` the key figure, `fig4` optional), a row `row1`…`row3` (`type | texte | remarque`),
  a reading `article`, `lecture1`…`lecture4` (`nom | formule`; on slide 5 `nom | hypothèse | **mesure** : il <conditionnel> …`; older decks carry three), the slide 2 note `note1` (`remarque | texte`), a blind spot `headN`/`claimN`/`verifierN`/`ouvreN` (N = 1–4; `ouvreN` = two reading numbers (`1,3`, not drawn). Hard rules (repair a generated option,
  ⚠ on the author's pick): every rendered field is capped in characters (`_CAPS`, and `_PART_CAPS` per part of a « a | b | c » field), measured on the rendered slides and guarded by a
  seeded worst-case render test; figure, row, reading and note formats; each `recit` row has its own type and a remark; each blind-spot claim ends in « ? » and its sources hold no URL; each reading's last part starts with the measure in bold, and the slide 5 title is a question; the four `ouvre` pairs are two distinct readings each and **together cover the four
  readings** (the link between slides 4 and 5); the reading names of `lectures` equal the axe's; no digit on slides 4 and 5; no accusing word outside « »; 4 hashtags. Advisory flags: a slide 5 alternative sharing no key word with the slide 4 blind spots that leave it open; a slide 3 remark that names a shortfall (« pas », « sans » — it must say the statement's status, never criticise the author), a figure
  not found as written in the source (a recomputed one must say « calculé »), a quoted passage not in the source, an article reading (axe `article`) sharing no
  key word with an explanation or interpretation row, a hook title that is not a figure in « », a statistical term (« médian »…) in a figure that `note1` does not gloss. Slides 4–5 rest on the model's general knowledge: the clues there are unverified pointers.
  The bird perches on the figure card (slide 2), the story card (slide 3) and the first blind-spot card (slide 4) and the first alternative card (slide 5); the wire runs through them. `check` does not cover
  this format. Output folder: `<stem>/anatomie_chiffre/`.
- `trois_regards` — the TROIS REGARDS archetype (`docs/carousels_archetypes.md`; spec `docs/superpowers/specs/2026-11-12-trois-regards-design.md`, « Revision 4 »): 7 slides for a large social phenomenon (housing, AI, birth rate) that the article treats through one discipline; the deck shows that the answer to one broad question changes with the discipline called in, and which one the article used — in the optimized deck's visual language. The arc: the article's account (2), three regards each answer the question in full (3–5), they are confronted on three topics (6). Hook (slide 1, identical to the optimized one, photo included; pill = medium · source · date, no length; the title is **the deck's question**, a broad question each prism can answer, not the article's narrower one, ending in « ? », not in « »; the promise has a fixed shape: « Trois regards sur <sujet> ; à vous d'en juger. », the subject being the axe's — a no-break space before « ; » or a typographic ’ is accepted; the renderer sets a no-break space before « ; : ? ! » on the hook's title and promise) → La position (slide 2, in the article's frame, drawn with the trois_regards copy of the `temps_long` position template, `02_position.html`: kicker — « Ce que dit l'article » when empty —, title with a gold passage, a lead saying which narrower question the article answers, three or four `libellé | texte` cards (the fourth optional) in this order and with these labels: « Le déclencheur » (what happened, when), « Les causes avancées » (the causes, with the source the article names), « Les réponses des acteurs » (who does or says what), « Les conséquences » (what follows); actors, dates and sources named, quotes verbatim, a figure only as the article gives it) → three prism slides (slides 3–5, out of frame: kicker « Le prisme <nom> » with the prism's icon; the prism's **answer** to the deck's question as title; a two-line `lead` that complements the title; **four cards with fixed roles**, the renderer tagging each on the head's line — ORIGINE · / MÉCANISME · / AMPLIFICATEUR · / CE QU'ON EN VOIT · — each a `head` (a short, concrete claim a reader could contradict) and an `answer` (**one sentence** with a causal link, in the regard's voice, never an established fact, never a question); no clue line, no « regard du média » badge: `axe.media` stays as non-rendered context) → Les tensions (slide 6, out of frame: a **grid** — a header row naming the three regards once (icon + name, in the axe's order), a left column with three precise `topic`s of the case, nine cells holding one short `view` per topic and prism, without the discipline's name, and under each row a thin clue line « source | what to read »; no verdict, no « il faut ») → CTA (slide 7, identical to the optimized one; its « Commentez — … » line is the axe's `closing`, lowercased: it asks which regard was missing from the reader's reading of the article, names the three prisms and ends in « ? »). Slides 2–6 share one title block (kicker, title centred at 70 px, a two-line lead, a short gold bar); the deck's question appears only on the hook, in the position lead and in the closing line. Catalogue of 7 prisms (`agent/trois_regards_prisms.py`, `PRISMS`, its own icons, not `CANONICAL_LENSES`): `economique`, `sociologique`, `juridique`, `historique` (dated landmarks only, never a trend figure), `politique`, `ecologique`, `technologique`. Six guided steps (`agent/trois_regards_adapt_agent.py`, prompts in `agent/prompts/trois_regards_steps/`): `axe` first — never rendered as such: the deck's question, the article's own question, the subject, three distinct prisms of the catalogue, the media's prism (always the closest one; when none dominates its `media_grounding` says so) and the sentence grounding it, the closing line; options are alternative prism sets — then `position`, `prismes` (one pause for slides 3–5), `tensions`, `hook`; `writing` (the caption) follows without a pause. Same guided semantics as the other archetypes (options with a reason and a ★, `choose --pick/--edit/--more`, `fix <fmt_dir> <step>.<field>` or `caption` — `fix` re-checks the rewritten field and the re-stamped later steps and prints the hard-rule failures as ⚠; a fix of `axe.prism1`…`prism3` or `axe.media` re-stamps nothing, the later steps rerun —, choice log in `choices.jsonl`). `prismes` is picked **one option per prism slot**: slot `pN` writes the Nth prism of the axe, its options are `p1a`, `p1b`, …, and `--pick p1b,p2a,p3c` must keep exactly one per slot (`choose` refuses zero or two); `--more --prism <p1|p2|p3 or the prism id>` regenerates that prism's options only, the others keeping their options and picks (shown « ✔ gardée »): while that prism awaits its pick, `choose … prismes --pick <its id>` names only the missing slot and the kept picks complete the set (naming a kept slot replaces its pick), and `fix` says which `choose` to run; `fix <fmt_dir> prismes.<slot>.<field>` (e.g. `prismes.p2.head1`, `prismes.p2.answer3`), `fix <fmt_dir> tensions.<field>` (e.g. `tensions.view2_3`, `tensions.topic1`), `fix <fmt_dir> position.<field>` (e.g. `position.card3`). Flat option strings: axe `question`, `article_question`, `subject`, `prism1`…`prism3`, `media`, `media_grounding`, `closing`; position `kicker`, `title`, `lead`, `card1`…`card4` (`libellé | texte`, `card4` optional); a prism (`PrismesOption`) `title`, `lead`, `head1`…`head4`, `answer1`…`answer4` (card N = role N); tensions (`TensionsOption`) `title`, `lead`, `topic1`…`topic3`, `view1_1`…`view3_3` (`viewN_P` = topic N, the axe's prism P), `indice1`…`indice3` (« source | find »); hook `title`, `promise`. Hard rules (repair a generated option, ⚠ on the author's pick): every rendered field capped in characters (`_CAPS` / `_PART_CAPS`: axe question 60, subject 36, closing 110, media_grounding 120; position kicker 26, title 32, lead 90, card label 24 / text 150; prism title 38, lead 95, head 30, answer 120; tensions title 28, lead 90, topic 40, view 45, clue source 30 / find 60; hook title 70, promise 100); a cap is never typed in a prompt — write `{{cap:step.field}}`, filled from the rules (`prompt_caps()`), a test refuses a literal « ≤N » — and every cap is guarded by the seeded worst-case render tests in `tests/test_trois_regards.py`: change a cap or a layout, rerun them; required fields (all but `card4`; every prism `lead`, answer and tension view is required); three distinct prisms of the catalogue, the media's one of them; the `a | b` formats (both parts of a clue and of a position card); a `lead` is a line, never a question; an `answerN` is never a question; the deck's question, the closing line and the hook title end in « ? »; a tension view may not contain the name of its own discipline (the first six letters of the axe's prism name); the promise's fixed shape; no accusing word (*biais, manipulation, mensonge, trompeur, fallacieux, sophisme*) and no wording that blames the article (*oublie, ignore, omet, néglige, ne dit pas*) outside « »; no prescriptive verb (*il faut, il faudrait, faut-il, doit, devrait*) on any tensions field; no URL in a clue (a bare domain such as `ine.es` counts); **the figures rule**: on the position, the prism slides and the tensions a digit string is allowed only if it is written in the article text (`_unsourced_figures`, with no article text only a year, a date or a reference passes), and on the axe's question only a year (1500–2099), a date (« 15 mai », « 1er ») or a reference (« 12/2023 »); 4 hashtags. Advisory flags: no prism clearly dominates the article (the media's prism is the closest); a closing line holding « ou » (may read binary), ranking the regards, or not naming the three prisms; a prism or tensions title or lead repeating the deck's question (equal, or three key words in common); a prism `answer` with no causal marker (donc, parce que, faute de, quand, si, car, ce qui, d'où, entraîne…, or a colon) or restating its `head` (key-word overlap ≥ 0.8); a prism slide sharing no key word with the article; two cards of a prism slide opening their `head` with the same word; the subject phrase appearing in two or more cards of a slide; two prism slides saying nearly the same thing; two views of one topic saying nearly the same thing; a prism title naming a capitalised word after its first (a person, a place: say it with a role or an institution); an acronym of the position cards or of a prism slide that is never spelled out on the slide (« Parti socialiste (PSOE) »; UE, ONU, PIB, TVA, SMIC, RSA, USA, IA, OTAN are exempt); a quoted passage of the position not found word for word in the source; a promise whose subject is not the axe's. After a pick on `tensions`, the source of every clue (the part before « | ») is checked on the web (`agent/trois_regards_verify.py`, through `tools/verify.py`; `VERIFIED_STEPS = ("tensions",)`), advisory: kept beside the step (`<n>_<step>.verification.json`, outside the stamp) and in the choice log, « no result found » is a ⚠ that says the search is built for news and may miss well-known institutions; skipped with `--no-api`. Slides 3–6 rest on the model's general knowledge plus the article's own facts and stay unverified except for those clues. Layout: the bird perches on the first card of each of slides 2–5, on the grid's top edge on slide 6, the wire running along it and the title above; the first prism card starts at the same height on the three prism slides. Older decks still load and render with their own templates: the first version (matrix as slide 6, prism `question` / `lines` / `sources`) and revision 3 (`limites` as slide 7, `claim` and clue on the prism cards, `media_note` and the « Le regard du média » badge, pair tags on the tensions); the renderer picks the revision-4 layout when a tension card carries `views`. An old `adapt_steps/` folder (`5_limites.json`, `5_arbitrage.json`, `4_matrice.json`) is never read: the steps whose fields changed are retired to `stale_<hash>/` and rerun. `check` does not cover this format. Output folder: `<stem>/trois_regards/`.
- `newsletter` — prose, not slides. Own adapt agent (`newsletter_adapt_agent`) + `NewsletterPresentation`. Renders **Markdown** + a rich `newsletter.html` (dark gold-on-black, SVG radar) + email-safe HTML in two themes (table layout, inline styles, no SVG/flexbox): `newsletter.email.html` (light, default) and `newsletter.email.dark.html`. Themes live in `EMAIL_THEMES`; only chrome is themed, the semantic gauge/bar colours are fixed.
  Manual editing: the newsletter's editable source is `newsletter.md` (YAML
  front-matter + Markdown body). Edit it, then `python main.py render
  <newsletter.md> --format newsletter` to rebuild html/email from it. Per-block
  styling is inferred from section titles; override with `::: salmon|box|keystone`
  containers or a `## Title {icon=<name>}` attribute. (The carousel, by contrast,
  is edited as JSON — format matches the medium; same `render <file>` workflow.)
  Re-running `produce`/`render <extract.json>` regenerates `newsletter.md` and
  overwrites hand edits — the edit-safe loop always renders from the `.md`.

**Slide 1 (hook) — source, title, promise:** top to bottom, a gold source pill
(medium · length · source · date, from `pill_parts()`; ▶ for podcast/video), the
hook title (`sub_topic`), the promise — `hook.subtitle` (« Comprendre … ») — then « Glissez → », and the
sign-off line « Sing, little bird, sing » as the footer; a deck may add a second paragraph under the promise (`tagline`, 34 px, two lines at most, key words in gold `**…**`) — the `temps_long` adds its own `tagline` (empty = « Des épisodes, des textes, trois lectures pour **en juger**. ») and its promise is ≤100 characters, in plain words. On a full-bleed photo (`background.*`) the title sits ON the
photo (84/72/60 px by length, with a soft veil), the source block under it, then the promise below on black, sized by length
(72 px up to 45 characters, 62 up to 64, 52 up to 100, then 44); the photo reaches about 70 % of the slide height.
Two image modes, both picked up at `render` time — no schema field, no API rerun. Images are looked for beside the analysis, then beside the input file when the analysis sits in a `<stem>/` folder next to it (`article_14/article.txt` → `article_14/article/`):
- **Full-bleed photo:** a `background.png|jpg|webp` beside the analysis
  (`samples/.../<stem>/`) fills the slide under a black band (the logo stays on
  dark) and fades to black behind the text. Opt-in by file: crop a real photo,
  never a text-only capture. The same photo returns on the last slide, fading
  behind the sign-off, so the deck opens and closes on it.
- **Card:** otherwise a `cover.*` (preferred) or `image.*` capture renders as a
  card under the pill, keeping its aspect ratio (`cover_thumb()`, `hook_metrics()`).
With neither, the pill and the title stand alone. The source's own title shows under the pill on the full-bleed slide only (the capture carries it otherwise).
Pass `--title`/`--source`/`--url`/`--published-at`/`--duration` to
`analyze`/`produce` to fill the pill; nothing infers them from the article body.
For a non-French source, `--language espagnol` (the language in French) makes the
full-bleed label read « Article original en espagnol » (`source_label()`).

**Rendering interface:** every renderer module exposes `render_from_json(extract_path, out_dir, pdf=False)` and lays out its own files under `out_dir` — carousels write `html/` + `slides/`, the newsletter writes `newsletter.md`/`.html`/`.email.html`. `produce` and `render` call this uniformly. (`pdf` is a vestigial no-op kept for interface uniformity.)

To add a format, add a `FORMATS` entry mapping to its adapt agent, extractor, and renderer modules.

**Search providers:** Configured via `SEARCH_API_PROVIDER` env var (`brave` | `serper` | `tavily`). The provider routing lives in `tools/search.py`.

## Environment

Copy `.env.example` to `.env` and fill in keys before running:

```bash
cp .env.example .env
```

# Behavioral guidelines

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 0. Before Acting — Mandatory Protocol

**Every task, no exceptions.**

**Simple tasks** (single file, single obvious change): state your assumption in one sentence, then proceed.

**Complex tasks** (multiple files, config + code + regeneration, or any task where the right approach requires classification or reasoning across the codebase): write a numbered plan before touching anything:

```
1. [What you will do] → verify: [how you will check it worked]
2. [What you will do] → verify: [how you will check it worked]
...
What you will NOT touch: [list]
```

Then **STOP and wait for approval** before executing anything.

If you are unsure which category a task falls into, treat it as complex.

---

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:

- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:

- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:

- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:

- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:

```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.
