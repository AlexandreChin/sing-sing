"""Models for the CADRAGE & LOGIQUE carousel.

The archetype for an opinion piece, in two versions that share this file:
- version 1 (7 slides): the speaker's case (the facts it leans on, then its thesis and
  solution), the blind spot of that solution, the levers that answer it, and the
  arbitrage left to the reader;
- version 2 (9 slides, `resume` present): the article made visible (a card on the hook),
  what it says, its reasoning, one moment (an example quoted word for word), its solution,
  the limits of that solution, the levers that go beyond it, and the arbitrage, closing on
  the premise the article takes for granted. Every content slide ends on a reflex box.
Older decks (version 1) still load and render. Separate from the format-agnostic
ArticleFullAnalysis.
"""
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field, model_validator


class CadrageHook(BaseModel):
    title: str    # slide 1 — v1: the hook, ≤64 characters; v2: the author's central claim, word for word
    promise: str = ""  # v1 — « Décryptage d'une prise de position sur … »
    # version 2: the article made visible under the photo
    signature: str = ""      # who said it: « Daron Acemoglu et Simon Johnson »
    article_title: str = ""  # the article's own title
    article_ref: str = ""    # publisher · publication · date
    tagline: str = ""        # the promise, on two lines: « …, ses angles morts : **à vous de trancher**. »


class CadrageNote(BaseModel):
    """One line under a card: a source to check, or a remark (a citation, a context)."""
    kind: Literal["source", "remark"] = "source"
    text: str


class CadrageStatement(BaseModel):
    claim: str         # the line that carries the point
    detail: str = ""   # its explanation, one size down


class CadrageFigure(BaseModel):
    value: str         # « 95% », « × 8 »
    label: str
    compare: str = ""  # the term of comparison, when the speaker gives one


class CadrageConstat(BaseModel):  # slide 2 — the facts the speaker leans on
    title: str
    figures: list[CadrageFigure] = Field(default_factory=list)  # 2 to 4
    claim: str = ""
    detail: str = ""


class CadrageThese(BaseModel):  # slide 3 — what the speaker concludes and proposes
    title: str
    these: CadrageStatement
    solution: CadrageStatement
    notes: list[CadrageNote] = Field(default_factory=list)      # under the thesis


class CadrageAngleMort(BaseModel):  # slide 4 — what the solution risks, from outside the speaker's frame
    title: str         # the catchy line: a headline, as a press title would put it
    claim: str
    detail: str = ""
    notes: list[CadrageNote] = Field(default_factory=list)
    second: CadrageStatement | None = None      # a second card: a different blind spot, never a restatement of the first
    second_notes: list[CadrageNote] = Field(default_factory=list)


class CadrageLever(BaseModel):
    title: str
    detail: str
    note: CadrageNote | None = None   # an optional remark or source under the lever


class CadrageDepassement(BaseModel):  # slide 5 — the levers that attenuate the risk, at a cost
    title: str
    lead: str
    levers: list[CadrageLever] = Field(default_factory=list)    # 3


class CadrageOption(BaseModel):
    question: str
    pro: str
    con: str


class CadragePremise(BaseModel):
    """v2, under the gauge: the question the arbitrage rests on, which the article takes for granted."""
    title: str     # « Et pourquoi donc **partager** ? »
    text: str      # the two readings that settle the choice, in a sentence or two
    reading: str = ""   # optional pointers to read; `*x*` is italic
    label: str = ""     # the small caps line above the title; empty = « La question qui départage vraiment »


class CadrageBoussole(BaseModel):  # v1 slide 6 / v2 slide 8 — the arbitrage: two questions, each with its pro and con
    title: str
    options: list[CadrageOption] = Field(default_factory=list)  # 2
    # version 2
    lead: str = ""
    pole1: str = ""
    pole2: str = ""
    premise: CadragePremise | None = None


class CadrageAxe(BaseModel):
    """The arbitrage the deck leads to, fixed before any slide is written. No slide shows it."""
    title: str       # « A ou B », in neutral words of equal weight
    variable: str    # the one variable being set
    position1: str   # the speaker's way
    position2: str   # the opposite setting
    thesis: str      # the speaker's thesis, in his frame
    premise: str = ""  # v2: what the thesis takes for granted, which the last slide questions (empty = none)


