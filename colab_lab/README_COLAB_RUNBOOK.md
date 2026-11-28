# คู่มือปฏิบัติการทดลอง Google Colab งบ $0 (`Paper 1.1 — VeriGuard-Repair`)

> **ผู้วิจัยหลัก:** `นพดล ชัยวิสูตร (Noppadon Chaiwisut)` | `Independent Researcher, Thailand` | `ORCID: 0009-0005-2881-8458`  
> **กฎเหล็ก (`Local-NVMe-First`):** โค้ด แคช (`HF_HOME`, `ELAN_HOME`, `LAKE_CACHE`) และไฟล์ `.jsonl` ทั้งหมดรันบนดิสก์ท้องถิ่น `/content/work/paper01_verify_loop/` 100% (**ห้ามรันบน `/content/drive`** ป้องกัน `OSError: [Errno 107]`)
>
> **เข้าใจ `CPU` vs `T4 GPU` ใน 3 บรรทัด:** การรันบน Google Colab ใช้ **คอมพิวเตอร์บนคลาวด์ของ Google** (ไม่ได้กินแรง Notebook ของเรา): **(1) `CPU`** เก่งงานตรวจตรรกะทีละขั้นอย่าง `Lean 4` จึงใช้รันด่าน `T1–T7` และ `Deterministic Baseline` ได้สบาย, **(2) `GPU`** เก่งคำนวณเมทริกซ์พร้อมกันสำหรับ AI ขนาดใหญ่, และ **(3) `T4 GPU`** คือการ์ดจอเซิร์ฟเวอร์ของ Google (`VRAM 15–16 GB`) ที่ใช้รันโมเดล `4-bit 7B–8B` ใน `Cell 4B` *(ดูคำอธิบายฉบับเต็มได้ใน `docs/02-deep-research-playbook.md`)*

---

## 1. โครงสร้างชุดไฟล์ทดลอง (`papers/paper-01-verify-loop/colab_lab/`)

| ไฟล์ | หน้าที่หลัก |
| :--- | :--- |
| `lean4_gate.py` | ตัวจัดการ `elan` / `Lean 4` ใน `/content/work/` (`timeout=300s` สำหรับโหลดครั้งแรก), ตัวแยกข้อผิดพลาดเชิงโครงสร้าง (`E1`–`E4`), `Deterministic Auto-Solver`, และด่าน `Five-Tier Anti-Reward-Hacking Gate` (`G_AST`..`G_Sem`) |
| `adversarial_corpus.py` | ชุดทดสอบ `Micro-Sample N=5` (`Gate 0`) และชุดทดสอบปรปักษ์จริง `80 เคส` (`40 Exploits T1–T7 + 40 Honest Proofs`) ตามตารางที่ 4.4 |
| `dataset_loader.py` | ตัวโหลดชุดข้อมูล `micro5`, `security_core` (`N=30` Pure Lean 4), `verina` (`HuggingFace`), และ `minif2f` (`GitHub`) ลง `/content/work/` |
| `prover_backends.py` | รองรับ 3 โหมดงบ `$0`: `deterministic` (CPU/GPU), `hf_4bit` (`Goedel-Prover-V2-8B` / `DeepSeek-Prover-V2-7B` NF4 บน T4), และ `hybrid_gemini_escalation` (ฝัง `quota_guard.py`) |
| `run_veriguard_experiment.py` | สคริปต์ควบคุมหลัก บังคับผ่าน `Gate 0 (N=5)` ก่อนปลดล็อก `--mode full`, บันทึก `.jsonl` พร้อม `flush() + fsync()`, คำนวณ `McNemar Exact p-value`, และแพ็ก `RO-Crate 1.1` + `SHA256SUMS.txt` |
| `plot_paper01_figures.py` | สร้างแผนภาพสถาปัตยกรรมและกราฟผลรันจริงความละเอียด `300 DPI` (`PNG`, `SVG`, `PDF`) จาก `summary_metrics.json` เท่านั้น (ปฏิเสธรันหากยังไม่มีไฟล์ผลรันจริง) |
| `colab_paper01_runner.ipynb` | สมุดบันทึก Google Colab พร้อมรันทีละเซลล์ด้วย `%run` |

---

## 2. ลำดับการรัน 2 รอบ (CPU Baseline ➔ T4 GPU 4-Bit Open-Weight)

