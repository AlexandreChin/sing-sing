# Reviewing a carousel (`review`)

Moved verbatim from CLAUDE.md.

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
