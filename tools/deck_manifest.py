"""The manifest of a deck to review: a Markdown file (`deck.md`) naming the source article and the slides in order,
each a path to a rendered HTML slide with an optional one-line purpose. A deck folder with no manifest gets a default
one (`html/NN_*.html`, in order). The parser is tolerant: a line it does not know is kept as a note on its slide."""
import re
from dataclasses import dataclass, field
from pathlib import Path


class ManifestError(ValueError):
    pass


@dataclass
class SlideRef:
    n: int
    path: Path
    purpose: str = ""
    notes: list[str] = field(default_factory=list)


@dataclass
class Manifest:
    title: str
    source: Path | None
    language: str
    slides: list[SlideRef]
    origin: Path          # the manifest file, or the deck folder it was generated from


_HEADING = re.compile(r"^##\s*(?:(\d+)\s*[.)\-:]\s*)?(.+?)\s*$")
_KEY = re.compile(r"^(\w+)\s*:\s*(.*)$")


def parse(text: str, base: Path, origin: Path | None = None) -> Manifest:
    title, source, language = "", None, "fr"
    slides: list[SlideRef] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if (m := _HEADING.match(line)):
            path = (base / m.group(2).strip("` ")).resolve()
            if not path.exists():
                raise ManifestError(f"slide {len(slides) + 1} ({m.group(2)!r}): no such file {path}")
            slides.append(SlideRef(len(slides) + 1, path))
        elif line.startswith("# ") and not title:
            title = line[2:].strip().removeprefix("Deck:").strip()
        elif (k := _KEY.match(line)) and k.group(1).lower() in ("source", "language", "purpose") :
            key, value = k.group(1).lower(), k.group(2).strip()
            if key == "purpose" and slides:
                slides[-1].purpose = value
            elif key == "source" and not slides:
                source = (base / value).resolve()
                if not source.exists():
                    raise ManifestError(f"source: no such file {source}")
            elif key == "language" and not slides:
                language = value
            elif slides:
                slides[-1].notes.append(line)
        elif slides:
            slides[-1].notes.append(line)
    if not slides:
        raise ManifestError("the manifest lists no slide (a `## 1. html/01_hook.html` heading each)")
    return Manifest(title, source, language, slides, origin or base)


def default_for(folder: Path, source: Path | None = None) -> Manifest:
    """A deck folder (holding `html/`, or the `html/` folder itself) as an ordered list of its slides."""
    folder = Path(folder).resolve()
    html_dir = folder / "html" if (folder / "html").is_dir() else folder
    files = sorted(html_dir.glob("[0-9][0-9]_*.html"))
    if not files:
        raise ManifestError(f"no NN_*.html slide in {html_dir}")
    if source is None:        # the article sits beside the format folder: <stem>.txt, article.txt, or the parent's
        for cand in (*html_dir.parent.parent.glob("*.txt"), *html_dir.parent.parent.parent.glob("*.txt")):
            if cand.stem in (html_dir.parent.parent.name, "article"):
                source = cand
                break
    return Manifest(html_dir.parent.name, source, "fr", [SlideRef(i, f) for i, f in enumerate(files, 1)], folder)


def load(target: Path, source: Path | None = None) -> Manifest:
    """`target` is a manifest file (.md) or a deck folder."""
    target = Path(target)
    if target.is_dir():
        manifest = default_for(target, source)
    elif target.suffix.lower() == ".md":
        manifest = parse(target.read_text(encoding="utf-8"), target.parent, target)
        if source is not None:
            manifest.source = Path(source)
    else:
        raise ManifestError(f"{target}: give a deck folder or a manifest .md")
    return manifest


def to_markdown(manifest: Manifest) -> str:
    """The manifest as the file a person can edit and rerun."""
    base = manifest.origin if manifest.origin.is_dir() else manifest.origin.parent
    rel = lambda p: Path(__import__("os").path.relpath(p, base)).as_posix()   # noqa: E731
    out = [f"# Deck: {manifest.title}", ""]
    if manifest.source:
        out.append(f"source: {rel(manifest.source)}")
    out += [f"language: {manifest.language}", ""]
    for s in manifest.slides:
        out += [f"## {s.n}. {rel(s.path)}", f"purpose: {s.purpose}" if s.purpose else "", ""]
    return "\n".join(l for i, l in enumerate(out) if l or (i and out[i - 1])) + "\n"
