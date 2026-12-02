"""Renderer for the CADRAGE & LOGIQUE carousel, in the optimized deck's visual language,
screenshotted by `renderer.shoot`. Two layouts, picked by the deck:
- version 2 (nine slides, `presentation.resume` present): the `article_carousel_cadrage_v2`
  templates; the hook is the optimized one with the author's signature and the article's card,
  the last slide is the optimized sign-off;
- version 1 (seven slides): slides 1 and 7 are the optimized deck's own hook and sign-off
  (photo included), slides 2–6 the `article_carousel_cadrage_v1` templates.
Registered as the `cadrage_logique` format."""
import json
import re
import sys
from pathlib import Path

from agent.lenses import CANONICAL_LENSES
from models.cadrage_presentation import CadrageDocument
from ._shared import (
    ICONS, _env, _fr_spacing, _LOGO_DATA_URL, _LOGO_TIGHT_DATA_URL, background_image, cover_dims, cover_layers,
    HOOK_CARD_LINE, HOOK_CARD_ONE_LINE, HOOK_CHAR_W_SIGNED, HOOK_SLOT_MIN_SIGNED, HOOK_TAIL_SIGNED, cover_thumb, duration_label, hook_metrics, medium_labels, pill_parts,
)

TPL = "article_carousel_cadrage_v1"
TPL2 = "article_carousel_cadrage_v2"
OPT = "article_carousel_optimized_v0"
_HYPHEN = re.compile(r"(?<=\w)-(?=\w)")


def _nobreak(value):
    """A hyphen inside a word is no line-break opportunity (« aide-t-il » must not
    end a line on « aide- »): word joiners on both sides, invisible and zero-width.
    Applied to every string of a slide's context, however nested."""
    if isinstance(value, str):
        return _HYPHEN.sub("⁠-⁠", value)
    if isinstance(value, list):
        return [_nobreak(v) for v in value]
    if isinstance(value, dict):
        return {k: _nobreak(v) for k, v in value.items()}
    return value


# the icons a row or a card takes when the deck names none, in reading order
_DEFAULT_ICONS = {"resume": ("book", "lightbulb", "hierarchy", "eye"),
                  "solution": ("shield", "bag", "speech_bubble", "lightbulb", "frame"),
                  "limites": ("roots", "hierarchy")}
# the lens icons of this deck: the canonical ones, except where a plainer drawing reads better at 26 px
_LENS_ICON_BY_NAME = {l["name"]: l["icon_svg"] for l in CANONICAL_LENSES.values()} | {
    "Fait ou opinion": ICONS["lightbulb"], "Logique": ICONS["hierarchy"], "Causalité": ICONS["link"],
    "Angles morts": ICONS["eye_off"], "Qui agit": ICONS["anchor"]}


def _reflex(reflex) -> dict | None:
    if reflex is None:
        return None
    return reflex.model_dump() | {"icon_svg": _LENS_ICON_BY_NAME.get(reflex.lens, ICONS["help"])}


def _with_icons(items: list[dict], slide: str) -> list[dict]:
    defaults = _DEFAULT_ICONS[slide]
    return [{**it, "icon": it.get("icon") or defaults[min(i, len(defaults) - 1)]} for i, it in enumerate(items)]


def _lowered(noun: str) -> str:
    return noun[:1].lower() + noun[1:]


def _inline(text: str) -> str:
    """`*x*` as italics and `**x**` as bold, for a line the templates print raw."""
    from markupsafe import escape
    out = str(escape(_fr_spacing(text)))
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    return re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", out)


