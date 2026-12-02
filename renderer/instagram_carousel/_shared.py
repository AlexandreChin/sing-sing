"""Shared rendering helpers for the carousel renderer.

`optimized.py` imports from here: the Jinja environment (`_env`), the logo data
URL, the weighted global-quality gauge (`_weighted_quality`, used by the
newsletter), and the `TYPE_FR` label map. Slide generation lives in the renderer.
"""

import base64
import io
import re
from pathlib import Path

from markupsafe import Markup, escape
from PIL import Image
from jinja2 import Environment, FileSystemLoader

from renderer.categories import CATEGORY_ICONS
from renderer.instagram_carousel.procart import cover_art

TEMPLATES_DIR = Path(__file__).parent / "templates"

_LOGO_PATH = Path(__file__).parent.parent.parent / "assets" / "images" / "logo" / "logo.png"

# Importance weights for the global quality score (Σ = 15). Factual accuracy and
# reasoning structure are the epistemic core and weigh most; craft axes least.
DIMENSION_WEIGHTS = {
    "factual_accuracy": 3.0,
    "reasoning_structure": 3.0,
    "source_rigor": 2.0,
    "context_completeness": 2.0,
    "treatment_fairness": 1.5,
    "approach_transparency": 1.5,
    "clarity": 1.0,
    "angle_originality": 1.0,
}
TYPE_FR = {"editorial": "Éditorial", "news_report": "Reportage", "opinion": "Tribune",
           "investigation": "Enquête", "interview": "Interview", "other": "Article"}
MEDIUM_FR = {"article": "Article", "video": "Vidéo", "podcast": "Podcast"}

# Single source of truth for every reader-facing label that names the medium or
# the act of consuming it. Carousel templates + newsletter template + md_render
# all read from here so an article/video/podcast reads natively end-to-end.
MEDIUM_LABELS = {
    "article": {
        "why": "Pourquoi cet article", "essentiel": "L'essentiel de l'article", "source_noun": "L'article",
        "how_to": "Comment le lire", "how_to_short": "Comment bien le lire",
        "during": "Au fil de la lecture", "after": "Après la lecture",
        "prog_before": "Avant de lire", "prog_during": "Décryptage", "prog_after": "Prise de recul",
        "keys_label": "Clefs de lecture", "link_ref": "Lien vers l'article en commentaires ↓",
        "read_cta": "Lire l'article", "read_cta_note": "Lisez l'article, puis revenez pour notre analyse.",
        "artref": "L'article",
        "cadrage_note": "Tout article a un cadrage ; l'identifier fait partie d'une lecture attentive.",
        "share_note": "à quelqu'un qui aime lire de près",
        "cta_comment": "votre avis, ou un article à décrypter",
    },
    "video": {
        "why": "Pourquoi cette vidéo", "essentiel": "L'essentiel de la vidéo", "source_noun": "La vidéo",
        "how_to": "Comment la regarder", "how_to_short": "Comment bien la regarder",
        "during": "Au fil de la vidéo", "after": "Après le visionnage",
        # header tracker: only the first phase names the medium; the other two
        # are our section names (Décryptage / Prise de recul) for every medium.
        "prog_before": "Avant de regarder", "prog_during": "Décryptage", "prog_after": "Prise de recul",
        "keys_label": "Clefs de lecture", "link_ref": "Lien vers la vidéo en commentaires ↓",
        "read_cta": "Regarder la vidéo", "read_cta_note": "Regardez la vidéo, puis revenez pour notre analyse.",
        "artref": "La vidéo",
        "cadrage_note": "Toute vidéo a un cadrage ; l'identifier fait partie d'un visionnage attentif.",
        "share_note": "à quelqu'un qui aime regarder de près",
        "cta_comment": "votre avis, ou une vidéo à décrypter",
    },
    "podcast": {
        "why": "Pourquoi cet épisode", "essentiel": "L'essentiel de l'épisode", "source_noun": "L'épisode",
        "how_to": "Comment l'écouter", "how_to_short": "Comment bien l'écouter",
        "during": "Au fil de l'écoute", "after": "Après l'écoute",
        "prog_before": "Avant d'écouter", "prog_during": "Décryptage", "prog_after": "Prise de recul",
        "keys_label": "Clefs de lecture", "link_ref": "Lien vers l'épisode en commentaires ↓",
        "read_cta": "Écouter l'épisode", "read_cta_note": "Écoutez l'épisode, puis revenez pour notre analyse.",
        "artref": "L'épisode",
        "cadrage_note": "Tout épisode a un cadrage ; l'identifier fait partie d'une écoute attentive.",
        "share_note": "à quelqu'un qui aime écouter de près",
        "cta_comment": "votre avis, ou un épisode à décrypter",
    },
}


