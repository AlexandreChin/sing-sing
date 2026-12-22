# Format `cadrage_logique`

Moved verbatim from CLAUDE.md.

- `cadrage_logique` — the CADRAGE & LOGIQUE archetype (`docs/carousels_archetypes.md`): 9 slides that *analyse an article*
  (or a video, an interview) and make that visible, in the optimized deck's visual language. Hook (the optimized one with
  the author's signature and the article's card: the title is the author's central claim **word for word**, stored without
  « » — the renderer adds them —, `signature`, `article_title`, `article_ref`, a two-line `tagline` ending « **à vous de
  trancher** ») → Le résumé (slide 2: title, a « Selon X, … » lead, four rows `libellé | texte`: le constat, l'explication, la
  solution, ce qui est en jeu) → La logique (3: the thesis as a thread of three cards `tag | claim | clue`, the clue being the
  article's own landmark, never a conclusion; no numbering) → Le moment (4: ONE example quoted word for word, key words in
  gold, and a reading line tying it to the thesis) → La solution (5: the article's own axes, 4–5 rows `libellé | texte`) →
  Les limites (6, out of frame: two different limits `claim | détail | clue`, the clue an organisation and what one finds there;
  the renderer tags it « à vérifier ». The clue is where the detail can be checked: it bears on what the detail says, on the
  claim's own population, and backs the objection instead of answering it — a flag when it shares no word with the card or
  brings a restricting word (public service, pupils…) the claim lacks, and a model check at each pick/fix, `agent/cadrage_clue_check.py`) → Les leviers (7, out of frame: three levers `titre | détail` that go beyond the article,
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
  slide's idea, and to keep the article's degree of certainty. The table has a draft `Titre` and `Lead` for each slide (slide 1: `—`, slide 8: the final question as title), which each step takes up for its own slide; `plan_errors` requires the two columns. When the plan is written, the plan review (`tools/plan_review.py`, see `docs/review.md`) writes `review/plan_review.md` beside it: findings on the axe, the links between slides and the titles and leads, to keep, delete or rewrite, then `plan-review <fmt_dir> --apply`. Delete `plan.md` to have it written again; a folder written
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
