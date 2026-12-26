# Real-World Dataset Acquisition & Ground-Truth Protocol

This document records the dataset evaluation, licensing review, and acquisition workflow for **ReviewX AI empirical evaluation**.

> **Current Status:** A validated subset of **26 authentic BugsInPy bugs** across 5 Python repositories (`PySnooper`, `cookiecutter`, `httpie`, `sanic`, and `tqdm`) is evaluated and exported under `docs/evaluation/bugs_in_py/`, `docs/evaluation/baseline/`, and `docs/evaluation/verification/`. The built-in synthetic 21-defect sample project (`ds-sample-v1`) is kept strictly separate for deterministic smoke testing and must not be reported as real-world empirical performance.

## 1. Candidate Real-World Dataset Comparison

| Dataset | Language | Size / Scope | Ground-Truth Structure | Framework License | Suitability for ReviewX AI |
| --- | --- | --- | --- | --- | --- |
| **BugsInPy** (`soarsmu/BugsInPy`) | **Python** | 493 bugs across 17 real-world open-source Python projects | `project.info`, `bugs/<id>/bug.info` (`buggy_commit_id`, `fixed_commit_id`, `test_file`, `python_version`), `bug_patch.txt` (unified diff excluding test-only changes) | MIT (framework); target projects retain upstream OSS licenses | **Primary empirical target.** Matches ReviewX AI's deep Python AST & repository-intelligence stack. |
| **Defects4J** | Java | Large real-world Java bug suite | Buggy/fixed commits + triggering tests | MIT | Future multi-language phase (ReviewX AST/repo intelligence is Python-only today). |
| **Juliet Test Suite** | C/C++/Java | Synthetic CWE test cases | Known CWE labels | Public domain (NIST) | Synthetic security patterns only; weaker for real-world cross-file logic validation. |
| **CodeQL Examples** | Multi-language | Curated vulnerability snippets | Query match labels | Upstream repo licenses | Useful supplementary security checks; small snippet scope rather than full bug-fix repos. |

## 2. Why BugsInPy Is Prioritized First

1. **Language alignment:** All 17 target projects are Python, matching ReviewX AI's AST, import resolution, call graph, and cross-file analyzers.
2. **Clean patch isolation:** `bug_patch.txt` provides source-code unified diffs separating production code changes from test-file changes.
3. **Traceable revisions:** `bug.info` records explicit `buggy_commit_id` and `fixed_commit_id` hashes for provenance and reproducibility.
4. **No test-execution requirement for static/LLM review:** ReviewX AI reads buggy source snapshots statically and **never executes** `setup.sh`, `run_test.sh`, or imported repository code.

### Verified BugsInPy Directory Structure

```text
BugsInPy/
├── framework/bin/            # CLI tools (bugsinpy-checkout, etc.) — NOT executed by ReviewX AI
└── projects/
    └── <project_name>/       # e.g., youtube-dl, pandas, thefuck, black
        ├── project.info      # github_url and project metadata
        └── bugs/
            └── <bug_id>/
                ├── bug.info          # buggy_commit_id, fixed_commit_id, test_file, python_version
                ├── bug_patch.txt     # unified diff of source fix
                ├── requirements.txt
                ├── setup.sh          # NEVER executed by ReviewX AI
                └── run_test.sh       # NEVER executed by ReviewX AI
```

### Licensing & Provenance Notice

- The BugsInPy framework/scripts carry an open-source license on GitHub (`soarsmu/BugsInPy`).
- Individual upstream Python projects inside `projects/` retain their own original licenses (e.g., MIT, BSD, Apache-2.0). Verify the target project's upstream license before publishing redistributed code snapshots.
- Do not bundle third-party proprietary or restricted source snapshots into public research packages.

## 3. Manual Acquisition Workflow (Safe & Reproducible)

Because this environment does not automatically download large third-party repositories or run external setup scripts, follow these manual steps to acquire a **small, validated subset (20–50 bugs)** for your first real experiment:

1. Clone the BugsInPy metadata repository outside `ReviewX-AI` (or into a workspace-relative folder such as `datasets/external/bugsinpy_meta/`):
   ```bash
   git clone --depth 1 https://github.com/soarsmu/BugsInPy.git
   ```
2. Select 1–3 well-scoped Python projects (e.g., compact libraries with clear upstream licenses and modest file counts).
3. For each selected bug `<bug_id>`, inspect `project.info`, `bugs/<bug_id>/bug.info`, and `bugs/<bug_id>/bug_patch.txt`.
4. Check out **only** the `buggy_commit_id` source tree into a workspace-relative directory (e.g., `datasets/bugsinpy/<project>/bug_<id>/buggy/`) — keep any `fixed` snapshot strictly outside the reviewer `source_root` (e.g., `datasets/bugsinpy/<project>/bug_<id>/fixed/`).
5. In ReviewX AI, open **Benchmarking & Research → Datasets & Prompts → Real Dataset Acquisition (BugsInPy)** and:
   - Preview the unified diff via `POST /api/benchmark/datasets/inspect-patch` to review extracted candidate defect regions and ambiguity flags.
   - Import the validated snapshot via `POST /api/benchmark/datasets/import-bugsinpy`.
6. Review the generated import report:
   - Verify SHA-256 `buggy_checksum` and `fixed_checksum`.
   - Confirm how many defects were marked `ambiguous` or `exclude_from_strict` (e.g., pure-addition patches with no buggy line anchor or sprawling multi-hunk refactors).
   - Never silently alter ground truth to inflate benchmark scores.

## 4. Strict Evaluator / Reviewer Isolation Rules

- **Reviewer pipeline receives ONLY:** buggy source files from `source_root`, static AST outputs, and allowed repository context.
- **Reviewer pipeline NEVER receives:** `fixed` source files, `bug_patch.txt`, unified diff headers (`---`, `+++`, `@@`), `fixed_commit_id`, defect descriptions, ground-truth file/line locations, or evaluator metadata.
- Automated leakage tests in `backend/tests/test_phase6_empirical.py` enforce this boundary.

## 5. Known Limitations of Bug-Fix Diff Ground Truth

- **Changed lines != complete defect location:** A bug fix may add a guard in a caller while the root cause lies in a callee, or bundle minor cleanup/formatting alongside the fix.
- **Pure additions:** Fixes that only insert new lines have no exact removed buggy line; ReviewX AI flags these as `ambiguous` with lower mapping confidence and supports optional `function_level` matching when justified.
- **Dataset contamination risk:** Popular public BugsInPy commits predate modern LLMs and may appear in pretraining data. Report this limitation explicitly in paper drafts.
- **Repository clustering:** Multiple bugs from the same project share coding conventions and are not strictly independent observations.
