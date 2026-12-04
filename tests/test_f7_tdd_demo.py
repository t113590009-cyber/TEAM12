import pytest


def score_matches_breakdown(total_score, breakdown):
    calculated_total = sum(breakdown.values())
    return total_score == calculated_total


@pytest.mark.normal
def test_score_matches_breakdown():
    breakdown = {
        "wanted_ratio": 40.0,
        "preferred_days": 20.0
    }

    total_score = 60.0

    assert score_matches_breakdown(total_score, breakdown) is True