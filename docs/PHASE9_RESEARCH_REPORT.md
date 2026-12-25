# Phase 9 — Research Report: Live LLM Evaluation & Real-World Baselines

> **Status Banner:** **Live LLM Evaluation (Configs B–F) BLOCKED on missing API credentials.** Measured results below are strictly **deterministic** baselines from immutable Phase 7 and Phase 8 experiments on the **26 authentic BugsInPy bugs**. Zero mock results are presented as empirical LLM findings.

---

## 1. Research Objective & Questions
Evaluate whether live LLM code review, repository intelligence, multi-agent collaboration, and adversarial verification improve authentic Python defect detection over deterministic static analysis across Configurations A–F (`line_window ±2`, strict 1-to-1 matching, `exclude_code_quality_observations=True`).

## 2. Verified Historical Baselines (26 Authentic BugsInPy Bugs, 5 Repos)

| Configuration | Nature | TP | FP | FN | Precision | Recall | F1 | Latency | Tokens | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Phase 7 Original Static** (`all`) | `deterministic` | 4 | 195 | 48 | `0.0201` | `0.0769` | `0.0319` | `2,733 ms` | `0` | `$0.00` |
| **Phase 8 Improved Static** (`all`) | `deterministic` | 3 | 100 | 49 | `0.0291` | `0.0577` | `0.0387` | `2,302 ms` | `0` | `$0.00` |
| **A: Phase 8 Static** (`defect+risk only`) | `deterministic` | 1 | 28 | 51 | `0.0345` | `0.0192` | `0.0247` | `2,128 ms` | `0` | `$0.00` |
| **B: Single LLM Only** | `live` | *BLOCKED* | *—* | *—* | *—* | *—* | *—* | *—* | *—* | *—* |
| **C: Static + Single LLM** | `live` | *BLOCKED* | *—* | *—* | *—* | *—* | *—* | *—* | *—* | *—* |
| **D: Repo Intel + Single LLM** | `live` | *BLOCKED* | *—* | *—* | *—* | *—* | *—* | *—* | *—* | *—* |
| **E: Repo Intel + Multi-Agent** | `live` | *BLOCKED* | *—* | *—* | *—* | *—* | *—* | *—* | *—* | *—* |
| **F: Repo Intel + Multi-Agent + Verification** | `live` | *BLOCKED* | *—* | *—* | *—* | *—* | *—* | *—* | *—* | *—* |

## 3. Prompt Registry Checksum
- **Bundle SHA-256:** `c34f75c3a9c6ffa81e3df968739f861381733387257c4378c32cdf05d8579853` (`logic-v1.0`, `security-v1.0`, `performance-v1.0`, `test-gen-v1.0`, `verification-v1.0`).

## 4. Threats to Validity, Limitations & Next Steps
1. Missing provider credentials blocked all live runs (`0` live scorecards).
2. `26` bugs across `5` repos is exploratory and clustered (`tqdm` = `9/26`).
3. `34/57` patch hunks are ambiguous (`pure-addition` or sprawling multi-hunk fixes).
4. Modified-file-only snapshots limit cross-file graph richness for Configs D/E/F; full upstream commit checkouts are recommended prior to cross-file claims.
5. Zero negative-example population (TN, Specificity, FPR omitted).
6. Pretraining contamination risk on older public BugsInPy commits.
7. *[TODO: Complete A vs B, A vs C, C vs D, D vs E, E vs F statistical comparisons, literature review, and conclusions after running `backend/benchmarks/run_phase9_live.py` with live credentials.]*
