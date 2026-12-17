# Slide 1 (hook) and its images

Moved verbatim from CLAUDE.md.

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
