"""One live test against the real Gemini API.

Skipped by default. Run it with:  NECTAR_LIVE=1 python -m pytest tests/test_evaluation_live.py
(needs GEMINI_API_KEY and GEMINI_MODEL in backend/.env)
"""
import os

import pytest

from app.contracts import AiState, default_profile
from app.evaluation import EvalCache, GenAIProvider, Quota, evaluate, load_config
from helpers import make_opp, run

pytestmark = pytest.mark.skipif(
    os.environ.get("NECTAR_LIVE") != "1", reason="live test: set NECTAR_LIVE=1"
)


@pytest.mark.live
def test_live_gemini_roundtrip(tmp_path):
    config = load_config()
    if config.missing():
        pytest.skip("set " + " and ".join(config.missing()) + " in backend/.env")
    db = tmp_path / "live.sqlite3"
    result = run(
        evaluate(make_opp(), default_profile(), GenAIProvider.from_config(config),
                 Quota(db, config.rpm, config.rpd), EvalCache(db))
    )
    assert result.state == AiState.DONE, result.reason
    assert result.model_name == config.model
    assert result.fit_score is not None
