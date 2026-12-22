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
python main.py plan-review <fmt_dir> [--apply] [--source <article.txt>] [--no-api]   # cadrage_logique: review of the axe and plan.md (report only); --apply writes the findings left in review/plan_review.md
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
  cadrage_clue_check.py                the clues of the limites cards read against their card at each pick/fix (one call, advisory ⚠; `--no-read` skips it)
  (the plan review: tools/plan_review.py, generic; `review_the_plan` and its extra rules in cadrage_adapt_agent.py, run when plan.md is written)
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

**Reviewing a carousel** (`review`, staged `--stage 1..5`, pre-review, `--learn`, `--cold-read`): archetype-agnostic, reads the rendered `html/NN_*.html`, report only, nothing is changed. Full rules, stages and file formats: **read `docs/review.md` before editing `tools/deck_critic.py`, `tools/deck_review_*.py`, `tools/plan_review.py`, `tools/deck_cold_read.py`, `agent/cadrage_pre_review.py` or the `agent/prompts/deck_critic/` prompts.**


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
- `instagram_carousel_optimized` (default) — 9-slide "lens to read with" deck on the `article_carousel_optimized_v0` templates (hook, en bref, repères, 3 moments, socle, prise de recul, CTA; the bird and the gold wire). Details: `docs/archetypes/instagram_carousel_optimized.md`.
- `cadrage_logique` — 9 slides analysing an opinion piece; ten guided steps, mandatory `plan.md` after the `axe`, hard caps in `_CAPS`/`_PART_CAPS`. Details: `docs/archetypes/cadrage_logique.md`.
- `temps_long` — 7 slides testing a claim about time with dated reference points; steps `axe position lecture episodes tournants pieges hook`. Details: `docs/archetypes/temps_long.md`.
- `anatomie_chiffre` — 6 slides following a striking figure and the story built on it; steps `axe chiffres recit angle_mort lectures hook`. Details: `docs/archetypes/anatomie_chiffre.md`.
- `trois_regards` — 7 slides reading a social phenomenon through three disciplines (prisms); steps `axe position prismes tensions hook`. Details: `docs/archetypes/trois_regards.md`.
- `newsletter` — prose, not slides; Markdown + HTML + email; the editable source is `newsletter.md`. Details: `docs/archetypes/newsletter.md`.

**Before changing a format, read its file in `docs/archetypes/`** (caps, hard rules, flat option strings, tests). Rules common to all archetypes: a character cap is never typed in a prompt (write `{{cap:step.field}}`, a test refuses a literal « ≤N »); every capped field is guarded by the seeded worst-case render tests (change a cap or layout, rerun them); hard rules repair a generated option and show as ⚠ on the author's pick; flags are advisory.

**Slide 1 (hook):** source pill, title, promise, optional `tagline`; full-bleed `background.*` photo or `cover.*`/`image.*` card picked up at `render` time, no API rerun. Details: `docs/hook_slide.md`.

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