def medium_labels(medium: str) -> dict:
    """The label set for a medium (falls back to article for unknown media)."""
    return MEDIUM_LABELS.get(medium, MEDIUM_LABELS["article"])


# Reverse map: any medium's heading label → the article label, so md_render's
# icon/style maps (keyed on the article strings) resolve for every medium.
_TITLE_TO_CANON = {
    label: MEDIUM_LABELS["article"][slot]
    for labels in MEDIUM_LABELS.values()
    for slot, label in labels.items()
}


def canonical_title(title: str) -> str:
    """Normalise a (possibly video/podcast) section title back to its article
    equivalent for icon/style lookups. Display text is unaffected."""
    return _TITLE_TO_CANON.get(title, title)


def source_type_label(meta) -> str | None:
    """Genre label for the source meta line. When the genre is unknown/'other'
    and the medium isn't an article, fall back to the medium name (Vidéo/Podcast)
    so a video is never labelled 'Article'. Article behaviour is unchanged."""
    if meta.type and meta.type != "other":
        return TYPE_FR.get(meta.type)
    if getattr(meta, "medium", "article") != "article":
        return MEDIUM_FR.get(meta.medium)
    return TYPE_FR.get(meta.type) if meta.type else None


def duration_label(meta, short: bool = False) -> str | None:
    """The source duration line. 'de lecture' only for articles; a transcript's
    word-count minutes aren't a real viewing/listening time, so stay neutral.
    `short` drops 'de lecture': slide 1's metadata line has one line to fit, and
    a populated source ("Boston Review · Interview · 50 min de lecture") wraps."""
    if not meta.reading_time_minutes:
        return None
    long_form = getattr(meta, "medium", "article") == "article" and not short
    unit = "min de lecture" if long_form else "min"
    return f"{meta.reading_time_minutes} {unit}"

# Section glyphs shared by the carousel templates and the newsletter renderer,
# so the two stay visually in sync (same icon per matching section). Values are
# the raw <svg> children (paths/shapes only, no wrapping <svg> tag) — each
# consumer wraps them in its own `<svg viewBox="0 0 24 24" ...>`.
ICONS = {
    "bookmark": '<path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1z"/>',
    "flame": '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"/>',
    "lightbulb": '<line x1="9" y1="18" x2="15" y2="18"/><line x1="10" y1="22" x2="14" y2="22"/><path d="M15.09 14c.18-.98.65-1.74 1.41-2.5A4.65 4.65 0 0 0 18 8 6 6 0 0 0 6 8c0 1.22.5 2.54 1.5 3.5.76.76 1.23 1.52 1.41 2.5"/>',
    "eye": '<path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z"/><circle cx="12" cy="12" r="3"/>',
    "info": '<circle cx="12" cy="12" r="10"/><line x1="12" y1="11" x2="12" y2="16"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
    "book": '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
    "hierarchy": '<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="2" y="16" width="6" height="5" rx="1"/><rect x="16" y="16" width="6" height="5" rx="1"/><path d="M12 8v5M5 13h14M5 13v3M19 13v3"/>',
    "bag": '<path d="M6 2L4 6v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V6l-2-4z"/><line x1="4" y1="6" x2="20" y2="6"/><path d="M16 10a4 4 0 0 1-8 0"/>',
    "pushpin": '<path d="M9 4v6l-2 4v2h10v-2l-2-4V4"/><path d="M12 16v5"/><path d="M8 4h8"/>',
    "widen": '<path d="M15 3h6v6"/><path d="M9 21H3v-6"/><path d="M21 3l-7 7"/><path d="M3 21l7-7"/>',
    "anchor": '<circle cx="12" cy="5" r="3"/><line x1="12" y1="22" x2="12" y2="8"/><path d="M5 12H2a10 10 0 0 0 20 0h-3"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "speech_bubble": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "link": '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
    "help": '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    "frame": '<path d="M4 8V5a1 1 0 0 1 1-1h3"/><path d="M16 4h3a1 1 0 0 1 1 1v3"/><path d="M20 16v3a1 1 0 0 1-1 1h-3"/><path d="M8 20H5a1 1 0 0 1-1-1v-3"/>',
    "eye_off": '<path d="M9.88 9.88a3 3 0 0 0 4.24 4.24"/><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 11 7 11 7a13.16 13.16 0 0 1-1.67 2.68"/><path d="M6.61 6.61A13.526 13.526 0 0 0 1 12s4 7 11 7a9.74 9.74 0 0 0 5.39-1.61"/><line x1="2" y1="2" x2="22" y2="22"/>',
    "roots": '<path d="M12 3v18"/><path d="M12 8c-2 0-4-1.5-4-4 2 0 4 1.5 4 4z"/><path d="M12 8c2 0 4-1.5 4-4-2 0-4 1.5-4 4z"/><path d="M12 14c-2 1-3.5 3-4 5"/><path d="M12 14c2 1 3.5 3 4 5"/>',
}


