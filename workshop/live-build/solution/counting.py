"""Turn a model's detections on one photo into counts and review reasons. The rules are in SPEC.md."""

COUNT_FROM = 0.48
REVIEW_BELOW = 0.64
CROWDED_ABOVE = 30


def count_photo(detections):
    counted = [(species, score) for species, score in detections if score >= COUNT_FROM]
    reasons = []
    if any(score < REVIEW_BELOW for _species, score in counted):
        reasons.append("low_confidence")
    if len(counted) > CROWDED_ABOVE:
        reasons.append("crowded")
    return {
        "RBB": sum(species == "RBB" for species, _score in counted),
        "WSB": sum(species == "WSB" for species, _score in counted),
        "reasons": reasons,
    }
