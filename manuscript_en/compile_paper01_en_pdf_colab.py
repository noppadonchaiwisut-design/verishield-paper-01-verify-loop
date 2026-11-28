#!/usr/bin/env python3
"""
VeriShield Paper 1.1 (VeriGuard-Repair) — Google Colab English Two-Column pdflatex Compiler
Local-NVMe-First (/content/work/) compliant per AGENTS.md & Step 4B/4C.

Usage in Google Colab:
  1. Upload `paper01_en_colab_bundle.zip` (containing `main.tex`, `references.bib`,
     `plot_paper01_figures_en.py`, `summary_metrics.json`, and `compile_paper01_en_pdf_colab.py`).
  2. Run:
       !mkdir -p /content/work/src_en && unzip -o /content/paper01_en_colab_bundle.zip -d /content/work/src_en
       %run /content/work/src_en/compile_paper01_en_pdf_colab.py
  3. Regenerates all 5 English 300-DPI figures (Figures 1-5, including Figure 2's ACCEPT: T0 box)
     from real `summary_metrics.json`, compiles `main.tex` -> `paper-01-verify-loop-en.pdf`,
     checks 52/52 bibitems + 0 undefined citations/refs + Overfull hbox audit, and auto-downloads.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

WORK_DIR = Path("/content/work/paper01_en_build")
EXPECTED_BIBITEMS = 52
FIG_NAMES = [
    "fig1-veriguard-architecture.png",
    "fig2-five-tier-gate.png",
    "fig3a-ablation-rcr-cpu.png",
    "fig3b-ablation-rcr-gpu.png",
    "fig4-adversarial-gate-efficacy.png",
]


def run_cmd(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    print(f"$ {' '.join(cmd)}")
    res = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if res.returncode != 0 and check:
        print(res.stdout[-3500:])
        print(res.stderr[-3500:], file=sys.stderr)
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}")
    return res


def ensure_texlive() -> None:
    has_pdflatex = shutil.which("pdflatex") is not None
    has_bibtex = shutil.which("bibtex") is not None
    has_pdftotext = shutil.which("pdftotext") is not None
    has_pdffonts = shutil.which("pdffonts") is not None
    if has_pdflatex and has_bibtex and has_pdftotext and has_pdffonts:
        print("TeX Live (pdflatex + bibtex) and poppler-utils already installed.")
        return

    print("Installing minimal TeX Live + poppler-utils on Colab local NVMe...")
    run_cmd(["apt-get", "update", "-qq"])
    run_cmd([
        "apt-get", "install", "-y", "-qq", "--no-install-recommends",
        "texlive-latex-base",
        "texlive-latex-recommended",
        "texlive-latex-extra",
        "texlive-fonts-recommended",
        "texlive-bibtex-extra",
        "texlive-science",
        "poppler-utils",
    ])


def locate_sources(script_dir: Path) -> tuple[Path, Path, Path, Path]:
    candidates = [
        script_dir,
        Path("/content"),
        Path("/content/manuscript_en"),
        Path("/content/work/src_en"),
        Path("/content/work/src_en/manuscript_en"),
    ]
    tex_src = bib_src = plot_src = summary_src = None
    for base in candidates:
        if (base / "main.tex").exists() and (base / "references.bib").exists():
            tex_src = base / "main.tex"
            bib_src = base / "references.bib"
            if (base / "plot_paper01_figures_en.py").exists():
                plot_src = base / "plot_paper01_figures_en.py"
            if (base / "summary_metrics.json").exists():
                summary_src = base / "summary_metrics.json"
            elif (base.parent / "results" / "results" / "summary_metrics.json").exists():
                summary_src = base.parent / "results" / "results" / "summary_metrics.json"
            break

    if not tex_src or not bib_src or not plot_src or not summary_src:
        raise FileNotFoundError(
            "Missing required files (main.tex, references.bib, plot_paper01_figures_en.py, summary_metrics.json)."
        )
    return tex_src, bib_src, plot_src, summary_src


def stage_workspace(tex_src: Path, bib_src: Path, plot_src: Path, summary_src: Path) -> None:
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR)
    (WORK_DIR / "figures").mkdir(parents=True, exist_ok=True)
    shutil.copy2(tex_src, WORK_DIR / "main.tex")
    shutil.copy2(bib_src, WORK_DIR / "references.bib")
    shutil.copy2(plot_src, WORK_DIR / "plot_paper01_figures_en.py")
    shutil.copy2(summary_src, WORK_DIR / "summary_metrics.json")
    print(f"Staged English pdflatex build workspace in {WORK_DIR} (Local NVMe).")


def generate_english_figures() -> None:
    run_cmd(
        [
            sys.executable,
            str(WORK_DIR / "plot_paper01_figures_en.py"),
            "--summary-json",
            str(WORK_DIR / "summary_metrics.json"),
            "--out-dir",
            str(WORK_DIR / "figures"),
        ],
        cwd=WORK_DIR,
    )
    for name in FIG_NAMES:
        p = WORK_DIR / "figures" / name
        if not p.exists():
            raise FileNotFoundError(f"Expected generated English figure missing: {p}")


def build_overleaf_zip(out_zip: Path) -> None:
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(WORK_DIR / "main.tex", arcname="main.tex")
        zf.write(WORK_DIR / "references.bib", arcname="references.bib")
        for name in FIG_NAMES:
            zf.write(WORK_DIR / "figures" / name, arcname=f"figures/{name}")
    print(f"Created Overleaf-ready English bundle: {out_zip} ({out_zip.stat().st_size / 1024:.1f} KB)")


def compile_english_pdf() -> Path:
    tex_text = (WORK_DIR / "main.tex").read_text(encoding="utf-8")
    included_figs = re.findall(r"\\includegraphics\[[^\]]*\]\{([^}]+)\}", tex_text)
    if included_figs != FIG_NAMES:
        raise RuntimeError(
            f"QA check failed: main.tex figures {included_figs} != expected English figures {FIG_NAMES}"
        )

    pdflatex = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
    run_cmd(pdflatex, cwd=WORK_DIR)
    run_cmd(["bibtex", "main"], cwd=WORK_DIR)
    run_cmd(pdflatex, cwd=WORK_DIR)
    run_cmd(pdflatex, cwd=WORK_DIR)

    log_text = (WORK_DIR / "main.log").read_text(encoding="utf-8", errors="replace")
    undef_cites = re.findall(r"Citation `([^']+)' on page \d+ undefined", log_text)
    undef_refs = re.findall(r"Reference `([^']+)' on page \d+ undefined", log_text)
    overfull = re.findall(r"Overfull \\hbox \(([0-9.]+)pt too wide\).*", log_text)
    bad_overfull = [float(x) for x in overfull if float(x) > 10.0]
    bbl_text = (WORK_DIR / "main.bbl").read_text(encoding="utf-8", errors="replace")
    bibitem_count = len(re.findall(r"\\bibitem\[", bbl_text))

    print(f"Compiled English PDF: {WORK_DIR / 'main.pdf'}")
    print(f"Verified BibTeX entries rendered: {bibitem_count}/{EXPECTED_BIBITEMS}")
    print(f"Overfull hbox > 10pt count: {len(bad_overfull)} {bad_overfull}")
    if undef_cites or undef_refs or bibitem_count != EXPECTED_BIBITEMS:
        raise RuntimeError(
            f"QA check failed: undef_cites={undef_cites}, undef_refs={undef_refs}, "
            f"bibitems={bibitem_count}/{EXPECTED_BIBITEMS}"
        )

    out_pdf = WORK_DIR / "paper-01-verify-loop-en.pdf"
    shutil.copy2(WORK_DIR / "main.pdf", out_pdf)

    fonts_res = run_cmd(["pdffonts", str(out_pdf)], cwd=WORK_DIR)
    print(fonts_res.stdout)

    txt_res = run_cmd(["pdftotext", str(out_pdf), "-"], cwd=WORK_DIR)
    for token in ("VeriGuard-Repair", "0009-0005-2881-8458", "SecCore30", "100.0%"):
        if token not in txt_res.stdout:
            raise RuntimeError(f"QA check failed: expected token '{token}' missing from PDF text.")
    if "\ufffd" in txt_res.stdout or "□" in txt_res.stdout:
        raise RuntimeError("QA check failed: replacement character or missing-glyph box detected in PDF text.")
    print("Verified English PDF text extraction and fonts (0 undefined citations/refs, 52/52 bibitems OK).")

    return out_pdf


def auto_download_if_colab(file_path: Path) -> None:
    """Auto-download artifact when executed inside an active IPython/Colab kernel (`%run`)."""
    try:
        from IPython import get_ipython  # type: ignore
        ip = get_ipython()
        if ip is not None and getattr(ip, "kernel", None) is not None:
            from google.colab import files  # type: ignore
            print(f"[Auto-Download] Triggering browser download for {file_path.name}...")
            files.download(str(file_path))
            return
    except Exception as exc:
        print(f"[Auto-Download] Skipped ({exc}); please download manually from Files sidebar.")


def main() -> None:
    ensure_texlive()
    tex_src, bib_src, plot_src, summary_src = locate_sources(Path(__file__).resolve().parent)
    stage_workspace(tex_src, bib_src, plot_src, summary_src)
    generate_english_figures()
    out_zip = WORK_DIR / "paper01-en-overleaf-bundle.zip"
    build_overleaf_zip(out_zip)
    out_pdf = compile_english_pdf()
    print(
        f"\nSUCCESS!\n"
        f"- English PDF: {out_pdf}\n"
        f"- Overleaf + Updated Figures ZIP: {out_zip}\n"
        f"Download from Colab left Files sidebar (/content/work/paper01_en_build/)."
    )
    auto_download_if_colab(out_pdf)
    auto_download_if_colab(out_zip)


if __name__ == "__main__":
    main()
