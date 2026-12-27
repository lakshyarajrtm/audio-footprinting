"""Rank candidates by offset agreement and reject weak or ambiguous matches."""

from fingerprint import HOP_LENGTH, SAMPLE_RATE
from index import match


def recognize(database, audio, *, min_votes=12, min_coverage=0.02, min_ratio=1.5):
    votes, names, query_count = match(database, audio)
    candidates = {}
    for track_id, offset in votes:
        # Neighboring offsets account for a query that starts between STFT hops.
        score = sum(votes[track_id, offset + delta] for delta in (-1, 0, 1))
        candidate = score, votes[track_id, offset], -offset
        if track_id not in candidates or candidate > candidates[track_id]:
            candidates[track_id] = candidate

    ranked = sorted(candidates, key=lambda track_id: (
        -candidates[track_id][0], names[track_id]
    ))
    if not ranked:
        return {
            "track": None, "candidate": None, "offset_seconds": None,
            "votes": 0, "runner_up_votes": 0, "coverage": 0.0,
            "query_fingerprints": query_count,
        }

    winner = ranked[0]
    score, exact_votes, negative_offset = candidates[winner]
    runner_up = candidates[ranked[1]][0] if len(ranked) > 1 else 0
    coverage = exact_votes / query_count
    accepted = (
        score >= min_votes
        and coverage >= min_coverage
        and score >= min_ratio * runner_up
    )
    return {
        "track": names[winner] if accepted else None,
        "candidate": names[winner],
        "offset_seconds": -negative_offset * HOP_LENGTH / SAMPLE_RATE,
        "votes": score,
        "runner_up_votes": runner_up,
        "coverage": coverage,
        "query_fingerprints": query_count,
    }
