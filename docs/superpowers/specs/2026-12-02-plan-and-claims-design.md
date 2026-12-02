# Plan for the cadrage_logique deck — design

Status: draft for approval (step 1 of the plan; no code yet). Scope: the `cadrage_logique` archetype only. Phase 1 builds the plan; phase 2 (claims) is added only if phase 1 is not enough.

## Why

The review of the first deck generated for `alternatives_economiques_dette` found defects that belong to the deck as a whole, not to a slide: one idea said on four slides, slides 6 to 8 leading nowhere, claims restated more firmly than the article states them. The guided steps cannot prevent the structural ones: each step sees the earlier steps but never the later ones, and the checks only measure characters, formats and key words. A correction pass afterwards patches slide by slide and brings its own defects.

A one-page plan, written once before any slide text, gives every step the whole deck:

- `plan.md` — what each slide is for. The author edits it by hand; it is the only file the author edits.

## Flow

```
analyze → axe (picked) → plan.md written → STOP → author edits plan.md
        → resume … hook (each receives the plan) → writing → render → review
```

- **The plan is mandatory.** After the `axe` pick, if `<fmt_dir>/plan.md` does not exist, the run writes it, prints `Awaiting the plan: edit <fmt_dir>/plan.md, then rerun produce --guided`, and stops. It stops in guided and in unattended mode alike: the plan is the author's file, and no slide is written before it has been through their hands. A rerun with the file present continues (an unattended run then goes through to the end).
- Regenerating: delete `plan.md` and rerun. No `choose` / `--more` for the plan: it is edited as text.
- **Sidecar**: the file sits beside `adapt_steps/`. The numbered steps and their files, prompts and tests keep their numbers.
- **No compatibility path.** A folder written before this change has no `plan.md`: its next run stops after `axe`, writes the plan, and the later steps rerun once it is in place (their stamp changes). Nothing loads or renders a deck without a plan. The corrected deck's folder is therefore never used for tests; the end-to-end run uses a copy.

## `plan.md`

Generated from the article text, `analysis.json` and the `axe`. French, like the deck. About 40 lines.

```
# Plan — <titre de l'article> (<signature>, <date>)

Promesse : …
Thèse : …
Question finale : …
Dans le cadre : …

| # | Rôle | Idée portée | Passe à la suivante | Cadre |
|---|---|---|---|---|
| 1 | Accroche | … | … | article |
| 2 | Résumé | … | … | article |
…
| 8 | Boussole | … | … | hors cadre |
```

- The four labelled lines (`Promesse`, `Thèse`, `Question finale`, `Dans le cadre`) are required. `Question finale` is the deck's slide 8 question.
- The table: one row per slide 1 to 8 (slide 9 is fixed). `Rôle` is the slide's job; `Idée portée` is the single idea it owns; `Passe à la suivante` says what it hands to the next slide; `Cadre` is `article` or `hors cadre` (slides 6 and 7 rest on general knowledge, as the shared prompt already says).
- One idea per slide: `Idée portée` holds it, and another slide may illustrate it (slide 4 gives an example of an idea of slide 3) without arguing it again. There is no separate list of ideas.
- Slide numbers, `Cadre` values and the labelled lines are conventions, not checked.
- **The plan is pure context: no parser.** The pipeline never reads its structure. It checks only that the file exists and is not empty. The format above is a convention for the generator and for the author; a malformed edit is not detected, and the steps receive the text as it is.

## How a step uses it

- `_message` adds, for every step after `axe` (the plan always exists by then), `PLAN (fixé par l'auteur)` — the whole `plan.md`, as text.
- `agent/prompts/cadrage_steps/0_shared.md` gains two rules: write for your slide's row of the plan; never take up the idea another slide carries (an illustrating slide may show it, not argue it again).
- The cache stamp of every step after `axe` includes the hash of `plan.md`. Editing the plan reruns the later steps, as editing a step does today.

## Tests

- `_run` with the fake generator (as `tests/test_cadrage_v2_agent.py`): the stop after `axe`, in guided and in unattended mode; the reload on rerun; an edited plan changes the later stamps; a run with no plan never reaches `resume`; the plan text is in the message of a later step. The existing tests that run the whole cascade gain the plan fixture (the appendix) in their setup.
- A test refuses a literal `≤N` in the new prompt text (the existing rule, extended).

## Out of scope

The other archetypes; the renderer and its templates (slide 9, the hook labels); the analysis steps 1 to 9; `choose` / `--more` for the plan; a parser of `plan.md`; any check that reads the plan's structure (an ownership flag, a malformed-edit error); a model-driven conformity pass; `review` deriving the plan a deck realises and diffing it with `plan.md`. A parser and the ownership flag can come back in a later phase if the plan's effect is worth protecting.

## Phase 2 — claims (only if phase 1 is not enough)

The review of a deck made with the plan decides it. If it still shows claims stated more firmly than the article states them (« risquent de peser » become « freine »), add a claims table. It is **not a file the author edits**: a JSON artifact in `adapt_steps/`, generated from the article text (never from `adapt.json`, which would copy the hardened wordings), with `extraction.key_quotes` and `analysis.fond.premisses` of `analysis.json` as coverage hints. One row per in-frame claim: the passage word for word (checked against the article, as `_in_source` does), who says it, its register (fact, estimate, conditional, opinion, recommendation), its figures with their dates, the hedge to keep, the wordings to refuse. It would feed the steps' context and add flags (a refused wording, an unsourced figure) as ⚠ only. Its limits: the refuse list is model-written and incomplete, and the effect on the model is unproven. The plan gains an `Appui` column (claim ids) in that phase.

## Open questions

- Whether `review` should derive the plan a deck realises and diff it against `plan.md`. Later.

## Appendix — this deck's plan, as a test fixture (hand-written from the correction passes)

```
# Plan — La dette doit être un instrument au service de nos objectifs collectifs (Eric Heyer, 28 nov. 2026)

Promesse : l'argument de Heyer, ce qu'il laisse ouvert ; à vous de trancher.
Thèse : viser coûte que coûte une cible de déficit risque d'aggraver les finances ; la dette est un instrument au service d'objectifs collectifs.
Question finale : Dette pour des projets communs, ou plafonnée ?
Dans le cadre : le déficit depuis 2017, le risque d'austérité, les prélèvements, la dette comme instrument.

| # | Rôle | Idée portée | Passe à la suivante | Cadre |
|---|---|---|---|---|
| 1 | Accroche | le titre de Heyer et la promesse | voici l'argument | article |
| 2 | Résumé | l'article en quatre lignes | comment cela s'enchaîne | article |
| 3 | Logique | cause (recettes), risque (austérité), dette instrument | une preuve de la cause | article |
| 4 | Moment | un passage qui porte la thèse | donc quelle solution | article |
| 5 | Solution | rythme européen, projet, prélèvements, dette | ce qui peut coincer | article |
| 6 | Limites | les réserves sur la dette-instrument : gain, charge d'intérêts | ce qui encadrerait | hors cadre |
| 7 | Leviers | comment encadrer la dette : évaluation, revoyure, comité | le choix | hors cadre |
| 8 | Boussole | dette pour l'avenir ou plafonnée, et le gain qui départage | — | hors cadre |

```
