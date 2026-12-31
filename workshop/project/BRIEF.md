# The job: count the pests in a folder of photos

Someone empties a light trap each night, photographs the tray, and counts two rice pests by hand: rice black bug (RBB) and white stemborer (WSB). They want a first count for a whole folder of photos, and to know which photos to check themselves.

Build a command-line tool that does this with a trained model:

```text
python count_photos.py photos --model model.onnx --out counts.csv
```

**What is fixed**, so that `score.py` can read your result:

- `counts.csv` has the columns `file`, `rbb`, `wsb` and `check`, with one row per photo.
- `file` is the photo's name, for example `tray-01.jpg`. `rbb` and `wsb` are whole numbers.
- The model is `model.onnx` (RF-DETR-M). Its input is 576 by 576 pixels and its counting threshold is 0.48. How to prepare a photo and read the model's output is in the [inference contract](https://github.com/kurtvalcorza/rice-pest-detector/blob/main/docs/inference-contract.md); `get_photos.py` puts a copy next to this brief.

**What you decide**, in your spec, before any code exists:

- When does a photo need a person to check it, and what goes in the `check` column?
- What happens with a photo that cannot be opened, an empty folder or a file that is not a photo?
- What share of photos must be counted right for the tool to be useful? Write the number down before you run the model.
- What must the tool never say or do?
