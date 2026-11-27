"""A rendered HTML slide as its elements in reading order, with enough style for a reader to tell a title from small
print. No archetype knowledge: the DOM is walked, the page chrome (number, progress bar, brand, watermark, decoration) is
dropped, and each text block gets a role from its tag and its size relative to the slide."""
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import sync_playwright

_JS = """() => {
  const skip = '.slide-num, .progress-track, .progress-bar, .slide-watermark, .ss-wire, .swipe, .sing-foot, [class*="brand"], svg, script, style, head';
  const blocks = [];
  const groups = new Map();
  // the repeated container a block sits in (a card, a row, an option): the nearest ancestor with a sibling of the same tag and first class (`card step s1`, `card step s2`)
  const groupOf = (el) => {
    let found = null;
    for (let p = el.parentElement; p && p !== document.body && p.parentElement; p = p.parentElement) {
      const cls = String(p.className).split(' ')[0];
      if (cls && [...p.parentElement.children].some(c => c !== p && c.tagName === p.tagName && String(c.className).split(' ')[0] === cls)) found = p;   // the outermost wins: a card, not its pro/con rows
    }
    if (!found) return -1;
    if (!groups.has(found)) groups.set(found, groups.size);
    return groups.get(found);
  };
  const walk = (el) => {
    if (el.matches && el.matches(skip)) return;
    const kids = [...el.children].filter(c => !(c.matches && c.matches(skip)));
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    const inline = kids.length && kids.every(c => /^(STRONG|EM|B|I|SPAN|A|BR|SMALL|MARK)$/.test(c.tagName) && !c.children.length || c.tagName === 'BR');
    if (own && (!kids.length || inline) || (!kids.length && el.innerText && el.innerText.trim())) {
      const r = el.getBoundingClientRect(), s = getComputedStyle(el);
      if (r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity) > 0.05) {
        blocks.push({tag: el.tagName.toLowerCase(), cls: (el.className && el.className.baseVal === undefined) ? el.className : '',
          text: el.innerText.replace(/\\s+/g, ' ').trim(), size: Math.round(parseFloat(s.fontSize)), weight: parseInt(s.fontWeight) || 400,
          top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), group: groupOf(el), italic: s.fontStyle === 'italic', upper: s.textTransform === 'uppercase'});
      }
      return;
    }
    if (own) {
      // own text next to block children (a title, then a detail and a source block in one span): the leading run of
      // text and inline tags is one block, the rest is walked as usual
      const isInline = c => /^(STRONG|EM|B|I|SPAN|A|BR|SMALL|MARK)$/.test(c.tagName) && !c.children.length;
      const run = [], rest = [];
      for (const n of el.childNodes) {
        if (!rest.length && (n.nodeType === 3 || (n.nodeType === 1 && isInline(n) && !(n.matches && n.matches(skip))))) run.push(n);
        else if (n.nodeType === 1) rest.push(n);
      }
      const text = run.map(n => (n.nodeType === 1 && getComputedStyle(n).display !== 'inline' ? ' ' : '') + n.textContent).join('').replace(/\\s+/g, ' ').trim();
      if (text) {
        const range = document.createRange();
        range.setStartBefore(run[0]); range.setEndAfter(run[run.length - 1]);
        const r = range.getBoundingClientRect(), s = getComputedStyle(el);
        if (r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity) > 0.05)
          blocks.push({tag: el.tagName.toLowerCase(), cls: (el.className && el.className.baseVal === undefined) ? el.className : '',
            text, size: Math.round(parseFloat(s.fontSize)), weight: parseInt(s.fontWeight) || 400,
            top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), group: groupOf(el), italic: s.fontStyle === 'italic', upper: s.textTransform === 'uppercase'});
      }
      rest.filter(c => !(c.matches && c.matches(skip))).forEach(walk);
      return;
    }
    kids.forEach(walk);
  };
  walk(document.body);
  return blocks;
}"""


@dataclass
class Element:
    role: str
    text: str
    size: int
    weight: int
    top: int
    bottom: int = 0
    group: int = -1     # elements sharing a number sit in the same repeated container (a card, a row); -1 = none


@dataclass
class SlideView:
    n: int
    file: str
    purpose: str
    elements: list[Element]
    notes: list[str]

    def text(self) -> str:
        # elements of one card or row carry its number, so a reader sees which clue goes with which claim
        return "\n".join(f"[{e.role}{' · bloc ' + str(e.group + 1) if e.group >= 0 else ''}] {e.text}" for e in self.elements)


def _role(b: dict, largest: int, body: int) -> str:
    if b["tag"] in ("h1", "h2"):
        return "title"
    if b["upper"] and b["size"] <= body + 4:
        return "label"
    if b["size"] >= largest - 2 and b["size"] >= 1.4 * body:
        return "title"
    if b["italic"] and b["size"] >= body:
        return "quote-or-aside"
    if b["size"] >= 1.15 * body and b["weight"] >= 600:
        return "heading"
    if b["size"] < 0.85 * body:
        return "small-print"
    return "text"


def view_slide(page, n: int, path: Path, purpose: str = "", notes: list[str] | None = None) -> SlideView:
    page.goto(Path(path).resolve().as_uri(), wait_until="load")
    page.evaluate("document.fonts.ready")
    blocks = page.evaluate(_JS)
    sizes = sorted(b["size"] for b in blocks) or [24]
    body = sizes[len(sizes) // 2]                       # the median is the running text
    largest = max(sizes)
    blocks.sort(key=lambda b: (b["top"] // 12, b["left"]))
    elements = [Element(_role(b, largest, body), b["text"], b["size"], b["weight"], b["top"], b["bottom"], b["group"]) for b in blocks]
    return SlideView(n, Path(path).name, purpose, elements, notes or [])


def view_deck(manifest) -> list[SlideView]:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        views = [view_slide(page, s.n, s.path, s.purpose, s.notes) for s in manifest.slides]
        browser.close()
    return views
