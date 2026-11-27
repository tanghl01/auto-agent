from scripts.run_erdos866_llm_self_review_triple_20260718 import (
    aggregate_recommendation_view,
)


def review(conference_seven, journal):
    return {
        "recommendations": {
            "conference": {
                "seven_point": {"decision": conference_seven},
            },
            "journal": {"decision": journal},
        }
    }


def test_recommendation_aggregate_reports_unanimous_consensus():
    reviews = [
        review("weak_accept", "minor_revision"),
        review("weak_accept", "minor_revision"),
        review("weak_accept", "minor_revision"),
    ]

    aggregate = aggregate_recommendation_view(reviews, "conference_seven_point")

    assert aggregate == {
        "values": ["weak_accept", "weak_accept", "weak_accept"],
        "counts": {"weak_accept": 3},
        "unanimous": True,
        "consensus": "weak_accept",
        "majority": "weak_accept",
    }


def test_recommendation_aggregate_reports_nonunanimous_majority():
    reviews = [
        review("accept", "accept"),
        review("weak_accept", "minor_revision"),
        review("weak_accept", "minor_revision"),
    ]

    aggregate = aggregate_recommendation_view(reviews, "journal_five_point")

    assert aggregate["values"] == ["accept", "minor_revision", "minor_revision"]
    assert aggregate["counts"] == {"accept": 1, "minor_revision": 2}
    assert aggregate["unanimous"] is False
    assert aggregate["consensus"] is None
    assert aggregate["majority"] == "minor_revision"
