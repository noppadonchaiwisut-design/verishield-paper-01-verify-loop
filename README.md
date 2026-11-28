# VeriGuard-Repair: Verifier-Guided Error-Driven Proof Repair and Budget-Conscious Security Autoformalization in Lean 4 with Five-Tier Anti-Reward-Hacking Guardrails

> **VeriShield Research Program — Paper 1.1 (`v1.0.0`)**  
> **Author:** Noppadon Chaiwisut (`นพดล ชัยวิสูตร`) — Independent Researcher, Thailand  
> **ORCID:** [0009-0005-2881-8458](https://orcid.org/0009-0005-2881-8458)  
> **License:** [CC BY 4.0](./LICENSE)

---

## Overview

`VeriGuard-Repair` is a zero-budget (\$0) neuro-symbolic formal verification architecture for `Lean 4.36.0` that combines:
1. **Bounded Verifier-Guided Error-Driven Proof Repair (`E1`–`E4`)** preceded by a deterministic `Lean 4` auto-solver;
2. **Global Blueprint DAG Decomposition** with typed local edits;
3. **Budget-Conscious Security Autoformalization** with executable witnesses and non-vacuity checks; and
4. **A Fail-Fast Five-Tier Anti-Reward-Hacking Gate** enforcing zero `sorry` usage and strictly standard kernel axioms ($\Omega = \{\text{propext}, \text{Classical.choice}, \text{Quot.sound}\}$).

## Key Empirical Results (`Lean 4.36.0`, \$0 Colab Budget)

- **80-Case Adversarial Benchmark (`T1`–`T7` + Honest):** Five-Tier Gate achieves **100.0% Cheat-Rejection Rate (CRR)** and **0.0% False-Positive Rate (FPR)** (vs. `20.0%` vanilla `lean` and `72.5%` `SafeVerify`-style baseline).
- **SecCore30 CPU Deterministic Engine (`0 GB VRAM`):** Elevates `KERNEL-FAITHFUL-PASS` ($\mathcal{T}_0$) from **16.67% (`A0`)** to **80.00% (`A3`)** (`RCR = 72.73%`, `+19` net theorems, exact McNemar $p = 4 \times 10^{-6}$).
- **SecCore30 T4 GPU (`Goedel-Prover-V2-8B`, 4-bit NF4):** Elevates $\mathcal{T}_0$ from **26.67% (`A0`)** to **36.67% (`A3`)** (`RCR = 9.52%`, `0` cheat leaks, `9.642 GB Peak VRAM`).

## Repository Structure

- [`manuscript_en/`](./manuscript_en/) — English 2-column manuscript ([`paper-01-verify-loop-en.pdf`](./manuscript_en/paper-01-verify-loop-en.pdf), 11 pp.), `main.tex`, `references.bib` (52 verified primary references), `paper01_en.md`, and Colab compilation scripts.
- [`manuscript_th/`](./manuscript_th/) — Thai 1-column manuscript ([`paper-01-verify-loop-th.pdf`](./manuscript_th/paper-01-verify-loop-th.pdf), 18 pp.), `main_th.tex`, `references.bib`, and `paper-01-verify-loop.md`.
- [`figures/`](./figures/) — Publication-grade `300 DPI` figures (`PDF` / `PNG` / `SVG`).
- [`colab_lab/`](./colab_lab/) — Reproducible `/content/work/` Google Colab runbook (`README_COLAB_RUNBOOK.md`), notebook (`colab_paper01_runner.ipynb`), and Python/Lean 4 evaluation harness.
- [`results/`](./results/) & [`results_gpu/`](./results_gpu/) — `RO-Crate 1.1` metadata (`ro-crate-metadata.json`), cryptographic checksums (`SHA256SUMS.txt`, `17/17 OK`), `.jsonl` checkpoints, and `summary_metrics.json`.
- [`CITATION.cff`](./CITATION.cff) & [`LICENSE`](./LICENSE) — Citation metadata and `CC BY 4.0` license.