def _weighted_quality(full) -> dict | None:
    """Global score = weighted average of the review dimensions (1–5), mapped to a
    French band + gauge position. Weights from DIMENSION_WEIGHTS."""
    if not (full.review and full.review.dimensions):
        return None
    dims = full.review.dimensions
    num = sum(DIMENSION_WEIGHTS.get(d.dimension, 1.0) * d.score for d in dims)
    den = sum(DIMENSION_WEIGHTS.get(d.dimension, 1.0) for d in dims) or 1.0
    score = num / den
    if score >= 4.0:
        label, band = "Exemplaire", "exemplaire"
    elif score >= 3.5:
        label, band = "Très bonne", "tres_bonne"
    elif score >= 3.2:
        label, band = "Bonne", "bonne"
    elif score >= 2.8:
        label, band = "Correcte", "correcte"
    elif score >= 2.0:
        label, band = "Moyenne", "moyenne"
    elif score >= 1.5:
        label, band = "Faible", "faible"
    else:
        label, band = "Critique", "critique"
    level = "good" if band in ("bonne", "tres_bonne", "exemplaire") else "bad" if band in ("faible", "critique") else "mid"
    return {"score": score, "label": label, "band": band, "pos": round((score - 1) / 4 * 100), "level": level}


def _logo_data_url(path: Path, white_threshold: int = 240, crop: bool = False) -> str:
    img = Image.open(path).convert("RGBA")
    pixels = img.getdata()
    new_pixels = [
        (r, g, b, 0) if r >= white_threshold and g >= white_threshold and b >= white_threshold else (r, g, b, a)
        for r, g, b, a in pixels
    ]
    img.putdata(new_pixels)
    if crop:  # trim the transparent padding so the bird can be sized to the text
        bbox = img.getbbox()
        if bbox:
            img = img.crop(bbox)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


_LOGO_DATA_URL = _logo_data_url(_LOGO_PATH) if _LOGO_PATH.exists() else ""
_LOGO_TIGHT_DATA_URL = _logo_data_url(_LOGO_PATH, crop=True) if _LOGO_PATH.exists() else ""


# French sets a no-break space before ; : ! ? and inside « ». Applied at render
# time so copy can be written with ordinary spaces and can never break with the
# punctuation orphaned at the start of a line.
_FR_TIGHT = re.compile(r"[ \u202f]+([;:!?»])")
_FR_OPEN = re.compile(r"(«)[ \u202f]+")
# Digit groups: « 3 000 euros » wraps after the 3 and leaves a lone digit at the
# end of a line. The space inside a number is never a line-break opportunity, so
# it is bound here rather than typed as a literal U+202F in the JSON — invisible
# to the next editor, and lost the moment the field is rewritten.
_FR_DIGITS = re.compile(r"(?<=\d) (?=\d{3}(?!\d))")


def _fr_spacing(text: str) -> str:
    text = _FR_DIGITS.sub("\u202f", text)
    return _FR_OPEN.sub("\\1\u00a0", _FR_TIGHT.sub("\u00a0\\1", text))


# The quote templates wrap the passage in « » themselves. A quote that carries
# its own guillemets then shows three opening marks on one slide, so the inner
# pair becomes a curly one — the JSON stays verbatim to the article.
def inner_quotes(quote: str) -> str:
    """« rapporter » inside an already-quoted passage → “rapporter”."""
    return re.sub(r"«\s*(.+?)\s*»", "\u201c\\1\u201d", quote)


