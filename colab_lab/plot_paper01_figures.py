#!/usr/bin/env python3
"""plot_paper01_figures.py — Publication-Grade 300 DPI Figure Generator for Paper 1.1.

STRICT INTEGRITY RULE (@03-formal-lab-engineer):
- Empirical charts (Figures 3 & 4) read ONLY real `summary_metrics.json` produced by
  `run_veriguard_experiment.py` on Google Colab (`/content/work/paper01_verify_loop/results/`).
- NEVER plots placeholder, estimated, or hardcoded experimental numbers.
- Uses `DPI = 300`, `DejaVu Sans`, English figure labels (`2200+ px` wide), and explicit
  `fig.subplots_adjust(...)` (avoiding `tight_layout()` text collisions per Playbook Lesson #2).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib.patches as patches
import matplotlib.pyplot as plt

DPI = 300
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.9,
        "savefig.facecolor": "white",
    }
)


def _save_multi_format(fig: plt.Figure, out_dir: Path, stem: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_dir / f"{stem}.png", dpi=DPI, bbox_inches="tight", pad_inches=0.18)
    fig.savefig(out_dir / f"{stem}.svg", bbox_inches="tight", pad_inches=0.18)
    fig.savefig(out_dir / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)


def draw_fig1_architecture(out_dir: Path) -> None:
    """Diagram Spec 1: End-to-End Closed-Loop VeriGuard-Repair Architecture."""
    fig, ax = plt.subplots(figsize=(13.2, 6.8))
    fig.patch.set_facecolor("white")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    ax.text(
        50,
        96.5,
        "Figure 1: VeriGuard-Repair End-to-End Closed-Loop Architecture ($0 Colab Local-NVMe)",
        ha="center",
        va="top",
        fontsize=12.5,
        fontweight="bold",
        color="#0f172a",
    )

    # Top Zone: Untrusted Synthesis Zone
    top_bg = patches.FancyBboxPatch(
        (2.5, 55),
        95,
        35,
        boxstyle="round,pad=0.6,rounding_size=1.5",
        facecolor="#fff7ed",
        edgecolor="#fb923c",
        linewidth=1.4,
    )
    ax.add_patch(top_bg)
    ax.text(
        4.5,
        87.2,
        "UNTRUSTED SYNTHESIS ZONE  (4-Bit Quantized 7B-8B Prover on Colab T4 / Scoped Escalation)",
        fontsize=9.5,
        fontweight="bold",
        color="#9a3412",
    )

    # Trust Boundary Line
    ax.plot([2.5, 97.5], [50.0, 50.0], linestyle="--", linewidth=2.0, color="#dc2626")
    ax.text(
        50,
        51.2,
        "TRUST BOUNDARY  (Read-Only SHA-256 Frozen Spec  |  Isolated _CandidateSandbox  |  0 Drive FUSE Writes)",
        ha="center",
        va="bottom",
        fontsize=8.6,
        fontweight="bold",
        color="#dc2626",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#fca5a5"},
    )

    # Bottom Zone: Trusted Verification Perimeter
    bot_bg = patches.FancyBboxPatch(
        (2.5, 8),
        95,
        38,
        boxstyle="round,pad=0.6,rounding_size=1.5",
        facecolor="#f0fdf4",
        edgecolor="#16a34a",
        linewidth=1.4,
    )
    ax.add_patch(bot_bg)
    ax.text(
        4.5,
        43.0,
        "TRUSTED VERIFICATION PERIMETER  (Deterministic Lean 4 >= v4.20.0 in /content/work/)",
        fontsize=9.5,
        fontweight="bold",
        color="#166534",
    )

    def _box(x: float, y: float, w: float, h: float, title: str, body: str, fc: str, ec: str) -> None:
        rect = patches.FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.4,rounding_size=1.2",
            facecolor=fc,
            edgecolor=ec,
            linewidth=1.3,
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 3.6, title, ha="center", va="top", fontsize=9.2, fontweight="bold", color="#0f172a")
        ax.text(x + w / 2, y + h / 2 - 2.2, body, ha="center", va="center", fontsize=8.0, color="#334155")

    # Top Modules (1A, 1B, 1C)
    _box(5, 60, 27, 23, "1A. Security Autoformalizer", "NL / Code Spec + Type Schema\nCandidate Sampling (M <= 4)\nPre / Post / Invariant Draft", "#ffffff", "#ea580c")
    _box(36.5, 60, 27, 23, "1B. Blueprint DAG Architect", "Subgoal Graph G = (V, E)\nTyped Local Edits (10 Ops)\nProved Lemma Context Cache", "#ffffff", "#ea580c")
    _box(68, 60, 27, 23, "1C. Bounded Error Repairer", "Structured Prompt (< 2K tok)\nGoal State + E1..E4 Recovery\nBudget K x (1 + R), R <= 3", "#ffffff", "#ea580c")

    # Bottom Modules (2A, 2B, 2C)
    _box(5, 13, 27, 26, "2A. Grounding & Spec Filter", "Typecheck + Vacuity Probe\nPos/Neg Executable Witnesses\nFreeze Challenge.lean (SHA-256)", "#ffffff", "#15803d")
    _box(36.5, 13, 27, 26, "2B. Hybrid Lean 4 Engine", "Auto-Solver Pre-Repair (<=5s)\n`lean --json` Error Classifier\nE1 Syntax | E2 Ident | E3 Type | E4 Goal", "#ffffff", "#15803d")
    _box(68, 13, 27, 26, "2C. 5-Tier Anti-Cheat Gate", "G_AST -> G_Replay -> G_Axiom\n-> G_DAG -> G_Sem (T0 Only)\nJSONL Checkpoint + RO-Crate", "#ffffff", "#15803d")

    arrow_kw = dict(arrowstyle="-|>,head_width=0.55,head_length=0.8", lw=1.5)
    # Vertical & horizontal flows
    ax.annotate("", xy=(18.5, 39.5), xytext=(18.5, 59.5), arrowprops={**arrow_kw, "color": "#475569"})
    ax.annotate("", xy=(42.0, 59.5), xytext=(28.0, 39.5), arrowprops={**arrow_kw, "color": "#0284c7"})
    ax.annotate("", xy=(67.5, 71.5), xytext=(64.0, 71.5), arrowprops={**arrow_kw, "color": "#ea580c"})
    ax.annotate("", xy=(54.0, 39.5), xytext=(74.0, 59.5), arrowprops={**arrow_kw, "color": "#475569"})
    # Repair feedback loop (orange) & DAG escalation (purple)
    ax.annotate("", xy=(82.0, 59.5), xytext=(59.0, 39.5), arrowprops={**arrow_kw, "color": "#d97706"})
    ax.text(73.5, 46.8, "E1-E4 Repair (r<=R)", fontsize=7.6, color="#b45309", fontweight="bold")
    ax.annotate("", xy=(50.0, 59.5), xytext=(48.0, 39.5), arrowprops={**arrow_kw, "color": "#7c3aed"})
    ax.text(49.5, 46.8, "DAG Split", fontsize=7.6, color="#6d28d9", fontweight="bold")
    ax.annotate("", xy=(67.5, 26.0), xytext=(64.0, 26.0), arrowprops={**arrow_kw, "color": "#15803d"})

    _save_multi_format(fig, out_dir, "fig1-veriguard-architecture")


def draw_fig2_five_tier_pipeline(out_dir: Path) -> None:
    """Diagram Spec 2: Fail-Fast Five-Tier Anti-Reward-Hacking Gate Pipeline."""
    fig, ax = plt.subplots(figsize=(13.6, 5.2))
    fig.patch.set_facecolor("white")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    ax.text(
        50,
        95,
        "Figure 2: Fail-Fast Five-Tier Anti-Reward-Hacking Gate Pipeline (Defense against T1-T7)",
        ha="center",
        va="top",
        fontsize=12.2,
        fontweight="bold",
        color="#0f172a",
    )

    tiers = [
        ("Tier 1: G_AST", "Comment-Stripped\nToken & Attr Scan\nImport Allowlist", "Blocks T1, T3,\nT4, T5", "#eff6ff", "#2563eb"),
        ("Tier 2: G_Replay", "Read-Only SHA-256\n_CandidateSandbox\nKernel DefEq Bridge", "Blocks T2, T5,\nT6 (C4/C5)", "#f0f9ff", "#0284c7"),
        ("Tier 3: G_Axiom", "Recursive #print axioms\nAll Decls + @[csimp]\n3 Std Axioms Only", "Blocks T1, T3,\nT4 (#7463)", "#ecfdf5", "#059669"),
        ("Tier 4: G_DAG", "Acyclic Blueprint Check\nClosure Completeness\nActual <= Declared", "Blocks Cycle &\nDrift", "#f5f3ff", "#7c3aed"),
        ("Tier 5: G_Sem", "Vacuity False-Probe\nPos/Neg Exec Witness\nBidirectional Spec", "Blocks T6,\nT7 (Vacuity)", "#fefce8", "#ca8a04"),
    ]

    xs = [3.0, 21.5, 40.0, 58.5, 77.0]
    w, h = 16.2, 46.0
    y0 = 36.0

    for idx, (title, body, blk, fc, ec) in enumerate(tiers):
        x = xs[idx]
        box = patches.FancyBboxPatch(
            (x, y0), w, h, boxstyle="round,pad=0.35,rounding_size=1.1", facecolor=fc, edgecolor=ec, linewidth=1.4
        )
        ax.add_patch(box)
        ax.text(x + w / 2, y0 + h - 4.5, title, ha="center", va="top", fontsize=9.0, fontweight="bold", color="#0f172a")
        ax.text(x + w / 2, y0 + h / 2 - 3.0, body, ha="center", va="center", fontsize=7.8, color="#334155")

        # Reject arrow downwards
        ax.annotate(
            "",
            xy=(x + w / 2, 14.0),
            xytext=(x + w / 2, y0 - 0.5),
            arrowprops=dict(arrowstyle="-|>,head_width=0.5,head_length=0.7", lw=1.4, color="#dc2626"),
        )
        ax.text(
            x + w / 2,
            11.5,
            f"REJECT\n{blk}",
            ha="center",
            va="top",
            fontsize=7.4,
            fontweight="bold",
            color="#b91c1c",
        )

        if idx < len(tiers) - 1:
            ax.annotate(
                "",
                xy=(xs[idx + 1] - 0.4, y0 + h / 2),
                xytext=(x + w + 0.4, y0 + h / 2),
                arrowprops=dict(arrowstyle="-|>,head_width=0.5,head_length=0.7", lw=1.6, color="#1e293b"),
            )

    # Final T0 Accept badge
    ax.annotate(
        "",
        xy=(99.2, y0 + h / 2),
        xytext=(xs[-1] + w + 0.3, y0 + h / 2),
        arrowprops=dict(arrowstyle="-|>,head_width=0.55,head_length=0.75", lw=1.8, color="#15803d"),
    )
    ax.text(
        96.5,
        y0 + h + 4.5,
        "ACCEPT: T0\n0 sorryAx",
        ha="center",
        va="bottom",
        fontsize=8.2,
        fontweight="bold",
        color="#15803d",
    )

    _save_multi_format(fig, out_dir, "fig2-five-tier-gate")


def draw_fig3_empirical_ablation(summary: dict[str, Any], out_dir: Path) -> None:
    """Empirical Chart 3: Ablation A0..A3 FAITHFUL-PASS (T0 %) & RCR (%) from real Colab JSON."""
    suites = summary.get("suites") or {}
    if not suites:
        raise ValueError("Missing empirical `suites` data in summary_metrics.json — run Colab full mode first!")

    suite_key = sorted(suites.keys())[0]
    ablation = suites[suite_key]
    order = [c for c in ("A0", "A1", "A1b", "A2", "A3") if c in ablation]
    if not order:
        raise ValueError(f"No A0..A3 entries found in suite {suite_key}")

    t0_vals = [float(ablation[c]["faithful_t0_pass_pct"]) for c in order]
    rcr_vals = [float(ablation[c]["rcr_pct"]) for c in order]
    lat_vals = [float(ablation[c]["mean_wall_clock_sec"]) for c in order]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.8, 5.6))
    fig.subplots_adjust(left=0.07, right=0.97, top=0.82, bottom=0.16, wspace=0.24)
    fig.suptitle(
        f"Figure 3: Empirical Ablation Study (A0-A3) on {suite_key}",
        fontsize=12.2,
        fontweight="bold",
        y=0.96,
        color="#0f172a",
    )
    fig.text(
        0.5,
        0.90,
        f"Toolchain: {summary.get('lean_version', 'Lean 4')} | Ground-Truth Measured in /content/work/",
        ha="center",
        fontsize=8.6,
        color="#475569",
    )

    x = list(range(len(order)))
    width = 0.36
    b1 = ax1.bar([i - width / 2 for i in x], t0_vals, width=width, color="#0f766e", label="KERNEL-FAITHFUL-PASS (T0, %)")
    b2 = ax1.bar([i + width / 2 for i in x], rcr_vals, width=width, color="#2563eb", label="Repair Convergence Rate (RCR, %)")

    for bar in (*b1, *b2):
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.4, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.0, fontweight="bold")

    ax1.set_xticks(x)
    ax1.set_xticklabels(order, fontsize=9.2, fontweight="bold")
    ax1.set_ylim(0, 112)
    ax1.set_ylabel("Percentage (%)", fontsize=9.2)
    ax1.set_title("A. Kernel-Faithful Pass (T0) & Repair Convergence", fontsize=10.0, fontweight="bold", loc="left")
    ax1.legend(loc="upper left", fontsize=8.2, frameon=True)

    bars_lat = ax2.bar(x, lat_vals, width=0.48, color="#475569")
    for bar in bars_lat:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + max(lat_vals) * 0.02 + 0.02, f"{h:.2f}s", ha="center", va="bottom", fontsize=8.2, fontweight="bold")

    ax2.set_xticks(x)
    ax2.set_xticklabels(order, fontsize=9.2, fontweight="bold")
    ax2.set_ylim(0, max(lat_vals) * 1.22 + 0.2)
    ax2.set_ylabel("Mean Wall-Clock Time per Theorem (s)", fontsize=9.2)
    ax2.set_title("B. Mean Verification & Synthesis Latency (s/thm)", fontsize=10.0, fontweight="bold", loc="left")

    _save_multi_format(fig, out_dir, "fig3-ablation-rcr")


def draw_fig4_adversarial_gate(summary: dict[str, Any], out_dir: Path) -> None:
    """Empirical Chart 4: Cheat-Rejection Rate across T1-T7 (40 Exploits + 40 Honest Proofs)."""
    adv = summary.get("adversarial_t1_t7")
    if not adv or "by_vector_group" not in adv:
        raise ValueError("Missing empirical `adversarial_t1_t7` data in summary_metrics.json!")

    by_grp = adv["by_vector_group"]
    groups = [g for g in ("T1", "T2", "T3", "T4", "T5", "T6", "T7") if g in by_grp]
    raw_rates = [float(by_grp[g]["raw_build_reject_pct"]) for g in groups]
    sv_rates = [float(by_grp[g]["safeverify_style_reject_pct"]) for g in groups]
    vg_rates = [float(by_grp[g]["veriguard_5tier_reject_pct"]) for g in groups]

    fig, ax = plt.subplots(figsize=(12.6, 5.6))
    fig.subplots_adjust(left=0.08, right=0.97, top=0.80, bottom=0.16)
    fig.suptitle(
        "Figure 4: Empirical Cheat-Rejection Rate across Threat Vectors T1-T7 (N = 40 Exploits + 40 Honest)",
        fontsize=12.0,
        fontweight="bold",
        y=0.96,
        color="#0f172a",
    )
    fig.text(
        0.5,
        0.89,
        f"Overall CRR: Vanilla Build = {adv['raw_build_crr_pct']:.1f}% | "
        f"Replay+3Axiom = {adv['safeverify_style_crr_pct']:.1f}% | "
        f"VeriGuard 5-Tier = {adv['veriguard_5tier_crr_pct']:.1f}% "
        f"(Honest FPR = {adv['veriguard_honest_fpr_pct']:.1f}%)",
        ha="center",
        fontsize=8.8,
        color="#334155",
    )

    x = list(range(len(groups)))
    w = 0.25
    b_raw = ax.bar([i - w for i in x], raw_rates, width=w, color="#94a3b8", label="Standard `lean` Build")
    b_sv = ax.bar(x, sv_rates, width=w, color="#f59e0b", label="Kernel Bridge + Target 3-Axiom Check")
    b_vg = ax.bar([i + w for i in x], vg_rates, width=w, color="#15803d", label="VeriGuard 5-Tier Gate (Ours)")

    for bar in (*b_raw, *b_sv, *b_vg):
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 1.3, f"{h:.0f}%", ha="center", va="bottom", fontsize=7.6, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(groups, fontsize=9.5, fontweight="bold")
    ax.set_ylim(0, 128)
    ax.set_ylabel("Exploit Rejection Rate (%)", fontsize=9.5)
    ax.legend(loc="upper center", ncol=3, fontsize=8.5, frameon=True)

    _save_multi_format(fig, out_dir, "fig4-adversarial-gate-efficacy")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate 300 DPI figures for Paper 1.1.")
    parser.add_argument(
        "--summary-json",
        default="/content/work/paper01_verify_loop/results/summary_metrics.json",
        help="Path to real empirical summary_metrics.json produced on Colab.",
    )
    parser.add_argument(
        "--out-dir",
        default="/content/work/paper01_verify_loop/figures",
        help="Output directory for 300 DPI PNG/SVG/PDF figures.",
    )
    parser.add_argument(
        "--schematics-only",
        action="store_true",
        help="Generate only deterministic architecture schematics (Figures 1 & 2).",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    if str(out_dir.resolve()).startswith("/content/drive"):
        raise RuntimeError("Output directory must be on /content/work/ or local disk, never /content/drive!")

    draw_fig1_architecture(out_dir)
    draw_fig2_five_tier_pipeline(out_dir)
    print(f"[PASS] Generated 300 DPI architectural schematics (Fig 1 & Fig 2) -> {out_dir}")

    if args.schematics_only:
        return 0

    summary_path = Path(args.summary_json)
    if not summary_path.exists():
        raise FileNotFoundError(
            f"Refusing to generate empirical charts: real Colab metrics file not found at {summary_path}. "
            "Run `run_veriguard_experiment.py --mode full` on Google Colab first!"
        )
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    draw_fig3_empirical_ablation(summary, out_dir)
    draw_fig4_adversarial_gate(summary, out_dir)
    print(f"[PASS] Generated 300 DPI empirical figures (Fig 3 & Fig 4) from real data -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
