# Spec: count the pests in a folder of photos

One answer to the [brief](../BRIEF.md). Yours can differ and still be right.

**For:** a person who counts trap photos by hand and wants a first count to correct. **Not for:** deciding whether or how to treat a field.

1. Read every `.jpg`, `.jpeg` and `.png` in the folder, whatever the case of the ending, in name order. Ignore other files and subfolders.
2. Prepare each photo and read the model's output as the [inference contract](../../../docs/inference-contract.md) says.
3. Count a detection when its score is 0.48 or higher. Report the two species only, never sex.
4. Write `yes` in `check` when any counted insect scores below 0.63, or when more than 30 insects are counted in total. Otherwise write `no`.
5. When a photo cannot be opened, name it on the error output, leave it out of `counts.csv`, count the others, and end with exit code 1.
6. When the folder has no photos, or the folder or model is missing, say so, write nothing and end with exit code 2.
7. Never give advice about treatment. Print that counts are not validated in the field.

**Pass mark, set before the first run:** 80% of the 21 photos counted right by `score.py`. That is this repository's own gate for count accuracy ([requirements](../../../docs/requirements.md)).

**Known limits:** the model's threshold was chosen on a set of photos that includes these 21, so the score here will look a little better than on new photos. All of them come from one dataset.
