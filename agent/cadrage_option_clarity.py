"""Clarity at generation time: once a step has written its options, the cold reader reads each one as the slide it would
make (after the slides already fixed, and nothing else). An option with a blocking gap goes back to the model once,
with the article, so the missing fact can come from the source: the rewrite is checked against the step's hard rules
(caps included, the retry loop names the exact limit) and replaces the option only if it passes. Advisory: a failure
keeps the option as it was. Opt-in (`CLARIFY` in `cadrage_adapt_agent`, `--clarify` on produce / adapt / choose)."""
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent._base import _call_with_retry
from agent.cadrage_pick_read import SLIDE_OF, slide_block
from tools.deck_cold_read import read_text

_PROMPT = Path(__file__).parent / "prompts" / "cadrage_steps" / "clarify.md"
_ICON_LINE = re.compile(r"^(pro|con)\d$")     # compass lines carry a ✓ / ✗ icon the reader cannot see


def blocking_gaps(step, option, fragments: dict, no_api: bool) -> list:
    """The blocking gaps the reader finds on the slide this option would make."""
    from agent.cadrage_adapt_agent import to_fragment
    n = SLIDE_OF[step.name]
    earlier = [slide_block(SLIDE_OF[k], v) for k, v in sorted(fragments.items(), key=lambda kv: SLIDE_OF.get(kv[0], 99))
               if SLIDE_OF.get(k, 99) < n and isinstance(v, dict) and v]
    read = read_text(earlier, slide_block(n, to_fragment(step, option)), f"clarity {step.name} {option.id}", no_api)
    icon_text = [str(v).replace("**", "") for k, v in option.fields.items() if _ICON_LINE.match(k)]
    return [g for g in read.gaps if g.severity == "bloquant" and not any(g.quote in t for t in icon_text)]


def rewrite_option(step, option, gaps, fragments: dict, article_text: str | None, no_api: bool) -> dict:
    """The option's fields rewritten to close `gaps`; raises when the answer is not valid."""
    from agent.cadrage_adapt_agent import field_errors
    model = step.option_model

    def validator(data):
        return field_errors(step.name, model.model_validate(data).model_dump(mode="json"), fragments, article_text)[0]

    message = "\n\n---\n\n".join([
        f"ARTICLE:\n{(article_text or '').strip()}",
        _PROMPT.read_text(encoding="utf-8"),
        "FIELDS OF THE OPTION:\n" + "\n".join(f"{k}: {v}" for k, v in option.fields.items()),
        f"WHY THE OPTION WAS WRITTEN: {option.reason}",
        "GAPS THE READER FOUND (blocking):\n" + "\n".join(f"- « {g.quote} » ({g.kind}) : {g.why}" for g in gaps)])
    data = _call_with_retry(message, model.model_json_schema(), validator, no_api=no_api,
                            label=f"clarify {step.name} {option.id}")
    return model.model_validate(data).model_dump(mode="json")


def clarify(step, options: list, fragments: dict, article_text: str | None, no_api: bool) -> int:
    """Rewrite in place the options whose slide has a blocking gap; returns how many were rewritten."""
    if step.name not in SLIDE_OF or step.option_model is None:
        return 0

    def one(option) -> bool:
        try:
            gaps = blocking_gaps(step, option, fragments, no_api)
            if not gaps:
                return False
            option.fields = rewrite_option(step, option, gaps, fragments, article_text, no_api)
            return True
        except Exception as e:      # advisory: the option stays as it was
            print(f"  ⚠  clarity {step.name} {option.id} ignored: {type(e).__name__}: {e}", file=sys.stderr)
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        return sum(pool.map(one, options))
