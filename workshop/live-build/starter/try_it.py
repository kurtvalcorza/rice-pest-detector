"""Run your rule on three made-up trays: uv run --no-project python try_it.py"""

from counting import count_photo

TRAYS = {
    "Quiet night": [("RBB", 0.93), ("WSB", 0.88), ("WSB", 0.31)],
    "Blurry photo": [("RBB", 0.71), ("RBB", 0.52), ("WSB", 0.49)],
    "Swarm": [("WSB", 0.9)] * 34 + [("RBB", 0.85)] * 3,
}

for name, detections in TRAYS.items():
    result = count_photo(detections)
    review = ", ".join(result["reasons"]) or "no review needed"
    print(f"{name}: rice black bug {result['RBB']}, white stemborer {result['WSB']} ({review})")
