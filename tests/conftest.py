"""No test reaches a model through the plan review: a test of the review fakes it, and the others get a fast failure
(which the plan step reports as a warning and goes on)."""
import pytest


@pytest.fixture(autouse=True)
def _no_real_plan_review_call(monkeypatch):
    def refuse(*args, **kwargs):
        raise RuntimeError("the plan review model call is not faked in this test")
    monkeypatch.setattr("tools.plan_review._call_with_retry", refuse)
