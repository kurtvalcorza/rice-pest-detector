# Advanced track: engineering a controlled agent workflow

The core course teaches you to use a coding agent. This optional track teaches you to control one: to decide what counts as done, check it with something other than the agent's word, and stop the work when nothing can be checked. You work on this repository's real inference code, not on a toy.

**This repository is a teaching demo.** Passing its tests shows that the code does what its written contract says. It does not show that the model is accurate, validated in the field or suitable for decisions about crops; no model here has been validated in the field.

## Who it is for

You have finished the core course in [workshop-setup.md](../workshop-setup.md): Modules 0–4 and Exercise 1B. You can read a short Python function and a test, run a command in a terminal, and review an agent's diff before you approve it. You do not need to know machine learning.

## The modules

The modules build on each other: Module 7 reuses Module 6's verifier and regression, and Module 8 reuses both. Module 9 steps back from the code to the MLOps records around a trained model, and can be taken on its own. Module 10 is about one of those stages, where training runs, and stands alone too.

| Module | What you do | Time | Status |
| :-- | :-- | :-- | :-- |
| [6. Engineer: protect the inference contract](module-6-engineer.md) | Break the detector's preprocessing on purpose in a throwaway worktree, see which controls notice, and build a verifier that says PASS, FAIL or UNVERIFIED | 45–60 minutes | Ready |
| [7. Orchestrate: a bounded agent loop](module-7-orchestrate.md) | Run the agent in a loop that repairs on FAIL, stops on UNVERIFIED, and gives up after a fixed number of tries; then plant one bug per requirement to see what the tests could have caught | 60–75 minutes | Ready |
| [8. Automate: from issue to verified pull request](module-8-automate.md) | In your own fork, approve the intent, then take an issue to a pull request that CI and a person check before anything merges | 60–90 minutes | Draft: walked in a practice copy, not yet in a real fork |
| [9. Operate: the MLOps stages around a model](module-9-mlops.md) | Follow one content hash through the MLOps stages using this repository's real records: check the dataset card, count the leak an early split let through, read a label-audit suspect, compare two models over several training seeds, follow a defect to its fix, trace a claim to the test-look ledger and see one model fail its release check | 90–120 minutes | Ready |
| [10. Compute: get a GPU and run a training job](module-10-compute.md) | Set up one GPU service of your choice, run a small training job on it, read the result and shut everything down. [Deck 5](../presentations/5-getting-a-gpu.html) gives the overview | About 30 minutes for one service, plus any wait for access | Ready; the Kaggle section is not tested to the end |

The whole track takes about 5–7 hours. Each module ends with items in the [evidence checklist](evidence-checklist.md).

## What you need

- Git and your clone of this repository: [setup.md, Git](../setup.md#git).
- `uv`: [setup.md, uv and Spec Kit](../setup.md#uv-and-spec-kit). It fetches Python 3.12 and the few packages each module needs; you do not need PyTorch, Flutter, an emulator or model weights.
- A coding agent you are allowed to use: [setup.md, An AI coding agent](../setup.md#an-ai-coding-agent).
- Your `agents-practice` folder from Module 0, **next to your clone** (both in the same parent folder). The commands use `../agents-practice`.
- For Module 9: nothing more; its one PyTorch step is optional.
- For Module 10: an account on one GPU service. Most services charge for the small job or ask for a payment card.
- For Module 8 only: a GitHub account and the GitHub CLI. Without them you can still read Module 8 and compare with the reference evidence.

**Agents.** Any coding agent you are allowed to use works. Where these pages name agents, they name them only as examples, in alphabetical order (for example Antigravity, Claude Code, Codex). Naming them is not a recommendation or an endorsement; see the note in [setup.md, "An AI coding agent"](../setup.md#an-ai-coding-agent).

## Glossary

- **Verifier.** A script that runs the tests and reports the result from a fresh test report, not from what anyone says. Here it answers PASS, FAIL or UNVERIFIED.
- **Fail-open.** A check that lets work through when it cannot decide. The repository's Stop hook is fail-open on purpose.
- **Fail-closed.** A check that refuses when it cannot decide. The verifier is fail-closed: "could not run" is UNVERIFIED, never PASS.
- **Regression.** A change that breaks something that used to work. A regression test fails when that happens.
- **Worktree.** A second working folder for the same Git repository, on its own branch. You break things there and remove it with one command.
- **Fork.** Your own copy of a repository on GitHub. Module 8 works only in your fork, never in this repository.
- **State machine.** A fixed set of states (for example run, repair, blocked, done) and the rules for moving between them. Module 7's loop is one.
- **Mutation check.** Planting a known bug to see whether the tests notice. Here each requirement ends up `checked` (a planted bug was caught), `unguarded` (it got through) or `unverified` (the check could not run). This is testing, not proof.
- **Assumed.** What nothing here tests, so a person accepts it, with a reason.
- **Intent record.** What a change will and will not touch and how each item is checked, approved by a person before any code exists.
- **Receipt.** A pull-request description that ties the intent to what was run, what stayed assumed and who reviewed it.
- **Evidence bundle.** The files a run leaves behind (`verification.json`, `run.log`, `junit.xml`) so that anyone can check the result without trusting an account of it.

## Getting help

Ask your agent first: give it the page, the command you ran and the full output. If that does not settle it, see [Getting help](../workshop-setup.md#getting-help) in the core course.
