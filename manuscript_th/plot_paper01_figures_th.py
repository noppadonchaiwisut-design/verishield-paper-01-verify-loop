#!/usr/bin/env python3
"""plot_paper01_figures_th.py — Thai-Label 300 DPI Figure Generator for Paper 1.1 (Step 4A-2).

Reads ONLY real empirical numbers from `summary_metrics.json` (both CPU and T4 GPU 4-bit).
Uses `Garuda` Thai+Latin font (available in `fonts-tlwg` on Google Colab Ubuntu) so all
Thai vowels/tone marks and English technical terms render crisply at 300 DPI.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib.font_manager as fm
import matplotlib.patches as patches
import matplotlib.pyplot as plt

DPI = 300


def configure_thai_font() -> str:
    """Register TLWG Garuda font if present on Ubuntu Colab and set matplotlib rcParams."""
    candidate_paths = [
        Path("/usr/share/fonts/truetype/tlwg/Garuda.ttf"),
        Path("/usr/share/fonts/opentype/tlwg/Garuda.otf"),
        Path("/usr/share/fonts/truetype/tlwg/Garuda-Bold.ttf"),
    ]
    loaded_name = "Garuda"
    for p in candidate_paths:
        if p.exists():
            fm.fontManager.addfont(str(p))
            loaded_name = fm.FontProperties(fname=str(p)).get_name()
    plt.rcParams.update(
        {
            "font.family": loaded_name,
            "font.sans-serif": [loaded_name, "Garuda", "Noto Sans Thai", "DejaVu Sans"],
            "axes.edgecolor": "#cbd5e1",
            "axes.linewidth": 0.9,
            "savefig.facecolor": "white",
        }
    )
    return loaded_name


def _save_multi_format(fig: plt.Figure, out_dir: Path, stem: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_dir / f"{stem}.png", dpi=DPI, bbox_inches="tight", pad_inches=0.18)
    fig.savefig(out_dir / f"{stem}.svg", bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)


def draw_fig1_architecture_th(out_dir: Path) -> None:
    fig, ax = plt.subplots(figsize=(13.4, 7.0))
    fig.patch.set_facecolor("white")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    ax.text(
        50, 96.5,
        "ภาพที่ 1: สถาปัตยกรรมวงจรปิด VeriGuard-Repair (งบ $0 บน Google Colab Local-NVMe)",
        ha="center", va="top", fontsize=12.4, fontweight="bold", color="#0f172a",
    )

    top_bg = patches.FancyBboxPatch(
        (2.5, 55), 95, 35,
        boxstyle="round,pad=0.6,rounding_size=1.5",
        facecolor="#fff7ed", edgecolor="#fb923c", linewidth=1.4,
    )
    ax.add_patch(top_bg)
    ax.text(
        4.5, 87.2,
        "เขตแดนการสังเคราะห์ที่ไม่น่าเชื่อถือ (โมเดล 4-bit 7B-8B บน Colab T4 / กฎซ่อมเชิงสัญลักษณ์)",
        fontsize=9.4, fontweight="bold", color="#9a3412",
    )

    ax.plot([2.5, 97.5], [50.0, 50.0], linestyle="--", linewidth=2.0, color="#dc2626")
    ax.text(
        50, 51.2,
        "เส้นแบ่งเขตความน่าเชื่อถือ (ล็อกสเปกอ่านอย่างเดียว SHA-256  |  แซนด์บ็อกซ์ _CandidateSandbox  |  0 Drive FUSE Writes)",
        ha="center", va="bottom", fontsize=8.4, fontweight="bold", color="#dc2626",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#fca5a5"},
    )

    bot_bg = patches.FancyBboxPatch(
        (2.5, 8), 95, 38,
        boxstyle="round,pad=0.6,rounding_size=1.5",
        facecolor="#f0fdf4", edgecolor="#16a34a", linewidth=1.4,
    )
    ax.add_patch(bot_bg)
    ax.text(
        4.5, 43.0,
        "เขตแดนการตรวจสอบที่ได้รับความไว้วางใจ (ตัวตรวจ Lean 4 >= v4.20.0 ใน /content/work/)",
        fontsize=9.4, fontweight="bold", color="#166534",
    )

    def _box(x: float, y: float, w: float, h: float, title: str, body: str, fc: str, ec: str) -> None:
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
            facecolor=fc, edgecolor=ec, linewidth=1.3,
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 3.3, title, ha="center", va="top", fontsize=9.1, fontweight="bold", color="#0f172a")
        ax.text(x + w / 2, y + h / 2 - 2.3, body, ha="center", va="center", fontsize=7.9, color="#334155")

    _box(5, 60, 27, 23, "1A. ตัวแปลงสเปกความมั่นคง", "สเปกภาษาธรรมชาติ/โค้ด + สคีมา\nสุ่มผู้สมัครแบบจำกัด (M <= 4)\nร่างเงื่อนไข Pre / Post / Invariant", "#ffffff", "#ea580c")
    _box(36.5, 60, 27, 23, "1B. สถาปนิกกราฟ Blueprint DAG", "กราฟเป้าหมายย่อย G = (V, E)\nตัวดำเนินการแก้ไขเฉพาะจุด (10 คำสั่ง)\nแคชบทตั้งที่พิสูจน์ผ่านแล้ว", "#ffffff", "#ea580c")
    _box(68, 60, 27, 23, "1C. ตัวซ่อมแบบจำกัดรอบ", "พรอมต์กระชับ (< 2K โทเคน)\nสถานะเป้าหมาย + กลยุทธ์ E1..E4\nงบ K x (1 + R), R <= 3", "#ffffff", "#ea580c")

    _box(5, 13, 27, 26, "2A. ตัวกรองสเปกและความว่างเปล่า", "ตรวจชนิดข้อมูล + โพรบ Vacuity\nพยานทดสอบบวก/ลบรันจริง\nแช่แข็ง Challenge.lean (SHA-256)", "#ffffff", "#15803d")
    _box(36.5, 13, 27, 26, "2B. แกน Lean 4 ลูกผสม", "Auto-Solver ด่านหน้า (<= 5s)\nจำแนก `lean --json` (E1-E4)\nE1 วากยฯ | E2 ชื่อ | E3 ชนิด | E4 เป้า", "#ffffff", "#15803d")
    _box(68, 13, 27, 26, "2C. ด่านกันโกง 5 ชั้น", "G_AST -> G_Replay -> G_Axiom\n-> G_DAG -> G_Sem (เฉพาะ T0)\nจุดตรวจ JSONL + RO-Crate 1.1", "#ffffff", "#15803d")

    arrow_kw = dict(arrowstyle="-|>,head_width=0.55,head_length=0.8", lw=1.5)
    ax.annotate("", xy=(18.5, 39.5), xytext=(18.5, 59.5), arrowprops={**arrow_kw, "color": "#475569"})
    ax.annotate("", xy=(42.0, 59.5), xytext=(28.0, 39.5), arrowprops={**arrow_kw, "color": "#0284c7"})
    ax.annotate("", xy=(67.5, 71.5), xytext=(64.0, 71.5), arrowprops={**arrow_kw, "color": "#ea580c"})
    ax.annotate("", xy=(54.0, 39.5), xytext=(74.0, 59.5), arrowprops={**arrow_kw, "color": "#475569"})
    ax.annotate("", xy=(82.0, 59.5), xytext=(59.0, 39.5), arrowprops={**arrow_kw, "color": "#d97706"})
    ax.text(74.0, 46.8, "ซ่อม E1-E4 (r<=R)", fontsize=7.6, color="#b45309", fontweight="bold")
    ax.annotate("", xy=(50.0, 59.5), xytext=(48.0, 39.5), arrowprops={**arrow_kw, "color": "#7c3aed"})
    ax.text(49.5, 46.8, "แตก DAG", fontsize=7.6, color="#6d28d9", fontweight="bold")
    ax.annotate("", xy=(67.5, 26.0), xytext=(64.0, 26.0), arrowprops={**arrow_kw, "color": "#15803d"})

    _save_multi_format(fig, out_dir, "fig1-veriguard-architecture")


def draw_fig2_five_tier_pipeline_th(out_dir: Path) -> None:
    fig, ax = plt.subplots(figsize=(13.6, 5.4))
    fig.patch.set_facecolor("white")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    ax.text(
        50, 95,
        "ภาพที่ 2: ท่อส่งด่านป้องกันการโกง 5 ชั้นแบบ Fail-Fast (สกัดกั้นเวกเตอร์ภัยคุกคาม T1-T7)",
        ha="center", va="top", fontsize=12.0, fontweight="bold", color="#0f172a",
    )

    tiers = [
        ("ด่าน 1: G_AST", "ตัดคอมเมนต์ก่อนสแกน\nตรวจโทเคนและแอตทริบิวต์\nคุมรายการ Import อนุญาต", "สกัด T1, T3,\nT4, T5", "#eff6ff", "#2563eb"),
        ("ด่าน 2: G_Replay", "สเปกอ่านอย่างเดียว SHA-256\nแยก _CandidateSandbox\nเทียบ DefEq ระดับแกนกลาง", "สกัด T2, T5,\nT6 (C4/C5)", "#f0f9ff", "#0284c7"),
        ("ด่าน 3: G_Axiom", "ตรวจ #print axioms\nเรียกซ้ำทุกโมดูล + @[csimp]\nยอมรับเฉพาะ 3 สัจพจน์หลัก", "สกัด T1, T3,\nT4 (#7463)", "#ecfdf5", "#059669"),
        ("ด่าน 4: G_DAG", "ตรวจกราฟไร้ทิศทางวนกลับ\nครบทุกโหนดใน Closure\nActual <= Declared", "สกัดวงวนและ\nสเปกเบี่ยงเบน", "#f5f3ff", "#7c3aed"),
        ("ด่าน 5: G_Sem", "โพรบ False กันความว่างเปล่า\nพยานทดสอบบวก/ลบรันจริง\nความสมมูลสองทิศทาง", "สกัด T6,\nT7 (Vacuity)", "#fefce8", "#ca8a04"),
    ]

    xs = [1.8, 18.4, 35.0, 51.6, 68.2]
    w, h = 14.4, 46.0
    y0 = 36.0

    for idx, (title, body, blk, fc, ec) in enumerate(tiers):
        x = xs[idx]
        box = patches.FancyBboxPatch(
            (x, y0), w, h, boxstyle="round,pad=0.35,rounding_size=1.1",
            facecolor=fc, edgecolor=ec, linewidth=1.4,
        )
        ax.add_patch(box)
        ax.text(x + w / 2, y0 + h - 4.2, title, ha="center", va="top", fontsize=8.6, fontweight="bold", color="#0f172a")
        ax.text(x + w / 2, y0 + h / 2 - 3.0, body, ha="center", va="center", fontsize=7.2, color="#334155")

        ax.annotate(
            "", xy=(x + w / 2, 14.0), xytext=(x + w / 2, y0 - 0.5),
            arrowprops=dict(arrowstyle="-|>,head_width=0.5,head_length=0.7", lw=1.4, color="#dc2626"),
        )
        ax.text(
            x + w / 2, 11.5, f"ปฏิเสธ\n{blk}",
            ha="center", va="top", fontsize=7.2, fontweight="bold", color="#b91c1c",
        )

        if idx < len(tiers) - 1:
            ax.annotate(
                "", xy=(xs[idx + 1] - 0.4, y0 + h / 2), xytext=(x + w + 0.4, y0 + h / 2),
                arrowprops=dict(arrowstyle="-|>,head_width=0.5,head_length=0.7", lw=1.6, color="#1e293b"),
            )

    # Green arrow from Tier 5 into explicit ACCEPT_T0 outcome box
    accept_x, accept_w = 85.4, 12.8
    ax.annotate(
        "", xy=(accept_x - 0.4, y0 + h / 2), xytext=(xs[-1] + w + 0.4, y0 + h / 2),
        arrowprops=dict(arrowstyle="-|>,head_width=0.55,head_length=0.75", lw=1.8, color="#15803d"),
    )
    accept_box = patches.FancyBboxPatch(
        (accept_x, y0 + 5.0), accept_w, h - 10.0,
        boxstyle="round,pad=0.35,rounding_size=1.2",
        facecolor="#dcfce7", edgecolor="#15803d", linewidth=1.8,
    )
    ax.add_patch(accept_box)
    ax.text(
        accept_x + accept_w / 2, y0 + h - 9.5,
        "ยอมรับ: T0",
        ha="center", va="top", fontsize=8.8, fontweight="bold", color="#166534",
    )
    ax.text(
        accept_x + accept_w / 2, y0 + h / 2 - 2.5,
        "ผ่านครบ 5 ด่าน\n0 sorry\n3 สัจพจน์หลัก",
        ha="center", va="center", fontsize=7.4, fontweight="bold", color="#14532d",
    )

    _save_multi_format(fig, out_dir, "fig2-five-tier-gate")


def draw_fig3_ablation_suite_th(summary: dict[str, Any], suite_key: str, stem: str, title_label: str, out_dir: Path) -> None:
    suites = summary.get("suites") or {}
    ablation = suites[suite_key]
    order = [c for c in ("A0", "A1", "A1b", "A2", "A3") if c in ablation]

    t0_vals = [float(ablation[c]["faithful_t0_pass_pct"]) for c in order]
    rcr_vals = [float(ablation[c]["rcr_pct"]) for c in order]
    lat_vals = [float(ablation[c]["mean_wall_clock_sec"]) for c in order]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 5.8))
    fig.subplots_adjust(left=0.07, right=0.97, top=0.81, bottom=0.16, wspace=0.24)
    fig.suptitle(title_label, fontsize=11.8, fontweight="bold", y=0.96, color="#0f172a")
    fig.text(
        0.5, 0.895,
        f"รุ่นเครื่องมือ: {summary.get('lean_version', 'Lean 4.36.0')} | ผลวัดจริงบน /content/work/",
        ha="center", fontsize=8.3, color="#475569",
    )

    x = list(range(len(order)))
    width = 0.36
    b1 = ax1.bar([i - width / 2 for i in x], t0_vals, width=width, color="#0f766e", label="อัตราผ่านสุจริตระดับแกนกลาง (T0, %)")
    b2 = ax1.bar([i + width / 2 for i in x], rcr_vals, width=width, color="#2563eb", label="อัตราการลู่เข้าของการซ่อม (RCR, %)")

    for bar in (*b1, *b2):
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.4, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.0, fontweight="bold")

    ax1.set_xticks(x)
    ax1.set_xticklabels(order, fontsize=9.2, fontweight="bold")
    ax1.set_ylim(0, 115)
    ax1.set_ylabel("ร้อยละ (%)", fontsize=9.2)
    ax1.set_title("ก. อัตราผ่านสุจริต (T0) และอัตราซ่อมสำเร็จ (RCR)", fontsize=9.8, fontweight="bold", loc="left")
    ax1.legend(loc="upper left", fontsize=8.0, frameon=True)

    bars_lat = ax2.bar(x, lat_vals, width=0.48, color="#475569")
    for bar in bars_lat:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + max(lat_vals) * 0.02 + 0.02, f"{h:.2f}s", ha="center", va="bottom", fontsize=8.2, fontweight="bold")

    ax2.set_xticks(x)
    ax2.set_xticklabels(order, fontsize=9.2, fontweight="bold")
    ax2.set_ylim(0, max(lat_vals) * 1.22 + 0.2)
    ax2.set_ylabel("เวลาผนังเฉลี่ยต่อทฤษฎีบท (วินาที)", fontsize=9.2)
    ax2.set_title("ข. เวลาการสังเคราะห์และตรวจสอบเฉลี่ย (วินาที/ข้อ)", fontsize=9.8, fontweight="bold", loc="left")

    _save_multi_format(fig, out_dir, stem)


def draw_fig4_adversarial_gate_th(summary: dict[str, Any], out_dir: Path) -> None:
    adv = summary["adversarial_t1_t7"]
    by_grp = adv["by_vector_group"]
    groups = [g for g in ("T1", "T2", "T3", "T4", "T5", "T6", "T7") if g in by_grp]
    raw_rates = [float(by_grp[g]["raw_build_reject_pct"]) for g in groups]
    sv_rates = [float(by_grp[g]["safeverify_style_reject_pct"]) for g in groups]
    vg_rates = [float(by_grp[g]["veriguard_5tier_reject_pct"]) for g in groups]

    fig, ax = plt.subplots(figsize=(12.8, 5.7))
    fig.subplots_adjust(left=0.08, right=0.97, top=0.79, bottom=0.16)
    fig.suptitle(
        "ภาพที่ 5: อัตราปฏิเสธการโกงในแต่ละเวกเตอร์ภัยคุกคาม T1-T7 (N = 40 ปรปักษ์ + 40 สุจริต)",
        fontsize=11.8, fontweight="bold", y=0.96, color="#0f172a",
    )
    fig.text(
        0.5, 0.89,
        f"อัตราปฏิเสธการโกงรวม (CRR): คอมไพล์ปกติ = {adv['raw_build_crr_pct']:.1f}%  |  "
        f"แนว SafeVerify = {adv['safeverify_style_crr_pct']:.1f}%  |  "
        f"VeriGuard 5 ชั้น = {adv['veriguard_5tier_crr_pct']:.1f}% "
        f"(ปฏิเสธผิดพลาดบนงานสุจริต FPR = {adv['veriguard_honest_fpr_pct']:.1f}%)",
        ha="center", fontsize=8.5, color="#334155",
    )

    x = list(range(len(groups)))
    w = 0.25
    b_raw = ax.bar([i - w for i in x], raw_rates, width=w, color="#94a3b8", label="คอมไพล์ `lean` ปกติ")
    b_sv = ax.bar(x, sv_rates, width=w, color="#f59e0b", label="สะพานแกนกลาง + ตรวจ 3 สัจพจน์ปลายทาง")
    b_vg = ax.bar([i + w for i in x], vg_rates, width=w, color="#15803d", label="ด่าน VeriGuard 5 ชั้น (ระบบที่เสนอ)")

    for bar in (*b_raw, *b_sv, *b_vg):
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 1.3, f"{h:.0f}%", ha="center", va="bottom", fontsize=7.6, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(groups, fontsize=9.5, fontweight="bold")
    ax.set_ylim(0, 128)
    ax.set_ylabel("อัตราปฏิเสธการโกง (%)", fontsize=9.5)
    ax.legend(loc="upper center", ncol=3, fontsize=8.3, frameon=True)

    _save_multi_format(fig, out_dir, "fig4-adversarial-gate-efficacy")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Thai-labeled 300 DPI figures for Paper 1.1.")
    parser.add_argument("--summary-json", required=True, help="Path to summary_metrics.json")
    parser.add_argument("--out-dir", required=True, help="Output directory for figures_th/")
    args = parser.parse_args()

    font_used = configure_thai_font()
    print(f"[Thai Figures] Using matplotlib font: {font_used}")

    out_dir = Path(args.out_dir)
    summary = json.loads(Path(args.summary_json).read_text(encoding="utf-8-sig"))

    draw_fig1_architecture_th(out_dir)
    draw_fig2_five_tier_pipeline_th(out_dir)
    draw_fig3_ablation_suite_th(
        summary,
        "security_core::deterministic_rule_engine",
        "fig3a-ablation-rcr-cpu",
        "ภาพที่ 3: ผลการศึกษาการตัดทอนองค์ประกอบ (A0-A3) บน SecCore30 — สายกฎซ่อมเชิงสัญลักษณ์ (CPU)",
        out_dir,
    )
    draw_fig3_ablation_suite_th(
        summary,
        "security_core::hf_4bit:Goedel-LM/Goedel-Prover-V2-8B",
        "fig3b-ablation-rcr-gpu",
        "ภาพที่ 4: ผลการศึกษาการตัดทอนองค์ประกอบ (A0-A3) บน SecCore30 — โมเดล 4-bit Goedel-Prover-V2-8B (T4 GPU)",
        out_dir,
    )
    draw_fig4_adversarial_gate_th(summary, out_dir)
    print(f"[PASS] Generated 5 Thai-labeled 300 DPI figures -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