def generate_html_v2(doc: CadrageDocument, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    meta, pres = doc.analysis.article_metadata, doc.presentation
    base = Path(out_dir).resolve().parent.parent
    background = background_image(base)
    if not background:
        print(f"⚠ no background picture beside the analysis ({base}/ or {base}/article/): add background.png — slides 1 and 9 share it", file=sys.stderr)
    noun = _lowered(medium_labels(meta.medium)["source_noun"])
    h = pres.hook
    quoted = f"«\u00a0{h.title}\u00a0»"     # the title is the author's claim, word for word
    signed_tail = HOOK_TAIL_SIGNED - (HOOK_CARD_LINE if len(h.article_title) <= HOOK_CARD_ONE_LINE else 0)
    hook = {"pill": [part for part in pill_parts(meta) if part != duration_label(meta, short=True)],
            "sub_topic": quoted, "subtitle": "", "headline": quoted, "tagline": h.tagline,
            "signature": h.signature, "article_title": h.article_title, "article_ref": h.article_ref,
            "background": background, "thumb": cover_thumb(base),
            **hook_metrics(cover_dims(base), quoted, signed_tail, HOOK_SLOT_MIN_SIGNED, HOOK_CHAR_W_SIGNED), **cover_layers(meta, quoted)}
    dump = lambda m, **kw: _nobreak(m.model_dump(**kw))        # noqa: E731
    resume, logique, moment, solution = pres.resume, pres.logique, pres.moment, pres.solution
    limites, leviers, boussole = pres.limites, pres.leviers, pres.boussole
    premise = None
    if boussole.premise:
        premise = _nobreak(boussole.premise.model_dump()) | {"reading_html": _inline(_nobreak(boussole.premise.reading))}
    specs = [
        ("hook", f"{TPL2}/01_hook.html", hook),
        ("resume", f"{TPL2}/02_resume.html",
         dump(resume, exclude={"reflex", "rows"}) | {"rows": _with_icons(_nobreak([r.model_dump() for r in resume.rows]), "resume"),
                                                    "reflex": _reflex(resume.reflex), "kicker": f"Ce que dit {noun}"}),
        ("logique", f"{TPL2}/03_logique.html",
         dump(logique, exclude={"reflex"}) | {"reflex": _reflex(logique.reflex), "kicker": f"Le raisonnement de {noun}"}),
        ("moment", f"{TPL2}/04_moment.html",
         dump(moment, exclude={"reflex"}) | {"reflex": _reflex(moment.reflex), "kicker": f"Un exemple de {noun}"}),
        ("solution", f"{TPL2}/05_solution.html",
         dump(solution, exclude={"reflex", "rows"}) | {"rows": _with_icons(_nobreak([r.model_dump() for r in solution.rows]), "solution"),
                                                      "reflex": _reflex(solution.reflex), "kicker": f"La solution de {noun}"}),
        ("limites", f"{TPL2}/06_limites.html",
         dump(limites, exclude={"reflex", "cards"}) | {"cards": _with_icons(_nobreak([c.model_dump() for c in limites.cards]), "limites"),
                                                      "reflex": _reflex(limites.reflex), "kicker": f"Au-delà de {noun}"}),
        ("leviers", f"{TPL2}/07_leviers.html",
         dump(leviers, exclude={"reflex"}) | {"reflex": _reflex(leviers.reflex), "kicker": f"Pour prolonger {noun}"}),
        ("boussole", f"{TPL2}/08_boussole.html",
         dump(boussole, exclude={"premise"}) | {"premise": premise, "kicker": "Le choix à faire"}),
        ("cta", f"{OPT}/10_cta.html", {**cover_layers(meta, h.title), "background": background}),
    ]
    return _render(specs, out_dir, meta)


def _render(specs, out_dir: Path, meta) -> list[Path]:
    env = _env()
    paths = []
    total = len(specs)
    for i, (name, tpl, ctx) in enumerate(specs, 1):
        html = env.get_template(tpl).render(
            bird=_LOGO_TIGHT_DATA_URL, logo=_LOGO_DATA_URL, L=medium_labels(meta.medium),
            slide_n=i, slide_total=total, progress=round(i / total * 100), **ctx)
        path = out_dir / f"{i:02d}_{name}.html"
        path.write_text(html, encoding="utf-8")
        paths.append(path)
        print(f"  ✓ {path.name}")
    return paths


def generate_html(doc: CadrageDocument, out_dir: Path) -> list[Path]:
    if doc.presentation.is_v2:
        return generate_html_v2(doc, out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta, pres = doc.analysis.article_metadata, doc.presentation
    # out_dir is <base>/<format>/html — the photo and capture sit in <base>
    base = Path(out_dir).resolve().parent.parent
    background = background_image(base)
    # the pill names the medium, the source and the date: the length is left out of this deck
    length = duration_label(meta, short=True)
    hook = {"pill": [part for part in pill_parts(meta) if part != length], "sub_topic": pres.hook.title, "subtitle": pres.hook.promise,
            "headline": pres.hook.title, "background": background, "thumb": cover_thumb(base),
            **hook_metrics(cover_dims(base), pres.hook.title), **cover_layers(meta, pres.hook.title)}
    notes = lambda items: [n.model_dump() for n in items]          # noqa: E731
    specs = [
        ("hook", f"{OPT}/01_hook.html", hook),
        ("constat", f"{TPL}/02_constat.html", _nobreak(pres.constat.model_dump())),
        ("these", f"{TPL}/03_these.html",
         _nobreak(pres.these.model_dump(exclude={"notes"}) | {"sources": notes(pres.these.notes)})),
        ("angle_mort", f"{TPL}/04_angle_mort.html",
         _nobreak(pres.angle_mort.model_dump(exclude={"notes", "second_notes"})
                  | {"sources": notes(pres.angle_mort.notes), "second_sources": notes(pres.angle_mort.second_notes)})),
        ("depassement", f"{TPL}/05_depassement.html", _nobreak(pres.depassement.model_dump())),
        ("boussole", f"{TPL}/06_boussole.html", _nobreak(pres.boussole.model_dump())),
        ("cta", f"{OPT}/10_cta.html", {**cover_layers(meta, pres.hook.title), "background": background}),
    ]
    return _render(specs, out_dir, meta)


def generate_html_from_json(json_path: Path, out_dir: Path) -> list[Path]:
    doc = CadrageDocument.model_validate(json.loads(Path(json_path).read_text(encoding="utf-8")))
    return generate_html(doc, out_dir)


def render_from_json(json_path: Path, out_dir: Path, pdf: bool = False) -> list[Path]:
    """Generate HTML then screenshot it, into out_dir/html and out_dir/slides.
    `pdf` is accepted for a uniform renderer interface but unused."""
    from renderer.shoot import shoot_dir
    out_dir = Path(out_dir)
    generate_html_from_json(json_path, out_dir / "html")
    return shoot_dir(out_dir / "html", out_dir / "slides")
