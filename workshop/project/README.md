# The final project

The files for the final project of the *Coding with AI Agents* course. The steps are in [docs/workshop-project.md](../../docs/workshop-project.md).

| Path | What it holds |
| :-- | :-- |
| `BRIEF.md` | Part 1: the job, what is fixed and what you decide |
| `PROJECT-RECORD.md` | The record you copy and fill in, for both parts |
| `get_photos.py` | Fetches 21 photos and one published model, and checks each file |
| `photos.csv` | The 21 photos: their labelled counts, their SHA-256 and where they sit in the dataset |
| `score.py` | Compares your counts with the labels, beside the score for always answering zero |
| `solution/` | One finished answer: spec, tool, tests and the counts it gave. Look at it last |

**The photos** are from Deleña et al., [Annotated light-trap rice pest image dataset](https://doi.org/10.5281/zenodo.20066074), CC BY 4.0; `get_photos.py` renames them and changes nothing else. They were chosen by a rule, before any model was run on them for this project: take the photos that are validation photos in both versions of this repository's [split](../../data/split_manifest.json), sort them by number of labelled insects, then by name, and keep every second one.
