# ReviewX AI — Phase 5 Research Design & Experimental Methodology

**Working Title:** *An Empirical Evaluation of Repository-Aware Multi-Agent AI Code Review: Defect Detection, False Positive Reduction, and Cost-Performance Tradeoffs*

---

## 1. Research Questions (RQs) & Testable Hypotheses

| ID | Research Question | Hypothesis (Falsifiable) | Primary Metrics |
| --- | --- | --- | --- |
| **RQ1** | Does a single LLM reviewer outperform deterministic static analysis on real-world software defects? | **H1:** Single LLM achieves higher recall on semantic/logic bugs than static AST alone, potentially with lower precision. | Recall, Precision, F1, Logic Recall |
| **RQ2** | Does repository intelligence improve defect detection compared with single-file review? | **H2:** Adding repository context (call graph, dependency graph, symbol contracts) significantly improves cross-file defect recall vs. single-file review. | Cross-file Recall, F1 |
| **RQ3** | Does multi-agent review improve precision, recall, and F1 compared with a single LLM reviewer? | **H3:** Specialized Logic, Security, and Performance agents detect defects missed by a single general reviewer pass. | Recall, Precision, F1 |
| **RQ4** | Does a verification agent reduce false positives without significantly reducing recall? | **H4:** Adversarial verification rejects unsupported/style-only candidates, increasing precision while keeping recall drop minimal (≤ 0.05). | FP count, Precision, Recall, Rejection Rate |
| **RQ5** | Which defect categories benefit most from specialized reviewers? | **H5:** Security and Logic categories show the largest recall gains under specialized prompts relative to generic review. | Category-specific Recall |
| **RQ6** | What is the tradeoff between defect detection performance, latency, and API cost? | **H6:** Multi-agent + verification improves F1 at the cost of higher wall-clock latency and total token usage. | Latency (ms), Tokens, USD, F1/sec, Cost/defect |
| **RQ7** | How stable are reviewer results across repeated runs? | **H7:** Multi-agent verification improves run-to-run Jaccard consistency relative to unverified LLM runs. | Std Dev, Bootstrap 95% CI, Jaccard Consistency |

> **Falsifiability Rule:** Every hypothesis may be rejected by empirical evidence. Negative or null findings are reported verbatim.

---

## 2. Experimental Variables

- **Independent Variables:** Reviewer configuration (A–G), LLM provider & model version, prompt version, repository context enabled/disabled, verification enabled/disabled, execution mode (`sequential` vs. `parallel`), dataset version.
- **Dependent Variables:** TP, FP, FN, Precision, Recall, F1, Single-file & Cross-file Recall, Category & Severity Recall, Verification Rejection Rate, Duplicate Rate, Hallucination Rate, Wall-clock Latency, AI-only Latency, Token Usage, Estimated/Actual Cost, Run-to-Run Consistency.
- **Controlled Variables:** Exact source revision, dataset checksum, ground-truth version, matching rule & version, line tolerance, temperature (where API supports it), retry policy, timeout, context character budget, token budget.
- **Uncontrollable / Recorded External Variables:** Proprietary model silent updates, nondeterministic server-side sampling, provider rate limiting, network latency, and pricing schedule revisions.

---

## 3. Candidate Real-World Datasets & Suitability Rubric

| Dataset | Language | Provenance / License | Suitability |
| --- | --- | --- | --- |
| **ReviewX Sample (21 defects)** | Python | Internal synthetic (`internal-synthetic`) | Development / pipeline smoke validation ONLY — **not** generalizable real-world evidence |
| **BugsInPy** | Python | Public GitHub bug-fix benchmark (verify upstream repo licenses before use) | High suitability for Python real-world bug-fix evaluation (buggy revision as input, fix commit for evaluator-only analysis) |
| **Defects4J** | Java | Public Java bug benchmark (MIT/per-project licenses) | Out of scope until Phase 2 Java AST parser is added |
| **Juliet Test Suite** | C/C++/Java/C# | NIST public domain synthetic security suite | Synthetic security patterns; requires target language adapter |
| **CodeQL Examples** | Multi-lang | GitHub open security query examples (verify per-repo license) | Useful for targeted security rule evaluation |

> **Data Integrity Policy:** ReviewX AI never auto-downloads copyrighted/restricted datasets and never silently mixes synthetic planted defects with real-world bug-fix benchmarks.

---

## 4. Dataset Isolation & Split Discipline

- **Strict Pathway Separation:** Reviewer agents receive ONLY buggy source revisions via `load_reviewer_files()` (excluding ground-truth files, fixed revisions, and commit descriptions). Ground-truth defects are loaded exclusively post-review via `load_evaluator_defects()`.
- **Split Policy:** Supported labels are `development`, `validation`, and `final_test`. For datasets with fewer than 50 defects, splitting is statistically unreliable and must be explicitly labeled **development evaluation only**.

---

## 5. Threats to Validity (15 Documented Dimensions)

1. **Dataset Size** — Small datasets yield wide confidence intervals and low statistical power.
2. **Dataset Representativeness** — Educational or single-domain repositories do not reflect enterprise codebases.
3. **Language Limitations** — Deep static and repository-intelligence support currently targets Python only.
4. **Defect Category Coverage** — Rare concurrency, distributed-system, or infra bugs are underrepresented.
5. **Ground-Truth Quality** — Commits may fix multiple issues or leave latent bugs unlabeled.
6. **Matching Uncertainty** — Line-window matching can occasionally produce ambiguous attributions.
7. **Model Nondeterminism** — Cloud LLM APIs may return different outputs across identical prompts.
8. **API Version Changes** — Model aliases can update silently over time.
9. **Prompt Sensitivity** — Minor prompt phrasing changes can shift precision/recall substantially.
10. **Dataset Contamination Risk** — Public bug-fix datasets may appear in LLM pretraining corpora.
11. **Training-Data Overlap** — Older open-source commits have higher memorization likelihood than recent private code.
12. **Repository Dependence** — Multiple defects from the same repository are clustered, not strictly i.i.d.
13. **Statistical Power** — Small `n` precludes strong confirmatory significance claims.
14. **Cost Measurement Limitations** — Reference pricing tables are approximations unless authoritative billing logs are supplied.
15. **Human Verification Limitations** — Automated matching and AI verification cannot replace domain-expert code review for ambiguous cases.
