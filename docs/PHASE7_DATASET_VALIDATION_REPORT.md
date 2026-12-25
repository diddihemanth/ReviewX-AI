# Phase 7 — Real-World Dataset Validation Report (`BugsInPy`)

**Date:** `2026-12-22`  
**Source Metadata Repo:** `https://github.com/soarsmu/BugsInPy` (shallow clone `--depth 1`, inspected locally in `datasets/external/BugsInPy`, gitignored)  
**Target Repositories:** 5 compact open-source Python projects (`PySnooper`, `cookiecutter`, `httpie`, `sanic`, `tqdm`)

> **Important License Finding:** Root of `soarsmu/BugsInPy` contains **no `LICENSE` file** in the cloned tree (contrary to informal third-party summaries). Each target repository's upstream license was fetched and verified directly below.

---

## 1. Upstream Repository License Verification

| Project | GitHub Slug | License File | Verified Header |
| --- | --- | --- | --- |
| `PySnooper` | `cool-RR/PySnooper` | `LICENSE` | MIT License \| Copyright (c) 2019 Ram Rachum and collaborators |
| `cookiecutter` | `cookiecutter/cookiecutter` | `LICENSE` | BSD-style (`Copyright (c) 2013-2026, Audrey M. Roy Greenfeld \| All rights reserved.`) |
| `httpie` | `jakubroztocil/httpie` | `LICENSE` | BSD-style (`Copyright © 2012-2022 Jakub Roztocil`) |
| `sanic` | `huge-success/sanic` | `LICENSE` | MIT License \| Copyright (c) 2016-present Sanic Community |
| `tqdm` | `tqdm/tqdm` | `LICENCE` | MIT License (`tqdm` collaborative work) |

---

## 2. Import Summary & Population Counts

| Metric | Count | Notes |
| --- | ---: | --- |
| **BugsInPy total cataloged directories** | 501 | Across 17 Python projects in cloned metadata tree |
| **Selected Phase 7 subset inspected** | 26 | 5 compact Python projects |
| **Successfully fetched & imported** | **26** | All 26 modified buggy/fixed file snapshots fetched at exact commit hashes |
| **Excluded during fetch** | 0 | Zero missing files |
| **Cross-file bugs (>1 modified `.py` file)** | 4 | `PySnooper#1`, `cookiecutter#4`, `httpie#2`, `tqdm#2` |
| **Total extracted production patch hunks** | 57 | Test files excluded automatically |
| **Ambiguous hunks (`exclude_from_strict=True`)** | 34 | Pure-addition or sprawling (>4 hunk / >40 line) patches |
| **Bugs with ≥1 clean removed-line anchor** | 19 | **23** strict non-ambiguous hunks |
| **Ambiguous-only bugs** | 7 | `PySnooper#2`, `cookiecutter#4`, `httpie#2`, `httpie#3`, `sanic#2`, `tqdm#3`, `tqdm#9` |

---

## 3. Ground-Truth Mapping Methodology & Limitations

- **Patch parsing:** Extracted via `backend/app/benchmarking/bugfix_gt_adapter.py` (`parse_unified_diff` + AST `resolve_enclosing_function` over buggy source only).
- **Checksums:** Separate SHA-256 `buggy_checksum` and `fixed_checksum` recorded in `backend/reviewx.db` (`datasets` table) for all 26 imported records.
- **No code execution:** Zero imported `.py` files, `setup.sh`, or `run_test.sh` scripts were executed.
- **Snapshot scope limitation:** Only the modified `.py` file(s) per bug were downloaded (not full upstream repository trees). A full checkout of each upstream repo at `buggy_commit_id` is recommended before running live **Configs D/E/F** so the Phase 2 call graph and dependency graph have complete caller/callee context.

---

## 4. Strict Ground-Truth Isolation & Leakage Audit

- **Zero structural leaks:** `0` diff markers (`diff --git`, `@@ -`), `0` `fixed_commit_id` hashes, `0` GT defect IDs, and `0` GT titles appeared in any reviewer prompt.
- **Automated snippet-check audit:** The raw substring checker flagged **7** alerts across 3 bugs (`PySnooper#2`: 2, `cookiecutter#4`: 4, `tqdm#2`: 1). Manual inspection confirmed **all 7 were false positives** caused by:
  - Re-indented/refactored lines in `fixed` sharing substrings already present in `buggy` (`PySnooper#2`: `stack = self.thread_local.__dict__.setdefault(`).
  - Comparing a fixed file only against its own buggy counterpart instead of the union of buggy files in the same multi-file snapshot (`cookiecutter#4`: `from .hooks import run_hook`, `tqdm#2`: `# assume ANSI reset is required`).
- **Conclusion:** Reviewer inputs contained strictly `buggy/` source code only (`fixed_code_excluded=True` on all 26 dataset rows).
