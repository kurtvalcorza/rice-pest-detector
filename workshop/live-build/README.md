# Exercise 3: build one rule with an agent

The files for the live build in the *Coding with AI Agents* session. The steps are in [docs/workshop-setup.md](../../docs/workshop-setup.md), Module 3, Exercise 3.

You direct an agent to build one small piece of the demo app: the rule that turns the model's raw detections into counts and review flags. The app has the same rule in Dart ([`app/lib/counting/counting.dart`](../../app/lib/counting/counting.dart)). No model, GPU or phone is needed.

| Path | What it holds |
| :-- | :-- |
| `starter/` | What you copy to your practice folder: the spec, the agent's rules, an empty function, seven tests and a small script to try the result |
| `check_boundaries.py` | Checks the exact edges of each rule in the spec. Run it after the agent says it is done, and not before |
| `solution/` | One correct answer. Look at it last |

The tests in `starter/` fail until you build the rule. That is on purpose, so this repository's own test run skips them; `tests/test_live_build_exercise.py` checks the exercise instead.