# ── version 2 ───────────────────────────────────────────────────────────────

class CadrageReflex(BaseModel):
    """The box at the foot of a content slide, where the bird perches: a lens, the question to ask
    of what was just read, and where to look for it on this very slide (« Ici : … »)."""
    lens: str       # a canonical lens name (« Causalité », « Logique »…) or « Qui agit »
    question: str
    here: str       # without the leading « Ici : »


class CadrageRow(BaseModel):
    label: str
    text: str
    icon: str = ""  # a key of the renderer's ICONS; empty = the slide's default sequence


class CadrageResume(BaseModel):   # slide 2 — what the article says, in its frame
    title: str
    lead: str
    rows: list[CadrageRow] = Field(default_factory=list)   # 4: the constat, the explanation, the solution, what is at stake
    reflex: CadrageReflex | None = None


class CadrageLogiqueCard(BaseModel):
    tag: str
    claim: str
    clue: str = ""   # the article's own landmark for the claim (a date, an example), `**x**` in bold


class CadrageLogique(BaseModel):   # slide 3 — the reasoning as a thread of three steps, in its frame
    title: str
    lead: str
    cards: list[CadrageLogiqueCard] = Field(default_factory=list)   # 3
    reflex: CadrageReflex | None = None


class CadrageMoment(BaseModel):   # slide 4 — one example, quoted word for word, and what it shows
    title: str
    lead: str = ""   # optional line under the title: what kind of case it is (older decks have none)
    quote: str       # verbatim from the source; `**x**` marks the key words
    reading: str     # one line that ties the example to the thesis
    reflex: CadrageReflex | None = None


class CadrageSolution(BaseModel):   # slide 5 — the article's solution, in its frame
    title: str
    lead: str
    rows: list[CadrageRow] = Field(default_factory=list)   # 4 to 5
    reflex: CadrageReflex | None = None


class CadrageLimiteCard(BaseModel):
    claim: str
    detail: str = ""
    clue: str = ""   # where to look, outside the article: an organisation and what one finds there
    icon: str = ""


class CadrageLimites(BaseModel):   # slide 6 — the limits of the solution, outside the article's frame
    title: str
    lead: str
    cards: list[CadrageLimiteCard] = Field(default_factory=list)   # 2
    reflex: CadrageReflex | None = None


class CadrageLeviers(BaseModel):   # slide 7 — what goes beyond the article, outside its frame
    title: str
    lead: str
    levers: list[CadrageLever] = Field(default_factory=list)   # 3
    reflex: CadrageReflex | None = None


class CadragePresentation(BaseModel):
    # The post's own copy, not slide content: the Instagram caption.
    caption: str = ""
    axe: CadrageAxe | None = None   # not rendered: what every slide is written toward
    hook: CadrageHook
    # version 1 (7 slides)
    constat: CadrageConstat | None = None
    these: CadrageThese | None = None
    angle_mort: CadrageAngleMort | None = None
    depassement: CadrageDepassement | None = None
    # version 2 (9 slides): `resume` marks it
    resume: CadrageResume | None = None
    logique: CadrageLogique | None = None
    moment: CadrageMoment | None = None
    solution: CadrageSolution | None = None
    limites: CadrageLimites | None = None
    leviers: CadrageLeviers | None = None
    boussole: CadrageBoussole | None = None   # both versions

    @property
    def is_v2(self) -> bool:
        return self.resume is not None

    @model_validator(mode="after")
    def _complete(self):
        need = (("resume", "logique", "moment", "solution", "limites", "leviers", "boussole") if self.is_v2
                else ("constat", "these", "angle_mort", "depassement", "boussole"))
        missing = [n for n in need if getattr(self, n) is None]
        if missing:
            raise ValueError(f"a {'9' if self.is_v2 else '7'}-slide deck needs {', '.join(need)} — missing: {', '.join(missing)}")
        return self


class CadrageDocument(BaseModel):
    """Output of the extractor: the full analysis + the carousel presentation layer."""
    analysis: "ArticleFullAnalysis"  # noqa: F821  (resolved at runtime)
    presentation: CadragePresentation


from models.full_analysis import ArticleFullAnalysis  # noqa: E402
CadrageDocument.model_rebuild()