### รอบที่ 1: ชุดฐาน CPU (`Adversarial T1–T7` + `Deterministic Baseline`) — *ประหยัดโควตา GPU*
1. **บน Windows (PowerShell 5.1):** รันสคริปต์แพ็กไฟล์ (สแกนความลับ `scan_secrets.ps1` อัตโนมัติก่อนบีบอัด):
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\pack_paper01_colab_bundle.ps1
   ```
2. **เปิด Colab (Runtime: CPU):** อัปโหลด `colab_paper01_runner.ipynb` และอัปโหลด `paper01_colab_lab_bundle.zip` วางไว้ที่ `/content/` (แถบ **Files** ด้านซ้าย)
3. **รันตามลำดับ:** `Cell 1` (แตกไฟล์) ➔ `Cell 2` (`Gate 0: N=5`, โหลด Lean 4 ครั้งแรก ~1 นาที) ➔ `Cell 3` (`80-Case T1–T7`) ➔ `Cell 4A` (`security_core N=30 Deterministic`) ➔ `Cell 5` (วาดกราฟ 300 DPI + แพ็ก `.zip`)
4. **ดาวน์โหลดก่อนสลับ Runtime:** เปิดแถบ **Files** ➔ โฟลเดอร์ `work` ➔ จุด 3 จุด (`⋮`) ข้าง `paper01_colab_results.zip` ➔ **Download** เก็บลงเครื่อง (เพราะการสลับ Runtime จะล้าง `/content/work/`)

---

### รอบที่ 2: ชุดโมเดลจริงบน `T4 GPU` (`Goedel-Prover-V2-8B 4-bit NF4`)
1. **สลับ Runtime เป็น GPU:** ในหน้า Colab เดิม กดเมนู **`Runtime` (รันไทม์) ➔ `Change runtime type` (เปลี่ยนประเภท รันไทม์) ➔ เลือก `T4 GPU` ➔ Save**
2. **อัปโหลด Bundle ใหม่เข้า `/content/`:** อัปโหลด `paper01_colab_lab_bundle.zip` ตัวล่าสุดเข้าแถบ **Files** ด้านซ้าย
3. **รันเฉพาะ 4 เซลล์ (ข้าม Cell 3 และ Cell 4A ได้เลย):**
   - **Cell 1:** แตกไฟล์ลง `/content/work/src`
   - **Cell 2:** ติดตั้ง Lean 4 และผ่าน `Gate 0: N=5` (`gate0_n5_receipt.json`)
   - *(ข้าม Cell 3 และ Cell 4A)*
   - **Cell 4B:** ติดตั้ง `bitsandbytes/transformers` + โหลด `Goedel-LM/Goedel-Prover-V2-8B` แบบ `4-bit NF4` + รัน `Gate 0` และ `Ablation A0–A3` บน `security_core` *(ใช้เวลาประมาณ 15–25 นาที หากต้องการขยายไป `VERINA` ต่อ ให้เพิ่ม `--suite verina`)*
     > 💡 **หมายเหตุ (ทำไม `Cell 4B` จึงช้ากว่ารอบ CPU?):** ในรอบ CPU (`Cell 4A`) ใช้กฎ Python สั้นๆ จึงเร็ว (~2–8 วินาที/ข้อ) แต่ `Cell 4B` กำลังรัน **โมเดล AI จริงขนาด `8B` พารามิเตอร์** บน `T4 GPU` โดยเฉพาะด่าน `A0` ที่สั่งสุ่มถึง `K = 4` รอบ/ข้อ (รอบละสูงสุด `768 tokens`) จึงใช้เวลาราว **30–60+ วินาที/ข้อ** เป็นอาการปกติ 100% และเมื่อเข้าสู่ `A1–A3` ที่มี `Auto-Solver` ด่านแรกจะเร็วขึ้นมากครับ *(บันทึกผลลง `.jsonl` ทีละข้อทันที)*
   - **Cell 5:** วาดกราฟ `300 DPI` ชุดใหม่ + แพ็ก `/content/work/paper01_colab_results.zip`
4. **ดาวน์โหลดผล GPU กลับเครื่อง:** เปิดแถบ **Files** ➔ `work` ➔ ดาวน์โหลด `paper01_colab_results.zip` มาส่งให้เอเจนต์รวมผลกับรอบที่ 1 ครับ
