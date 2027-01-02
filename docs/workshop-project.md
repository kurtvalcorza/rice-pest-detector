# Final project: build a small AI solution

This is the last self-paced step of the *Coding with AI Agents* course. You build a small, tested AI solution with an agent and say what it cannot do. You do it twice: first a job we set, where you can compare your answer with ours, then an idea of your own.

**Before you start:** [Modules 0 to 5](workshop-setup.md), with Exercise 3. You need Git, `uv` and your agent ([setup.md](setup.md)). You do not need the optional Modules 6 to 10 or a GPU, and you do not train a model.

**Time:** allow about 2 to 3 hours for Part 1 and 4 to 7 hours for Part 2, in several sittings. These are estimates; nobody has timed the project with a class yet.

**What you will have at the end:** a tool that runs on your computer, tests that pass without the model, a score on labelled examples beside the score for doing nothing, and a record of what you did not test.

## Part 1. Count pests in a folder of photos

The job is in [`workshop/project/BRIEF.md`](../workshop/project/BRIEF.md). You use a published model, so the work is everything around it: preparing photos, reading the model's output, handling bad files and checking the result.

### Step 1. Get the photos and the model

From your clone of this repository, with `agents-practice` next to it ([Module 0](workshop-setup.md#make-a-practice-folder)):

```bash
cd workshop/project
uv run --no-project --python 3.12 python get_photos.py ../../../agents-practice/count-pests
cd ../../../agents-practice/count-pests
git init
```

This fetches 21 photos and a 122 MB model, which takes a few minutes, and checks each file against its SHA-256. It also copies the brief, the record, the scoring script and the inference contract into your folder. It reads the photos out of the dataset's [archive on Zenodo](https://doi.org/10.5281/zenodo.20066074) without downloading all 1 GB of it. Create a `.gitignore` with these lines, so that the model and photos stay out of Git, then commit the rest:

```text
__pycache__/
model.onnx
photos/
```

The model was trained without these photos. Its counting threshold, though, was chosen on a set that includes them, so expect a slightly better score here than on new photos ([evaluation record](evaluation-record.md)).

### Step 2. Count three photos yourself

Open three photos from `photos/`, count the insects, then look in `truth.csv`. Did you agree with the labels? Would another person? That is how sure you can be of any score you get later. The labels are not documented as checked by experts ([dataset card](dataset-card.md)).

### Step 3. Write the spec and the pass mark

Write `SPEC.md` with your agent: numbered rules that someone could test, and an answer to each question under "What you decide" in the brief. Ask the agent what is still unclear, and answer it yourself. Then fill in parts 1 to 4 of `PROJECT-RECORD.md`.

**Commit the pass mark before you run the model.** A mark chosen after you see the result can always be met. Choosing the analysis after seeing the data makes a test set unreliable ([Dwork et al., 2015](https://doi.org/10.1126/science.aaa9375)).

### Step 4. Plan, then build with a fake model

Ask for a plan first, and approve one milestone at a time. A good order:

1. **Rules on made-up scores:** counting, the threshold and the `check` column.
2. **Preparing a photo:** size, colour order and photos taken sideways.
3. **The folder:** name order, a broken file, an empty folder.
4. **The real model,** last.

Use a fake model in the tests for steps 1 to 3: a small function that returns scores you chose. The tests then run in seconds and give the same answer every time. Watch each test fail before the code exists. For each number in your spec, test both sides of its edge.

For the packages, tell your agent to use the versions this repository pins, through `uv` and without installing anything else:

```bash
uv run --no-project --python 3.12 --with numpy==2.5.4 --with pillow==13.0.0 --with onnxruntime==1.28.0 python -m unittest
```

[ONNX Runtime](https://onnxruntime.ai/docs/get-started/with-python.html) runs the model file; its page shows the few lines it takes.

### Step 5. Run it and score it

```bash
uv run --no-project --python 3.12 --with numpy==2.5.4 --with pillow==13.0.0 --with onnxruntime==1.28.0 python count_photos.py photos --model model.onnx --out counts.csv
uv run --no-project --python 3.12 python score.py counts.csv truth.csv --pass-mark 0.8
```

Use your own pass mark. A photo counts as right when both species are within 10% of the label, or within 1 when the label is under 10, the same rule as this repository's [requirements](requirements.md). The script also prints what always answering zero would score. Write the result in your record, whatever it is.

**If the score is low, look for a bug before you blame the model.** Pick one wrong photo and follow it step by step: size, colour order, scores, threshold, species. Do not change the threshold to raise the score: you would be fitting the tool to these 21 photos.

### Step 6. Compare with ours

Now open [`workshop/project/solution/`](../workshop/project/solution/): a [spec](../workshop/project/solution/SPEC.md), a tool, twelve tests and [its counts](../workshop/project/solution/expected-counts.csv).

<details>
<summary>What our answer scored, and what it means</summary>

- **17 of 21 photos right (81%)**, against a pass mark of 80% set beforehand. Always answering zero gets 5 of 21 (24%).
- **That is a pass by one photo.** With only 21 photos, a 95% interval for the true share runs from about 60% to 92% ([Wilson method](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)), and that treats the photos as independent. It is enough to say the tool works, not to say how good the model is.
- **All four wrong photos were marked `yes` in `check`**, so a person would have looked at them. So were nine right ones: 13 of 21 photos needed a check. A flag that is on this often saves less work.
- **If your counts differ from ours on many photos**, compare how you prepare the photo with the [inference contract](inference-contract.md). The usual causes are colour order, a missing division by 255 and extra normalisation.

</details>

**Done when:** your tests pass without the model, `score.py` runs on your counts, and parts 5 to 7 of your record are filled in. Meeting the pass mark is not required. Reporting it honestly is.

## Part 2. Your own idea

Do the same steps on a problem you care about. Keep it small: one input, one model, one output that you can check by hand.

### Step 1. Choose an idea you can check

| Ask | A good sign | Choose something else if |
| :-- | :-- | :-- |
| Can I tell a right answer from a wrong one? | You could label 20 examples in an hour | Two people would often disagree |
| What if it is wrong? | Someone notices and loses a minute | It affects health, money, safety, work or someone's rights |
| May I use the examples? | They are yours or openly licensed | They hold personal, confidential or client data |
| Does a model for this exist? | One runs on your computer, with a clear licence | You would have to train one first |

Ideas that fit: sort your own photos into a few folders, find the total on your own receipts, count one kind of object in photos you took, or group short public comments by topic.

### Step 2. Choose a model and read its card

Look on a public model site, for example Hugging Face or Kaggle (named as examples, not as a recommendation). Check four things and write them in your record:

- **Its licence**, and whether that covers your use. On Hugging Face, a model's page [states its licence](https://huggingface.co/docs/hub/repositories-licenses).
- **Its intended use and limits.** A model card [should describe both](https://huggingface.co/docs/hub/model-cards). If there is no card, choose another model.
- **Its file format.** Loading a pickle file, a common format for model weights, [can run code on your computer](https://huggingface.co/docs/hub/security-pickle). Prefer ONNX or safetensors, from a publisher you have reason to trust.
- **Its size.** Can your computer load it?

### Step 3. Label about 20 examples before you run anything

Label them yourself, without the model's answers in front of you. Include hard and ordinary cases, and at least one where the right answer is "nothing here". Check that the model was not trained on them; if you cannot tell, use examples you made yourself.

Then write the pass mark, and work out what the simplest answer would score: always zero, or always the most common label. Commit both.

### Step 4. Spec, plan, build, score

Follow steps 3 to 5 of Part 1. Copy the parts that carry over: rules with numbers, a fake model in the tests, one milestone at a time and a score beside the simplest answer. You will need your own scoring script; ask the agent to adapt `score.py`, then test it on answers you worked out by hand.

If you change the tool after seeing the score, your 20 examples have helped to build it. Label about 10 new ones for a final check, and use them once.

### Step 5. Make it safe to share

- [ ] No key, password, personal photo or client data in the folder **or in Git's history**. Check with `git log -p` as well as `git status`.
- [ ] The README says what it is for, what it is not for, and how to run it.
- [ ] The model and the examples are credited, with their licences. CC BY 4.0, for example, asks for [credit, a link to the licence and a note of what you changed](https://creativecommons.org/licenses/by/4.0/).
- [ ] The score appears with the number of examples and the simplest answer's score.
- [ ] Part 7 of the record, "What this does not show", is filled in.
- [ ] Someone else followed your README from the start, and it worked.
- [ ] You said how you used an AI agent, and you have read all of the code you are sharing.

**Done when:** a person who has never seen your project can run it, and can tell from your record when not to trust it.

## Check yourself

| | Not yet | Done |
| :-- | :-- | :-- |
| **Spec** | "Counts accurately" | Numbered rules, each with a test |
| **Pass mark** | Written after the first score | Committed before it |
| **Tests** | Only run with the real model | Pass without it, on both sides of each edge |
| **Score** | One percentage | With the number of examples and the simplest answer's score |
| **Limits** | "May make mistakes" | Names what was not tested and which cases fail |
| **You** | "The agent did it" | You can explain each file and what you corrected |

## Where this leaves you

You can take a small idea to a tool that works, with evidence. You have not shown that it is ready for other people to depend on. That takes tests on new data from the place it will be used, someone to look after it, and a way to notice when it goes wrong. [Module 9](workshop-advanced/module-9-mlops.md) follows those stages for this repository's own model, including the ones it has not passed.

Share what you built, or ask for help, in [Discussions](https://github.com/kurtvalcorza/rice-pest-detector/discussions).