def _md_bold(text) -> Markup:
    escaped = _fr_spacing(str(escape(text)))
    return Markup(re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', escaped))


def _claim_detail(text, detail: str = "") -> Markup:
    """A line written « claim : detail » shows as a claim, then its detail smaller
    in grey on its own line — the reader stops at the claim or reads on. `detail`
    supplies the second line when it lives in its own field (the objection)."""
    claim, sep, rest = str(text).partition(" : ")
    if not sep:
        claim, rest = str(text), detail
    if not rest.strip():
        return _md_bold(text)
    return Markup(f'<span class="cd-claim">{_md_bold(claim)}</span>'
                  f'<span class="cd-detail">{_md_bold(rest)}</span>')


def _env() -> Environment:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
    env.filters["md_bold"] = _md_bold
    env.filters["claim_detail"] = _claim_detail
    # For fields rendered raw (no bold conversion) but still French prose.
    env.filters["fr"] = _fr_spacing
    env.globals["ICONS"] = ICONS
    return env


# The source article's thumbnail, dropped in beside the analysis as `cover.*` or
# `image.*`. `cover` wins, so a hand-made crop can sit next to the raw capture.
_THUMB_STEMS = ("cover", "image")
_THUMB_MIMES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def _image_dirs(base_dir: Path) -> list[Path]:
    """Where slide-1 images are looked for: beside the analysis, then beside the
    input file when the analysis lives in a <stem>/ folder next to it
    (`article_14/article.txt` → `article_14/article/`), so an image dropped next
    to the article is found without copying it in."""
    base_dir = Path(base_dir)
    dirs = [base_dir]
    if (base_dir.parent / f"{base_dir.name}.txt").exists():
        dirs.append(base_dir.parent)
    return dirs


def _find_image(base_dir: Path, stems: tuple[str, ...]) -> tuple[Path, str] | None:
    for d in _image_dirs(base_dir):
        for stem in stems:
            for ext, mime in _THUMB_MIMES.items():
                path = d / f"{stem}{ext}"
                if path.exists():
                    return path, mime
    return None


def _find_thumb(base_dir: Path) -> tuple[Path, str] | None:
    return _find_image(base_dir, _THUMB_STEMS)


# Slide 1's vertical budget, measured from the rendered template (1350px slide,
# 80px bottom padding): what the source pill and the slot's margin take above,
# and the subtitle + swipe cue below, leaving the rest to be split between the
# capture and the headline.
_HOOK_TOP = 150          # .slide padding-top
_HOOK_FIXED = 90         # source pill above the capture + the slot's margin
_HOOK_TAIL = 260         # gap + two-line subtitle + « Glissez → »
HOOK_TAIL_SIGNED = 560   # the signed hook (cadrage): signature + the article's card (two lines at most) + two-line tagline + « Glissez → »
HOOK_CARD_LINE = 51      # ... the card is one line shorter when the article's title fits on one
HOOK_CARD_ONE_LINE = 30  # characters of `article_title` that fit on one line of the card
HOOK_SLOT_MIN_SIGNED = 180   # ... which leaves a long title less room for the capture
HOOK_CHAR_W_SIGNED = 0.42    # Inter 900 at the signed hook's width, measured: the optimized hook's 0.66 counts a line too many
_HEAD_GAP = 90           # between capture and headline: divider (44px margin + 2px rule) + .cover-head margin-top (44px)
_HOOK_BOX = 1270 - _HOOK_TOP
_HEAD_LADDER = (85, 78, 70, 62)   # px; 85 is the deck's headline size
_HEAD_LINE = 1.06                 # .cover-head line-height
_HEAD_CHAR_W = 0.66               # Inter 900 advance width, measured on rendered decks
_SLOT_W = 984            # slide width less the 48px side padding
_SLOT_MAX = 720
_SLOT_MIN = 300


def _head_lines(text: str, size: int, char_w: float = _HEAD_CHAR_W) -> int:
    """Rough line count for the headline at `size`, markup stripped."""
    plain = text.replace("**", "")
    per_line = max(1, int(_SLOT_W / (size * char_w)))
    return max(1, -(-len(plain) // per_line))


def hook_metrics(dims: tuple[int, int] | None, headline: str, tail: int = _HOOK_TAIL, slot_min: int = _SLOT_MIN,
                 char_w: float = _HEAD_CHAR_W) -> dict:
    """How tall the capture may be, and how big the headline can be beside it.

    The two share one budget: a 2.5:1 capture leaves room for the full 85px
    headline, a 1.4:1 one does not. Without a capture the headline keeps the
    deck's size. `tail` is what sits under the headline: the optimized hook's subtitle and « Glissez », or for a signed
    hook (`HOOK_TAIL_SIGNED`) the signature, the article's card and the tagline too.
    Returns {"slot_max": px | None, "head_size": px}.
    """
    if not dims:
        return {"slot_max": None, "head_size": _HEAD_LADDER[0]}
    width, height = dims
    slot = min(_SLOT_MAX, round(_SLOT_W * height / width))
    room = _HOOK_BOX - _HOOK_FIXED - tail - _HEAD_GAP
    for size in _HEAD_LADDER:
        need = _head_lines(headline, size, char_w) * round(size * _HEAD_LINE)
        if room - slot >= need:
            return {"slot_max": slot, "head_size": size}
    # A tall capture and a long question cannot both be big: hold the headline at
    # the smallest ladder step and give the capture whatever is left.
    size = _HEAD_LADDER[-1]
    need = _head_lines(headline, size, char_w) * round(size * _HEAD_LINE)
    return {"slot_max": max(slot_min, room - need), "head_size": size}


def cover_dims(base_dir: Path) -> tuple[int, int] | None:
    """Pixel size of the capture beside the analysis, or None when there is none."""
    found = _find_thumb(base_dir)
    if not found:
        return None
    with Image.open(found[0]) as img:
        return img.size


def cover_thumb(base_dir: Path) -> str:
    """Data URL for the source thumbnail found beside the analysis, else "".
    Empty means slide 1 renders exactly as it did before the image existed."""
    found = _find_thumb(base_dir)
    if not found:
        return ""
    path, mime = found
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def background_image(base_dir: Path, or_cover: bool = False) -> str:
    """Data URL for a full-bleed slide-1 photo (`background.*` beside the analysis),
    else "". Opt-in by file, like `cover.*`: a text-only article capture makes a poor
    background, so only a photo someone chose (and cropped) gets the full slide.
    With `or_cover`, a `cover.*` / `image.*` photo stands in when there is no
    `background.*`, so one picture can open and close a deck."""
    found = _find_image(base_dir, ("background",) + (_THUMB_STEMS if or_cover else ()))
    if not found:
        return ""
    path, mime = found
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


# The pill holds one line on most decks only with the month shortened.
_MONTH_SHORT = {"janvier": "janv.", "février": "févr.", "avril": "avr.", "juillet": "juil.",
                "septembre": "sept.", "octobre": "oct.", "novembre": "nov.", "décembre": "déc."}
_MONTH_RE = re.compile(r"\b(" + "|".join(_MONTH_SHORT) + r")\b", re.I)


_ORIGINAL = {"L'article": "Article original", "L'épisode": "Épisode original", "La vidéo": "Vidéo originale"}


def source_label(noun: str, language: str | None) -> str:
    """Slide 1's label above the source title: « L'article », or « Article original
    en espagnol » when the source is not in French — the title shown and the quotes
    are our translation, and the reader should know it."""
    if not language:
        return noun
    return f"{_ORIGINAL.get(noun, noun)} en {language.strip().lower()}"


def pill_parts(meta) -> list[str]:
    """Slide 1's source pill, in reading order: medium · length · source · date.
    Missing parts are skipped; the medium always leads, so a reader knows at once
    whether the deck is about something to read, watch or listen to."""
    date = meta.published_at and _MONTH_RE.sub(lambda m: _MONTH_SHORT[m.group(1).lower()], meta.published_at)
    return [x for x in [
        MEDIUM_FR.get(getattr(meta, "medium", "article") or "article"),
        duration_label(meta, short=True),
        meta.source,
        date,
    ] if x]


def cover_layers(meta, headline: str) -> dict:
    """Hook slide-1 background context, shared by both carousel renderers.

    `rubrique`/`glyph` carry category identity (dropped for "Autre"/missing,
    mirroring `pill()==None`); `art_svg` is the per-carousel procedural art,
    seeded from the article title (headline as fallback for a title-less article).
    """
    glyph = CATEGORY_ICONS.get(meta.category or "", "")
    seed = (meta.title or "").strip() or (headline or "")
    return {
        "rubrique": meta.category if glyph else None,
        "glyph": glyph,
        "art_svg": cover_art(seed),
    }
