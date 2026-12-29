# Why the smoke test checks what it does

Copied from the ml-ci-smoke skill at agent-workspace bd7e2f9, cleaned for this public repository.

Background to [SKILL.md](SKILL.md). Read it when changing the smoke test's assertions or its budget.

## A run can finish and still be wrong

A wrong label mapping crashes nothing and gives worse numbers. Wrong labels and wrong preprocessing are among the most reported faults in deep learning code (Humbatova et al. 2020, arXiv:1910.11015), and silent bugs give wrong behaviour without a crash (Tambon et al. 2021, arXiv:2112.13314).

The synthetic classes differ by colour, so a working pipeline separates them easily. In the project it was first written for, training from scratch at the original settings left validation accuracy at chance; training the head only, at a raised learning rate, reached the target.

This check does not catch a normalisation that training and serving share, since colour-separable classes are likely to train under any normalisation (inferred, not tested here). The train/serve preprocessing rule in [verifier-pass INTEGRITY.md](../verifier-pass/INTEGRITY.md) covers a mismatch between them.

## What finite weights show

Finite weights show that no NaN or inf reached the weights. They do not show that no gradient was NaN or inf: gradient clipping, a skipped optimiser step or a frozen layer can hide one. The best checkpoint can come from an early epoch, so the last epoch's weights are checked too, or a divergence after the best epoch passes unseen. Where only the best checkpoint is saved, the finite-loss check covers the later epochs.

## What parity on a small model shows

The check covers what this run trains: a small model, FP32, on a CPU runner. Conversion faults follow operator sequences (Jajal et al. 2023, arXiv:2303.17708), so a different model can convert differently. Check the shipped model on its device at release.

## One measurement

Taken in another project on 2026-12-19, WSL on a 24-thread desktop CPU, CPU-only torch 2.15.0 from a project's hashed lock, cold uv cache: install 80 s, smoke test 21 to 35 s over 3 runs, about 1.0 GB peak memory, so about 2 minutes of the 15. A hosted 2-vCPU runner will be slower and was not measured: measure the first real CI run and record it. `torch.set_num_threads(2)` did not cap CPU use there (above 200%, likely ONNX Runtime's own threads), so do not count on two threads to bound a shared runner.
