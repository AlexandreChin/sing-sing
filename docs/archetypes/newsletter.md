# Format `newsletter`

Moved verbatim from CLAUDE.md.

- `newsletter` — prose, not slides. Own adapt agent (`newsletter_adapt_agent`) + `NewsletterPresentation`. Renders **Markdown** + a rich `newsletter.html` (dark gold-on-black, SVG radar) + email-safe HTML in two themes (table layout, inline styles, no SVG/flexbox): `newsletter.email.html` (light, default) and `newsletter.email.dark.html`. Themes live in `EMAIL_THEMES`; only chrome is themed, the semantic gauge/bar colours are fixed.
  Manual editing: the newsletter's editable source is `newsletter.md` (YAML
  front-matter + Markdown body). Edit it, then `python main.py render
  <newsletter.md> --format newsletter` to rebuild html/email from it. Per-block
  styling is inferred from section titles; override with `::: salmon|box|keystone`
  containers or a `## Title {icon=<name>}` attribute. (The carousel, by contrast,
  is edited as JSON — format matches the medium; same `render <file>` workflow.)
  Re-running `produce`/`render <extract.json>` regenerates `newsletter.md` and
  overwrites hand edits — the edit-safe loop always renders from the `.md`.
