# Spec: count one photo

A detection is one insect the model thinks it saw: a species code and a score from 0 to 1.
`RBB` is rice black bug and `WSB` is white stemborer.

`count_photo(detections)` in `counting.py` takes a list such as `[("RBB", 0.91), ("WSB", 0.52)]`
and returns a dictionary such as `{"RBB": 1, "WSB": 1, "reasons": ["low_confidence"]}`.

1. Count a detection when its score is 0.48 or higher. Ignore the rest.
2. Always return a count for both species, 0 when there are none.
3. Add the reason `"low_confidence"` when any counted detection scores below 0.64.
4. Add the reason `"crowded"` when more than 30 insects are counted, both species together.
5. When both reasons apply, list `"low_confidence"` first. When neither applies, return an empty list.

Out of scope: reading photos, running the model, and any advice about treating pests.
