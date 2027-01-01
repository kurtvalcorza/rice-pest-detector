# Related literature and method review

**Status:** first version, 2026-12-31. Literature searched the same day.

Two terms come up throughout. **YOLO** is a widely used family of object detectors. **RT-DETR**, used in our demo app, belongs to a newer family built on transformers.

This page does two things. [Part 1](#part-1-related-work) sets the project beside published work on counting insects from trap photos. [Part 2](#part-2-review-of-our-method) compares each main choice in our method with published practice, and says where ours is weaker.

**In short:**

- **Supported (5 of 12 choices, some only in part):** splitting photos by capture session, judging models by their counts, choosing the counting threshold on photos it is not scored on, three random starts per model, and intervals grouped by session. Three starts can show only large gaps. We found no published basis for our count rule (each species within 10%, or within 1 insect below 10).
- **Mixed (4 choices):** RT-DETR as the demo model, one small image with no tiles, female and male classes, and the "please review" flag. We trained one YOLO-type model, YOLOX-L, with the same recipe, and RT-DETR (r50-v5) counted better on these photos. We have not tried other YOLO models or training methods, so we cannot say RT-DETR was the best choice.
- **Weaker than the better studies:** labels no expert has checked, no count test on an Android phone, and no field test. Two supported choices also have a weaker side: our published figures rest on split v1, which does not keep sessions apart, and the training checkpoint is chosen on the validation photos it is scored on.
- This page changes no rule, gate, threshold or pass mark. Part 2 was written before any result of the [split v2 runs](evaluation-record.md#split-v2-runs-fixed-2026-12-29-validation-only) was read, so those results did not shape it.

## How the literature was searched

This is a focused review, **not a systematic one**. One reader made 13 searches in the Consensus index and chose papers for how closely they match our task or our method. Papers will have been missed, and "we found none" means only that these searches found none.

The searches covered light-trap rice pest detection; rice black bug and white stemborer; counting small and crowded insects; transformer detectors against YOLO; counting on phones; generalisation and data leakage; score calibration; label errors; insect sex recognition; repeated training runs; differences between human counters; image tiling; and intervals for grouped data.

Every DOI below was checked and resolves. The [reference list](#references) marks how much of each paper was read: **passages** (the relevant parts of the full text) or **abstract** only. Preprints, which have not been peer reviewed, are marked too.

## Part 1. Related work

### The same two pests

Rice black bug and white stemborer have been counted in light traps in the Philippines for years. Balleras et al. used 2018 to 2024 counts from one station to set outbreak levels: an early warning at 134 white stemborers or about 575 rice black bugs, and a severe outbreak at 250 or about 11,383 [[1]](#ref-1). Those levels come from weekly counts, made by people. They show what a count is for: a decision.

The photos we use come from an open dataset that shares authors with that study [[2]](#ref-2). Its authors report a four-class mAP50 (a detection score from 0 to 1, higher is better) of 0.860 to 0.872 for three YOLO models on their own split ([evaluation record](evaluation-record.md)). That split differs from ours, so the figures cannot be compared directly. Apart from the dataset's own benchmark, our searches found no published detector for these two species with counts checked on trap photos.

### Rice pests in light traps

- Yao et al. built a trap that spreads the insects out before photographing them. Its daily counts followed manual counts closely over one year at one trap (r = 0.92, where 1 is a perfect match in trend) [[3]](#ref-3). Spreading the insects tackles crowding before the model sees the photo, which software alone cannot do.
- Zhang et al. trained a YOLO-type detector on 24 pest classes from automatic traps and reached 71.3% mAP50 [[4]](#ref-4).
- Khairunniza-Bejo et al. reported 97.69% mAP for four planthopper classes. Entomologists then checked 20 light traps. Most misses were on traps with over 1,000 insects: on one, 4,062 were detected and 1,252 missed [[5]](#ref-5).
- Liu et al. adapted RT-DETR, the family our demo model belongs to, for 36 pest classes under ultraviolet traps. They say it still needs testing in other places, seasons and trap types [[6]](#ref-6).

These scores should not be ranked against each other or against ours. The species, classes, photos and splits all differ.

### Small and crowded insects

Crowding is the shared weak point. Counting error rises sharply in crowded images of larvae [[7]](#ref-7), and missed insects rise on crowded aphid traps [[8]](#ref-8). Our three published models behave the same way: on validation photos with 30 or more white stemborers they miss 17% to 20% of them ([evaluation record](evaluation-record.md)).

Three remedies appear often:

- **Cutting the photo into tiles,** so small insects keep more pixels. On full-size light-trap photos, one detector found nothing correctly without tiles and reached 77.69% mAP50 with them, but took 3.94 seconds per photo instead of 0.06 [[9]](#ref-9). Tiles can also spoil the count: in a preprint, they raised one detector's count error from 3.7 to 11.2 [[10]](#ref-10).
- **Estimating a density map** instead of drawing boxes, which gave R² = 0.97 (1 is a perfect fit) for whiteflies on leaves [[11]](#ref-11). This gives a total, but no box for a person to check.
- **Spreading the insects** in the trap [[3]](#ref-3).

### Transformer detectors and YOLO

The evidence is mixed. The RT-DETR paper reports better speed and accuracy than YOLO models of similar size on everyday photos, but its authors also say it is weaker on **small objects** than the strongest real-time detectors [[12]](#ref-12). Our insects are small objects.

On insect traps, Mafuwe et al. tuned a YOLO model and an RT-DETR model equally and trained each with ten random starts. Their counting errors did not differ significantly [[13]](#ref-13).

### Counting on a phone, and in the field

Two studies come closest to what our app would need to show:

- Hacinas et al. count cacao pod borers on low-cost Android phones, working offline, in the Philippines. They trained on traps from 2017 to 2020 and tested on 112 traps from 2022 to 2023, photographed with the weakest of their three phones. Counts did not differ significantly from expert counts (R² = 0.97), but fell slightly short above 60 insects [[14]](#ref-14).
- Monici et al. photographed vineyard traps with a phone on a fixed stand and compared the counts with microscope counts on 281 separate traps. With their chosen model and threshold, the automatic count was 11.11% too low overall, but put 86.5% of traps in the right infestation class [[15]](#ref-15).

A 2026 critical review of AI for insect pests concludes that accuracy on an internally split dataset is not enough for pest management, and that testing on later, independent data is still rare [[16]](#ref-16).

### How other studies split their photos

| Study | Photos | How they were split | What this keeps apart |
| :-- | :-- | :-- | :-- |
| Hacinas et al. [[14]](#ref-14) | Sticky traps, cacao | By year: 2017–2020 to develop, 2022–2023 to test | Time |
| Monici et al. [[15]](#ref-15) | 42 trap photos to develop, 281 other traps to validate | All tiles of a photo stay together | Photos; separate traps for the count check |
| Gonçalves et al. [[17]](#ref-17) | 168 sticky-trap photos | By whole photo | Photos |
| Ding and Taylor [[18]](#ref-18) | 177 moth-trap photos | At random by photo | Photos, but not trap or date |
| Yashiro et al. [[19]](#ref-19) | Sticky boards, each cut into 96 pieces | Pieces split at random for training and validation; separate test boards | Test boards; not validation boards |
| Ciampi et al. [[20]](#ref-20) | Whitefly sticky traps | Each training photo cut in half: one half to train, the other to validate | Neither photo nor trap, in validation |
| Khairunniza-Bejo et al. [[5]](#ref-5) | 1,654 pieces of 10 light traps | 70:15:15; we found no statement that pieces of one trap were kept together | Not stated; 20 traps checked later by entomologists |
| **This project, split v1** (published models) | Light-trap photos | By photo family (a photo and its altered copies) and near-duplicates | Photos, but not capture session |
| **This project, split v2** (retrained models, not the published ones) | The same photos | By capture session | Session; not trap or place, which the dataset does not record |

## Part 2. Review of our method

| Verdict | Meaning |
| :-- | :-- |
| **Supported** | Published work backs the choice |
| **Mixed** | Published work points both ways, or backs only part of it |
| **Weaker** | Better studies do more than we do |
| **No evidence found** | Our searches found nothing for or against it |

| Our choice | Verdict |
| :-- | :-- |
| [1. Splitting by capture session](#1-splitting-by-capture-session) | Supported for v2; weaker for v1 |
| [2. Judging models by their counts](#2-judging-models-by-their-counts) | Supported; no evidence found for the ±10% band |
| [3. How the counting threshold and checkpoint are chosen](#3-how-the-counting-threshold-and-checkpoint-are-chosen) | Supported for the threshold; weaker for the checkpoint |
| [4. Three random starts per model](#4-three-random-starts-per-model) | Supported, with low power |
| [5. Intervals grouped by session](#5-intervals-grouped-by-session) | Supported |
| [6. RT-DETR as the demo model](#6-rt-detr-as-the-demo-model) | Mixed |
| [7. One small square image, no tiles](#7-one-small-square-image-no-tiles) | Mixed |
| [8. The dataset's labels as the true count](#8-the-datasets-labels-as-the-true-count) | Weaker |
| [9. Female and male classes](#9-female-and-male-classes) | Mixed |
| [10. The "please review" flag](#10-the-please-review-flag) | Mixed |
| [11. Matching phone counts to PC counts](#11-matching-phone-counts-to-pc-counts) | Weaker |
| [12. No field test](#12-no-field-test) | Weaker |

### 1. Splitting by capture session

**Supported for split v2; weaker for split v1.** Training and test samples that come from the same unit are a named form of data leakage, and the split should follow that grouping [[21]](#ref-21). Wildlife cameras show the effect: models did very well at places seen in training and poorly at new ones [[22]](#ref-22). The review of pest AI makes the same point about random splits of one photo campaign [[16]](#ref-16).

- **v1 does not meet this.** 94.1% of its validation photos and 98.4% of its test photos share a session with training ([evidence register](evidence-register.md), J1). Every published figure for our models rests on v1.
- **v2 meets it for sessions only.** It cannot keep traps or places apart, because the dataset does not record them. Hacinas et al. go further, by testing on later years [[14]](#ref-14).

### 2. Judging models by their counts

**Supported.** A preprint on sticky traps shows why detection scores are not enough. The image size with the best detection score (F1) had a count error of 8.1 insects per trap; another size brought it down to 2.8 [[23]](#ref-23). We report count accuracy, average error, bias and error by crowding, beside the score a model would get by detecting nothing.

**No evidence found for the ±10% band.** We call a photo right when the count of **each** species is within 10%, or within 1 insect when there are fewer than 10 ([the rule in code](../src/rice_pest_detector/metrics.py)). Because of the 1-insect allowance, a model that finds nothing still passes photos with at most one insect of each species: 47% of the split v1 validation photos. The band is the project's own. We found no study that sets such a band, and nothing that says how often two people counting the same tray would agree within it. Read our count accuracy as a way to compare models, not as a standard of acceptable error.

### 3. How the counting threshold and checkpoint are chosen

**Supported for the threshold.** The threshold changes the count, as Monici et al. found by testing several [[15]](#ref-15). We choose it on validation photos. Our main validation figures score each photo with a threshold chosen without it. The app, the test figures and the repeated-seed runs use one fixed threshold per model.

**Weaker for the checkpoint.** The training epoch we keep is chosen on the same validation photos that give the reported validation figures, so those figures are somewhat optimistic. Studies with a separate set for the final count check avoid this [[14]](#ref-14) [[15]](#ref-15).

### 4. Three random starts per model

**Supported, with low power.** Comparing two models needs repeated training [[24]](#ref-24), and comparisons with few runs can easily mislead. One study suggests ten runs lower the risk of false findings, while accepting that many labs cannot afford it [[25]](#ref-25). Mafuwe et al. used ten [[13]](#ref-13); we use three. The rules of the split v2 runs already say that three can show only a gap of roughly 4 to 5 points, and that a smaller gap means "not shown to differ".

Random starts are also not the largest source of variation. Changing which data go into training and test matters more [[24]](#ref-24), and we use one fixed split.

### 5. Intervals grouped by session

**Supported.** Photos from one session are alike, so 253 photos hold less information than 253 independent ones. A 2026 preprint shows that ignoring such groups gives intervals that are far too narrow, and that allowing for them corrects this [[26]](#ref-26). Our earlier rule for crowded trays resampled single photos, and only 18 of them, from 10 sessions. The simple (percentile) bootstrap it used gives intervals that are too narrow with so few. Checked again with t intervals, which suit small samples, by photo and by session, the gain it had shown is no longer clear ([evaluation record](evaluation-record.md)). The split v2 comparison uses an interval grouped by session.

### 6. RT-DETR as the demo model

**Mixed.** Nothing we found shows that RT-DETR counts insects better than a YOLO model, and its own authors report the weakness on small objects [[12]](#ref-12) [[13]](#ref-13). The choice was made by comparing three models, which are all transformer detectors. A YOLO-type model, YOLOX-L, was trained later on split v2 with the same recipe (added on 2027-01-01, after this page was first written). It counted 69.7% of the validation photos within tolerance, and RT-DETR (r50-v5) 77.7% ([evaluation record](evaluation-record.md#yolox-l-results-2027-01-01-validation-only)). That supports the choice, but the recipe had been set for RT-DETR. **We have not tried a newer YOLO model, or YOLOX with its authors' own training method,** so we cannot say whether one would do better.

### 7. One small square image, no tiles

**Mixed.** Tiles are common for small insects [[9]](#ref-9) [[14]](#ref-14) [[15]](#ref-15), but they are slower [[9]](#ref-9) and can raise the count error [[10]](#ref-10). A preprint on other small objects finds that much of their benefit is simply higher resolution [[27]](#ref-27).

For the dataset's photos, tiles have little to recover: they were already shrunk to 640 × 640 pixels before release. The question matters for **phone photos**, which hold far more detail. The app shrinks them to the model's small square and does not keep their shape. We have not measured what that costs.

### 8. The dataset's labels as the true count

**Weaker.** The dataset does not say who drew the labels or whether a person checked them. Hacinas et al. used expert labels [[14]](#ref-14), and Monici et al. counted the real insects under a microscope [[15]](#ref-15).

A preprint that relabelled four well-known datasets found that missing labels were the main error, mostly on small, hidden or tightly packed objects. Scores changed a lot, though the ranking of models mostly held [[28]](#ref-28). Our trays have exactly those conditions, so our absolute figures are less certain than our comparisons.

Our own audit lists 655 places where all three models disagree with the labels, and no expert has judged them ([evidence register](evidence-register.md), J3). People differ too: experienced analysts counting salmon lice were consistent overall, but did not always agree on a single image sequence [[29]](#ref-29).

### 9. Female and male classes

**Mixed.** Sex can be read from images in some insects: 88.5% to 98.5% correct for a beetle and two wasps [[30]](#ref-30), and a planthopper system includes sex among its classes [[19]](#ref-19). We found no such study for our two species on trap photos, apart from the dataset itself.

Our high figures also have another possible explanation. Guessing the most common sex in each session, without looking at the photo, is already right about 79% of the time ([evidence register](evidence-register.md), J2). On photos from new sessions, r50-v5's recipe gave the right sex for only 0.395 of matched rice black bugs, against 0.920 before (white stemborer 0.907, against 0.960). Two sessions cause most of that drop, as we found afterwards. The model may be reading the look of those sessions, or their sex labels may be wrong; the runs cannot tell which ([evaluation record](evaluation-record.md#split-v2-results-2026-12-31-validation-only), added after this page was first written). The app shows species totals only ([README](../README.md#out-of-scope)), which fits this evidence.

### 10. The "please review" flag

**Mixed.** Letting people filter out unreliable detections has been done for whitefly counts [[20]](#ref-20), and the pest AI review asks for doubtful cases to go to an expert [[16]](#ref-16). Our method for turning scores into probabilities, Platt scaling fitted on validation photos, is a recommended baseline for detectors [[31]](#ref-31).

Two parts are weak:

- **One setting covers both species.** Near the flag level, 91% of rice black bug detections are real, but only 67% of white stemborer detections ([evaluation record](evaluation-record.md)).
- **It uses the score alone.** How well scores match reality can also depend on where a box is and how large it is [[32]](#ref-32). We have not checked this.

### 11. Matching phone counts to PC counts

**Weaker.** Hacinas et al. tested on the phones themselves [[14]](#ref-14). We compared the exported model with the original on a PC, on 10 photos. We ran it on a PC with the app's version of ONNX Runtime, on all 253 validation photos, and tested the app's own code against saved examples. The same photos have not been counted on an Android phone ([evidence register](evidence-register.md), J10).

### 12. No field test

**Weaker.** Nothing has measured our models on phone photos from the field. The README says so, and release gate 2 requires it. The two closest studies did test on separate traps collected in the field [[14]](#ref-14) [[15]](#ref-15).

Even a good field test would not make this a pest warning tool. The published outbreak levels are weekly totals [[1]](#ref-1), while the fullest tray in our dataset holds 106 insects, so a decision could need many photos added together. A model that always counts slightly low would then be low in total. Pest alerts are outside this project's purpose.

## What would strengthen the evidence

These are suggestions, in the order we would do them. None is a commitment, and none changes a rule already fixed.

1. **Have a pest expert judge the 100 highest-ranked label disagreements,** as J3 of the evidence register plans. Every count figure depends on the labels.
2. **Have two people count the same set of trays.** This would show how closely people agree, and give the ±10% band something to stand on.
3. **Count the app's saved example photos on an Android phone** and compare them with the PC, as J10 plans. No test photo is needed.
4. **Run a small field test:** phone photos of trays from traps and dates not used in training, with the insects also counted by hand. Report bias, and how often the count falls in the right class, as Monici et al. do.
5. **Train one YOLO model on split v2,** with the same three starts and rules, to fill the gap in choice 6. **Done on 2027-01-01:** RT-DETR (r50-v5) counted better than YOLOX-L on these photos ([evaluation record](evaluation-record.md#yolox-l-results-2027-01-01-validation-only)).
6. **Fit the review flag for each species,** as J9 plans.
7. **Compare a whole phone photo with a tiled one,** judged by count error and time on the phone.

## References

"Read" says how much of the paper this page relies on.

| No. | Reference | Read |
| --: | :-- | :-- |
| <a id="ref-1"></a>1 | Balleras et al. (2025). Percentile-Based Outbreak Thresholding for Machine Learning-Driven Pest Forecasting in Rice (*Oryza sativa* L.) Farming. *Sustainability* 18, 182. [doi:10.3390/su18010182](https://doi.org/10.3390/su18010182) | Passages |
| <a id="ref-2"></a>2 | Deleña et al. (2026). Annotated light-trap rice pest image dataset with detector-derived region-of-interest crops for species–sex recognition of rice black bug and white stemborer. Zenodo. [doi:10.5281/zenodo.20066074](https://doi.org/10.5281/zenodo.20066074) | Dataset used here |
| <a id="ref-3"></a>3 | Yao et al. (2020). Development of an automatic monitoring system for rice light-trap pests based on machine vision. *Journal of Integrative Agriculture* 19, 2500–2513. [doi:10.1016/S2095-3119(20)63168-9](https://doi.org/10.1016/S2095-3119%2820%2963168-9) | Abstract |
| <a id="ref-4"></a>4 | Zhang et al. (2022). AgriPest-YOLO: A rapid light-trap agricultural pest detection method based on deep learning. *Frontiers in Plant Science* 13. [doi:10.3389/fpls.2022.1079384](https://doi.org/10.3389/fpls.2022.1079384) | Passages |
| <a id="ref-5"></a>5 | Khairunniza-Bejo et al. (2024). Automatic Paddy Planthopper Detection and Counting Using Faster R-CNN. *Agriculture* 14, 1567. [doi:10.3390/agriculture14091567](https://doi.org/10.3390/agriculture14091567) | Passages |
| <a id="ref-6"></a>6 | Liu et al. (2026). FCD-DETR: A Foreground-Aware and Context-Enhanced Detection Transformer for Pest Detection in Ultraviolet Light-Trap Images. *Agronomy* 16, 1332. [doi:10.3390/agronomy16141332](https://doi.org/10.3390/agronomy16141332) | Passages |
| <a id="ref-7"></a>7 | Juarto and Widianto (2026). Automatic Detection and Counting of Black Soldier Fly Larvae Using Classical Computer Vision and Multi-Seed Lightweight YOLO Evaluation. *ICISS 2026*. [doi:10.1109/ICISS71466.2026.11715060](https://doi.org/10.1109/ICISS71466.2026.11715060) | Abstract |
| <a id="ref-8"></a>8 | De Cesaro Júnior et al. (2022). InsectCV: A system for insect detection in the lab from trap images. *Ecological Informatics* 67, 101516. [doi:10.1016/j.ecoinf.2021.101516](https://doi.org/10.1016/j.ecoinf.2021.101516) | Abstract |
| <a id="ref-9"></a>9 | Wei et al. (2026). YOLO26-USW: A Slice-Aided Semantic–Detail Fusion Detector for Small Insects in High-Resolution Agricultural Light-Trap Images. *Agronomy* 16, 2043. [doi:10.3390/agronomy16202043](https://doi.org/10.3390/agronomy16202043) | Abstract |
| <a id="ref-10"></a>10 | Freitas Neto et al. (2026). Slicing-Aided Hyper Inference for Small-Insect Detection and Counting in High-Resolution Agricultural Images. Preprints.org, **preprint**. [doi:10.20944/preprints202609.1035.v2](https://doi.org/10.20944/preprints202609.1035.v2) | Abstract |
| <a id="ref-11"></a>11 | Bereciartua-Pérez et al. (2022). Insect counting through deep learning-based density maps estimation. *Computers and Electronics in Agriculture* 197, 106933. [doi:10.1016/j.compag.2022.106933](https://doi.org/10.1016/j.compag.2022.106933) | Abstract |
| <a id="ref-12"></a>12 | Zhao et al. (2024). DETRs Beat YOLOs on Real-time Object Detection. *CVPR 2024*, 16965–16974. [doi:10.1109/CVPR52733.2024.01605](https://doi.org/10.1109/CVPR52733.2024.01605) | Passages |
| <a id="ref-13"></a>13 | Mafuwe et al. (2026). Comparative hyperparameter optimization of object detection models for precision monitoring of cucumber beetles and similar insects on yellow sticky cards. *Scientific Reports* 16. [doi:10.1038/s41598-026-51483-1](https://doi.org/10.1038/s41598-026-51483-1) | Passages |
| <a id="ref-14"></a>14 | Hacinas et al. (2024). Rapid Automatic Cacao Pod Borer Detection Using Edge Computing on Low-End Mobile Devices. *Agronomy* 14, 502. [doi:10.3390/agronomy14030502](https://doi.org/10.3390/agronomy14030502) | Passages |
| <a id="ref-15"></a>15 | Monici et al. (2026). An Operational Workflow for Automated Monitoring of *Erasmoneura vulnerata* on Vineyard Sticky Traps. *Insects* 17, 1281. [doi:10.3390/insects17121281](https://doi.org/10.3390/insects17121281) | Passages |
| <a id="ref-16"></a>16 | Akbal and Bayhan (2026). Beyond Algorithmic Accuracy: Field Readiness, Ecological Intelligence and Real-World Validation of Artificial Intelligence for Insect Pest Management. *Insects* 17, 1009. [doi:10.3390/insects17101009](https://doi.org/10.3390/insects17101009) | Passages |
| <a id="ref-17"></a>17 | Gonçalves et al. (2022). Edge-Compatible Deep Learning Models for Detection of Pest Outbreaks in Viticulture. *Agronomy* 12, 3052. [doi:10.3390/agronomy12123052](https://doi.org/10.3390/agronomy12123052) | Passages |
| <a id="ref-18"></a>18 | Ding and Taylor (2016). Automatic moth detection from trap images for pest management. *Computers and Electronics in Agriculture* 123, 17–28. [doi:10.1016/j.compag.2016.02.003](https://doi.org/10.1016/j.compag.2016.02.003) | Passages |
| <a id="ref-19"></a>19 | Yashiro et al. (2025). Development and evaluation of an automated classification and counting system for rice planthoppers captured on survey boards. *Scientific Reports* 15. [doi:10.1038/s41598-025-05908-y](https://doi.org/10.1038/s41598-025-05908-y) | Passages |
| <a id="ref-20"></a>20 | Ciampi et al. (2023). A deep learning-based pipeline for whitefly pest abundance estimation on chromotropic sticky traps. *Ecological Informatics* 78, 102384. [doi:10.1016/j.ecoinf.2023.102384](https://doi.org/10.1016/j.ecoinf.2023.102384) | Passages |
| <a id="ref-21"></a>21 | Kapoor and Narayanan (2023). Leakage and the reproducibility crisis in machine-learning-based science. *Patterns* 4, 100804. [doi:10.1016/j.patter.2023.100804](https://doi.org/10.1016/j.patter.2023.100804) | Passages |
| <a id="ref-22"></a>22 | Beery et al. (2018). Recognition in Terra Incognita. *ECCV 2018*, 472–489. [doi:10.1007/978-3-030-01270-0_28](https://doi.org/10.1007/978-3-030-01270-0_28) | Abstract |
| <a id="ref-23"></a>23 | Nekka et al. (2026). Counting Is Not Detecting: Resolution, Cadence and Decision Error in Automated Sticky-Trap Insect Monitoring. SSRN, **preprint**. [doi:10.2139/ssrn.7513178](https://doi.org/10.2139/ssrn.7513178) | Abstract |
| <a id="ref-24"></a>24 | Bouthillier et al. (2021). Accounting for Variance in Machine Learning Benchmarks. *MLSys 2021*. [arXiv:2103.03098](https://doi.org/10.48550/arXiv.2103.03098) | Passages |
| <a id="ref-25"></a>25 | Gundersen et al. (2023). On Reporting Robust and Trustworthy Conclusions from Model Comparison Studies Involving Neural Networks and Randomness. *ACM REP 2023*, 37–61. [doi:10.1145/3589806.3600044](https://doi.org/10.1145/3589806.3600044) | Passages |
| <a id="ref-26"></a>26 | Hong et al. (2026). Beyond Point Estimates: Reliable Evaluation of Prediction Performance Metrics under Clustered Data. arXiv, **preprint**. [arXiv:2606.03656](https://doi.org/10.48550/arXiv.2606.03656) | Passages |
| <a id="ref-27"></a>27 | Becker et al. (2026). When Does Sliced Inference Pay Off? Resolution, Tiling and Dense Fusion for Small Object Detection. arXiv, **preprint**. [arXiv:2611.12657](https://doi.org/10.48550/arXiv.2611.12657) | Abstract |
| <a id="ref-28"></a>28 | Penquitt et al. (2026). Object Detection Benchmarks are Incomplete: The Role of Label Errors and Annotation Uncertainty. arXiv, **preprint**. [arXiv:2609.21822](https://doi.org/10.48550/arXiv.2609.21822) | Abstract |
| <a id="ref-29"></a>29 | Nazar Pour et al. (2027, online 2026). Implications of inter-observer variability for image-based monitoring of salmon lice (*Lepeophtheirus salmonis*) in commercial aquaculture. *Aquaculture* 627, 744581. [doi:10.1016/j.aquaculture.2026.744581](https://doi.org/10.1016/j.aquaculture.2026.744581) | Abstract |
| <a id="ref-30"></a>30 | Tuda and Luna-Maldonado (2020). Image-based insect species and gender classification by trained supervised machine learning algorithms. *Ecological Informatics* 60, 101135. [doi:10.1016/j.ecoinf.2020.101135](https://doi.org/10.1016/j.ecoinf.2020.101135) | Abstract |
| <a id="ref-31"></a>31 | Kuzucu et al. (2024). On Calibration of Object Detectors: Pitfalls, Evaluation and Baselines. *ECCV 2024*, 185–204. [doi:10.1007/978-3-031-72664-4_11](https://doi.org/10.1007/978-3-031-72664-4_11) | Passages |
| <a id="ref-32"></a>32 | Küppers et al. (2020). Multivariate Confidence Calibration for Object Detection. *CVPR Workshops 2020*, 1322–1330. [doi:10.1109/CVPRW50498.2020.00171](https://doi.org/10.1109/CVPRW50498.2020.00171) | Passages |
