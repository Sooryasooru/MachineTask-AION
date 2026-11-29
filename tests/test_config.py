"""Settings must come from the environment, with sensible defaults."""

from app.config import Settings


def test_default_refusal_threshold() -> None:
    # Set on the practice set in week one and never re-tuned (see README).
    assert Settings().refusal_threshold == 0.05
