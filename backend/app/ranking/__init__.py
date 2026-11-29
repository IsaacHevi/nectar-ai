"""Phase 5: scoring and ranking. Pure functions; no AI, network, or DB."""
from app.ranking.rank import rank
from app.ranking.score import apply_score, score_opportunity

__all__ = ["score_opportunity", "apply_score", "rank"]
