# ความคืบหน้า: Agent Office 3D (Modern Isometric AI Studio)

เป้าหมาย: เปลี่ยนออฟฟิศ pixel เป็นฉาก 3D isometric แบบโมเดลสถาปัตย์ (Three.js + GLB จาก Blender) และออกแบบ dashboard ใหม่ โดยฟังก์ชันเดิมต้องใช้ได้ครบ
ข้อกำหนดทั้งหมดอยู่ที่ [asset-spec.md](asset-spec.md) · กฎ repo อยู่ที่ [AGENTS.md](../AGENTS.md)
บทบาท: Claude Code เป็นหัวหน้างาน (วางแผน ตรวจ ประกอบฉาก) · Codex ผลิต asset ด้วย Blender Python ผ่าน workflow `orchestrate`

## ตั้งเครื่องใหม่ (ทำครั้งเดียว)

```powershell
winget install --id BlenderFoundation.Blender --exact   # ต้องได้ 5.3 ที่ C:\Program Files\Blender Foundation\Blender 5.3\
npm i -g @openai/codex                                  # แล้ว login ด้วย codex
node --version                                          # 18 ขึ้นไป
```
ตรวจว่า helper ใช้ได้: ให้ session แรกสร้างโต๊ะตัวอย่างด้วย `tools/blender/ao_common.py` (ดูตัวอย่างในหัวข้อ S1)

## การตัดสินใจที่ผู้ใช้ยืนยันแล้ว
- ผลิต asset ด้วย Blender (ไม่ใช้วิธี procedural ล้วน) · ตัวละครเป็นสไตล์ voxel ตามภาพ reference
- เพิ่มโฟลเดอร์ `assets/` และให้ server เสิร์ฟที่ `/assets/*` · โหลด Three.js จาก CDN ผ่าน importmap ห้ามใช้ npm และไม่มี build
- ภาพ reference: ตึกตัดขวางสีขาว/คอนกรีต/ไม้โอ๊ค/กระจก/ต้นไม้ · โต๊ะไม้ขาเหล็กดำ เก้าอี้หนังสีแทน · วัสดุ PBR · ตัวละคร voxel หัวโต (ไฟล์ภาพยังไม่อยู่ใน repo ถ้ามี ให้วางที่ `assets/_reference/target.png`)

## Session (ทำตามลำดับ · S2–S6 รันพร้อมกันได้ เพราะไฟล์ไม่ทับกัน)

| # | งาน | สถานะ |
|---|---|---|
| S1 | ตรวจ repo, spec, helper Blender, route `/assets/*` | เสร็จ |
| S2 | วัสดุ PBR + `materials.json` (Codex) | เสร็จ · 72 webp ใน `assets/textures/` (11.6 MB) + `assets/materials.json` · หัวหน้างานตรวจ: ครบ 32 ชื่อ สี/roughness/metal ตรงข้อ 4, ไฟล์ map มีจริงทุกตัว, ภาพลูกบอลดูออกทุกวัสดุ · ข้อสังเกต: คอนกรีตลายจางมาก, ยังไม่ได้ลองโหลดใน three.js (S7) |
| S3 | โครงสร้างตึก/ห้อง (Codex) | เสร็จ · 17 GLB ใน `assets/env/` · หัวหน้างานตรวจ GLB เอง: ขนาด/งบ/วัสดุ/origin ผ่าน · ข้อสังเกต: slab กับ plinth ไม่มี bevel, ป้าย 2,424 tris (ไม่มีงบในข้อ 5), bbox บันไดสูง 4.447 รวมราว |
| S4 | เฟอร์นิเจอร์และของประกอบ (Codex) | เสร็จ · 22 GLB ใน `assets/furniture/` · หัวหน้างานตรวจ GLB เอง: ขนาด/งบ/วัสดุ/origin ผ่าน, mesh `screen` (M_screen) ครบ 4 ชิ้น, `status` ใน server_rack, เก้าอี้พนักอยู่ +Z · ข้อสังเกต: ภาพ devset วางโต๊ะเยื้องกัน (เฉพาะภาพ ไม่ใช่ asset) |
| S5 | ตัวละคร voxel + rig + animation (Codex) | เสร็จ · `base.glb` + acc 8 ชิ้นใน `assets/characters/` · หัวหน้างานตรวจ GLB เอง: 1,468 tris, สูง 1.7, skin 14 joint, socket 5, animation 10 ชื่อครบ, วัสดุ C_* ครบ 7 · ภาพ 6 บทบาท/ท่า/หน้าออกแบบเอง · ข้อสังเกต: ทรงผมแบบเดียวทุกตัว (ต่างแค่สี), ยังไม่ได้เล่นใน three.js |
| S6 | โครง dashboard ใหม่ (UI รอบฉาก) | เสร็จ (รอผู้ใช้ดูกับ server จริง) |
| S7 | ห้องตัวอย่าง 3D + ต่อสถานะจริง | รอผู้ใช้ตรวจภาพ · module Three.js r170 ท้าย `dashboard.html`: Manager + Dev Studio (8+2 โต๊ะ), มุมพักชั่วคราว, instancing, วัสดุจาก `materials.json`, คุณภาพ Low–Ultra (`ao.quality`), หยุดเมื่อแท็บซ่อน · ตรวจ: `node --check` ทั้งสอง script, เปิดกับ server จริง (โปรเจกต์จริง 18 คน) ไม่มี error, จำลองสถานะ working/waiting/blocked/stale/done, คลิกป้าย → แผงรายละเอียด, สลับคุณภาพ 4 ระดับ, file:// ยังเป็น pixel office + DEMO, จอ 375 · ข้อสังเกต: ป้ายแถวโต๊ะ Dev ซ้อนกันตอนไม่ zoom, ฉากขยับทุกเฟรมเมื่อมีตัวละคร (animation) |
| S8 | ทั้งออฟฟิศตาม concept "Night Studio" (ผู้ใช้เปลี่ยนทิศทาง: ภาพ `assets/_reference/concept-night.webp` เก็บไว้ในเครื่องเท่านั้น, เปลี่ยนทั้งฉากและ UI) | กำลังทำ · แบ่งรอบ ↓ |
| S8a | asset ชุดกลางคืน: วัสดุมืด/emissive 9 ชื่อ + 20 ชิ้นใน `assets/studio/` | เสร็จ (Codex gpt-6.2-sol high · thread `01a250f9-cbec-7451-93fe-40efa51e2d42`) · หัวหน้างานตรวจ GLB เอง: ขนาด/งบผ่านทุกชิ้น (รวม 18,860 tris), origin ถูก, ภาพ `studio-vignette.png` ใกล้ concept มาก · ข้อสังเกต: `pendant_ring` origin อยู่ด้านบน (ตั้งใจ, แขวน) |
| S8b | โครง UI ตาม concept (เมนูซ้าย, การ์ดตัวเลข 4 ใบ, 3 แผงล่าง, drawer รายละเอียด) | เสร็จ (Antigravity app · Gemini 4 Neon High) · หัวหน้างานตรวจ: `node --check` สองสคริปต์ผ่าน, hook ของฉาก 3D ครบ, 1440×900 ตรงโครง concept, คลิก roster → drawer ขวา, จอ 375 เมนูเป็นแท็บ การ์ด 2×2, console ไม่มี error |
| S8c | ฉาก 3D runtime: ผัง 9 โซน, โต๊ะประจำตัว, ป้ายการ์ด, การเดินตาม waypoint | ร่างใช้งานได้ (Antigravity) · ระบบที่นั่ง/เดิน/ป้ายใช้ต่อ แต่หน้าตาห่าง concept มาก (ห้องโล่ง แถวโต๊ะ แสงเรียบ) → ผู้ใช้เลือกแนวทาง bake แสงใน Blender |
| S8d | จัดห้องใหม่ใน Blender (14 โต๊ะ คู่/เดี่ยวผสมล้อ concept) + แสงกลางคืน + ภาพนิ่ง `office-still/hero.png` + `assets/office/layout.json` | เสร็จ · ผู้ใช้อนุมัติรอบ 4 · รอบ 4: คงโทน/แสง/พื้นของรอบ 3 (ความสว่างพื้นต่าง 0.08/255), เพิ่มหน้าต่างช่วงบนพร้อมมู่ลี่ 2 ช่อง ระแนงขนาบโลโก้ ชั้นลอย ไฟผนัง และ uplight + halo ที่โลโก้ · layout เพิ่มแค่ 17 รายการผนัง (14 โต๊ะ, 36 จุดนั่ง-ยืน, 103 waypoint) · ภาพเทียบ `office-r3-vs-r4.png` · ไฟล์รอบ 3 สำรองที่ `r3-approved-candidate/` · ผู้ใช้ชอบโทนรอบ 3 มากกว่าแบบมืดตาม concept · รอบ 3 เสร็จ: ทำครบ 11 ข้อ อุ่นขึ้น พื้นไม้ผืนเดียว โลโก้ "AI Agent Studio" โคม 11 ดวง โซนเกมมีโคมพูล ปาเป้า บีนแบ็ก แต่สว่างทั่วห้องจนหายความเป็นกลางคืน (ภาพเก็บที่ `compare-r3.png`, `still-r3.png`) · รอบ 2 เสร็จ: ห้องขยายเป็น 23×12 ม. เพิ่มบาร์ พูล ปิงปอง + ภาพ `office-recreation.png`, layout 14 โต๊ะ / 34 จุดนั่ง-ยืน / 104 waypoint / 270k tris (resume ต้องส่ง `-c sandbox_mode="workspace-write"` ไม่งั้นเขียนไฟล์ไม่ได้) · Codex เสร็จ (thread `01a2512a-a1fd-7a12-b53f-13ab884f12b4`) · ห้อง 16×12 ม., 14 โต๊ะ, 25 จุดนั่ง/ยืน, 81 waypoint, ฉาก 203k tris, render OptiX ~9 วิ/ภาพ · หัวหน้างานดูภาพแล้ว: มู้ดใกล้ concept, สเกลตัวละครโอเค |
| S8e | bake แสงลง texture → `assets/office/office_baked.glb` + runtime ใช้ห้อง bake + bloom/vignette + จูนแสงตัวละคร | เสร็จ (รอผู้ใช้ดูภาพ) · T1 bake: เริ่มโดย Codex (โควตาหมด 98%) ต่อจบโดย Claude subagent · GLB high 13.3 MB / low 11.5 MB, 268k tris, พื้น 164 px/ม., SCREEN 30 / GLASS 33 / LED 3, พิกัดตรง layout, ภาพนิ่ง office.py ยังเหมือนรอบ 4 ทุก pixel · ผนังใน bake มืดกว่าภาพนิ่ง ~40% · T2 runtime: Antigravity + หัวหน้างานแก้ 3 จุดหลังทดสอบจริง (GLB ไม่มี normal ทำให้วัสดุที่มีแสงเป็น NaN แล้ว bloom ลามจนจอดำ → คำนวณ normal ให้ชิ้นที่ไม่ใช่ BAKED_, vignette ไล่เข้าเทา → ไล่เข้าดำ, กรอบกล้องไม่รวมยอดผนัง 6.5 ม.) + เพิ่มแสงตัวละคร · ผู้ใช้ขอแก้ผนัง/ตู้ server: ยกความสว่างผนัง (gain linear BAKED_walls 2.1, BAKED_upper 1.7), แผงไฟ LED เรืองหน้าตู้ server 3 ตู้ (canvas texture, กระพริบช้า), LED กัน z-fight · ตรวจ: `node --check` ผ่าน, hook ครบ, High/Low แสดงห้อง bake, console ไม่มี error, ภาพ 1440 `.tmp/dispatch/S8e-runtime/s8e-browser-1440.png` |
| S8f | UI แบบ A "ฉากเต็มจอ + dock" (ผู้ใช้เลือกจาก `docs/mockups/dashboard-s8.html`) | เสร็จ (Antigravity · Gemini 4 Neon High ผ่าน agentapi · conversation `f9c865af-d17a-49cf-804c-9558afce768d`) · หัวหน้างานตรวจ: `node --check` สองสคริปต์ผ่าน, hook ของฉาก 3D ครบ (`aoSelect`/`aoRerender`/`ao3d.sync`/`focus`/`#scene3d`/`#q3d`), 1440×900 ฉากเต็มจอ + header กระจก + การ์ดทีมลอย + dock ล่างกางได้, ปุ่ม H ซ่อน UI ทั้งหมด, จอ 375 ไม่ล้นแนวนอนและเมนูย้ายลงล่าง, console ไม่มี error |
| PWA | ติดตั้งเป็นแอปหน้าต่างแยก + server รันเองตอนเข้า Windows | เสร็จ (Claude Code) · `assets/app/manifest.json` + ไอคอน svg/png, ลิงก์ใน `dashboard.html`, `start-silent.vbs` + `autostart-on/off.cmd` · ตรวจ: manifest และไอคอนทั้ง 4 ตอบ 200, console ไม่มี error, เปิด autostart แล้ว shortcut ชี้ `wscript.exe "…\start-silent.vbs"` · ยังไม่ได้ทดสอบเปิดเครื่องใหม่จริง |
| P1 | ย้ายเครื่องง่าย: ฝัง Three.js + ฟอนต์ใน `assets/vendor/` (server สลับลิงก์ CDN เป็นไฟล์ในเครื่อง), ค่าตั้ง `~/.agent-office/config.json`, `install.ps1` / `install.sh` คำสั่งเดียว (ติดตั้งจาก GitHub, รันเองตอนเปิดเครื่อง, เปิดแอป) | เสร็จ (Claude Code) · vendor 77 ไฟล์ 2.0 MB · ตรวจ: หน้าเว็บจาก server ไม่มีลิงก์ CDN เหลือ, browser ไม่ขอ cdn.jsdelivr เลย, ฉาก 3D ขึ้น · `install.ps1` ติดตั้ง/อัปเดตผ่าน `iex` (หยุด server เก่าแล้วเปิดใหม่)/ถอน ในโฟลเดอร์ scratch ผ่าน, shortcut Startup ของเครื่องนี้ไม่ถูกแตะ · `install.sh` ผ่าน `sh -n` และลองใน Git Bash (ติดตั้ง, wrapper `ao`, server ตอบ, ถอน) · ยังไม่ได้ลองดาวน์โหลดจาก GitHub จริง และยังไม่ได้ลอง launchd/systemd บน Mac/Linux |
| P2 | ดูได้หลายเครื่องมือ: อ่าน session ของ Codex โดยตรง (`~/.codex/sessions`) + ช่องรายงานกลาง `~/.agent-office/runs/*.jsonl` และคำสั่ง `ao run -- <cmd>` / `ao report` ให้เครื่องมืออื่น (OpenCode, Cursor, Cline, OpenBot ฯลฯ) โผล่ในออฟฟิศ | เสร็จ (Claude Code) · ตรวจกับ log จริง: `codex exec` 7 session ของ repo นี้จับคู่กับ quest dispatch เดิมด้วย thread id ครบ เหลือ 1 ตัวที่ไม่มีคู่ขึ้นเป็น `cx:` (STALE? ถูก เพราะถูกหยุดกลางทาง), session แอป desktop ที่ import มาจาก Claude ถูกซ่อน, โควตา Codex 5 ชม. 99% / สัปดาห์ 51% ตรงกับ log · `ao`: RUNNING → DONE/FAILED ตาม exit code, heartbeat ขยับ mtime, pid ตาย → STOPPED, lead จาก `--lead`, ค่าหลัง `--api-key` ไม่ถูกเก็บ · หน้าเว็บ: กลุ่มหัวหน้างานขึ้น "Claude Code · Cursor", Cursor นั่งโต๊ะทอง, แผง Codex แสดงโควตา, console ไม่มี error ใหม่ · Antigravity ไม่บันทึกโฟลเดอร์งานใน transcript จึงยังไม่อ่านตรง (ใช้ `ao` แทน) |
| P3 | เตรียมเปิด repo เป็น public: เปลี่ยนชื่องานจริงใน DEMO, docs, mockup และคอมเมนต์เป็นโปรเจกต์สมมุติ `demo-shop` · ถ่ายภาพ mockup ใหม่ · ภาพ concept เก็บในเครื่อง (`.gitignore`) | เสร็จ (Claude Code) · ตรวจ: `git grep` ไม่เหลือชื่องานจริง/อีเมล/path ส่วนตัว, `node --check` ผ่าน, เปิด DEMO แบบไฟล์ไม่มี console error · รวบ history เหลือ commit เดียวแล้ว (อีเมล commit เป็น noreply ของ GitHub) · repo เป็น public แล้ว · ลิงก์ติดตั้งตอบ 200 และติดตั้งจาก GitHub จริงลงโฟลเดอร์ทดสอบผ่าน (ฉาก 3D โหลดจากสำเนาในเครื่อง ไม่เรียก CDN) |
| P2 | ไอคอน Agent Office บนเดสก์ท็อป (`open.ps1` + `assets/app/icon.ico`): กดแล้วเปิด/รีสตาร์ต server แล้วเปิดหน้าต่าง `--app` · ตัวติดตั้งสร้าง/ลบให้ · clone ใช้ `open.ps1 -Shortcut` | เสร็จ (Claude Code) · ตรวจ: พอร์ตทดสอบ 4399 เริ่ม server, กดซ้ำใช้ตัวเดิม, แก้ config.json แล้วรีสตาร์ต · install.ps1 `-Source` ใน scratch สร้างไอคอนชี้ app และ `-Uninstall` ลบไอคอน · ไอคอนของเครื่องนี้ชี้ clone แล้ว กดจริงแทนที่ server ตัวติดตั้งบน 4317 ได้ · ยังไม่ได้ลองบนเครื่องที่ GPO บังคับ ExecutionPolicy |
| P3 | ลูกทีม `claude -p` ที่หัวหน้ารันผ่านสคริปต์ครอบ (เช่น `run-task-cmt.sh gw CMT-gw`) และรันใน repo อื่น: แสดงเป็นคนละคนในออฟฟิศของหัวหน้า ชื่อตามงาน · ไม่ขึ้นเป็นหัวหน้าใน repo ปลายทาง และไม่ดึงโหมดอัตโนมัติไป repo นั้น | เสร็จ (Claude Code) · ตรวจ: `--once` กับ log จริงของ KG จับคู่ CMT-svc/gw/web1 ถูก repo (ด้วยชื่องานใน prompt แม้เริ่มห่างกันไม่ถึง 2 วิ), รอบ resume ของ CMT-gw จับด้วย session id, CMT-web2 ที่กำลังรันได้บอลลูน · repo ปลายทาง 3 ตัวไม่มีหัวหน้าปลอม · อัตโนมัติเลือก sb-web-kindergarten · server: `claudeSessions`, `taskNames`, `workerRuns`, `sessionQuest` |
| P3 | บอลลูนคำพูดบนหัวตัวละคร: บอกว่ากำลังทำอะไร (กำลังหาสาเหตุ / แก้บั๊ก / แจกงาน / รันเทสต์ …) + ขั้นตอนจากแผนของ agent · รูปบอลลูนตามสถานะ (พูด / เมฆความคิด / ! รอคุณ / ระเบิด = ติด / เสร็จ) | เสร็จ (Claude Code) · ตรวจ: คำ tool → ประโยค 24 กรณี (เช่น Read ตอนแก้บั๊ก = "กำลังหาสาเหตุ", Agent ของ plugin = "กำลังแจกงานให้ code-locator"), `--once` กับ log จริงได้ `doing` + `step` จาก update_plan, browser-tester จำลอง 7 สถานะ: รูปบอลลูนถูก, ไม่กระพริบ, ไม่มีป้ายทับกันทั้งมุมปกติ/เลือก/ซูมออก, console ไม่มี error · ข้อสังเกต: มุมปกติเป็นโหมดย่อ บรรทัดชื่อไฟล์ในบอลลูนจะเห็นเมื่อเลือกหรือซูมเข้า · server: `activityOf`, `trackPlan`, ฟิลด์ `doing`/`step` ทุกคน · หน้าเว็บ: `bubbleOf`, CSS `.say`, กันป้ายซ้อนรวมความสูงบอลลูน, แผงรายละเอียดแถว "กำลังทำ"/"ขั้นตอนตอนนี้", DEMO |
| S9 | QA, performance, เก็บกวาด, อัปเดตเอกสาร | รอ S8 |

เครื่องนี้: Blender 5.3 + codex-cli 0.174.0 (login แล้ว) · smoke test ao_common ผ่านอีกรอบ (โต๊ะ 540 tris, bbox [1.6, 0.75, 0.8])

**S1 เสร็จ** · `server.js` เพิ่ม `GET /assets/*` (whitelist นามสกุล, กัน path traversal) · `AGENTS.md` แก้กฎ dependency · `docs/asset-spec.md` · `tools/blender/ao_common.py` ทดสอบแล้ว: สร้างโต๊ะ 324 tris, bbox [1.6, 0.75, 0.8], export GLB และ render preview iso ได้ถูกต้อง

### กติกาของ S2–S5 (ส่งให้ Codex ทุกฉบับ)
- brief เขียนไว้ที่ `.tmp/dispatch/<task>/brief.md` (dashboard จะแสดงเป็น quest) รันตาม `orchestrate` ข้อ 4 · model `gpt-6.2-sol`
- ไฟล์ที่ Codex เขียนได้: `tools/blender/<batch>.py` และ `assets/<โฟลเดอร์ของ batch>/` เท่านั้น ห้ามแก้ `ao_common.py` (ถ้าต้องการเพิ่มความสามารถ ให้เขียนในสคริปต์ของตัวเองแล้วรายงานกลับ)
- คำสั่งตรวจที่อนุญาต: รัน Blender headless ด้วยสคริปต์ของ batch ตัวเอง · ห้ามใช้ git ที่เปลี่ยนสถานะ ห้าม npm install ห้าม network ห้ามเปิด server
- ส่งมอบ: GLB/texture + `assets/<batch>/manifest.json` + ภาพ `assets/_preview/<batch>-*.png` (ภาพรวมทุกชิ้นวางเรียง และภาพเดี่ยวชิ้นสำคัญ)
- หัวหน้างานตรวจ: ภาพ preview เทียบกับ reference, ขนาดตามข้อ 3, งบ polygon ตามข้อ 5, ชื่อวัสดุตามข้อ 4 ถ้าไม่ผ่านให้ส่งกลับด้วย `codex exec resume <thread_id>`

**S2 วัสดุ** · effort `medium` · ไฟล์ `tools/blender/materials.py`, `assets/textures/`, `assets/materials.json`
- bake texture แบบ procedural ใน Blender (noise/wave/voronoi → bake) สำหรับ `M_oak, M_walnut, M_concrete, M_concrete_dark, M_plaster, M_tile, M_marble_black, M_leather_tan, M_fabric_grey, M_fabric_sage, M_metal_black, M_aluminum` ให้ได้ albedo/normal/roughness ที่ต่อกันไร้รอยต่อ (seamless) 1k + 512 webp
- `materials.json`: `{ "<name>": { color, roughness, metalness, opacity?, emissive?, tile: <ม. ต่อ 1 รอบ texture>, maps: { albedo, normal, rough } } }` ครบทุกชื่อในข้อ 4
- เสร็จเมื่อ: ภาพ preview เป็นลูกบอลวัสดุวางเรียง (คล้ายแผง PBR ใน reference) ดูออกว่าเป็นไม้/คอนกรีต/หนัง/ผ้า และรวมไฟล์ texture ไม่เกิน 12 MB

**S3 โครงสร้าง** · effort `medium` · ไฟล์ `tools/blender/env.py`, `assets/env/`
- โมดูล 1 ม.: พื้น slab (ขอบหนา 0.3 แบบโมเดลตัดขวาง), ผนังทึบ, ผนังหน้าต่างสูงเต็มชั้น (กรอบเหล็กดำ), ผนังกระจก + ประตูกระจก, ราวกระจกชั้นลอย, บันไดไม้ (16–18 × 1–6 ตามข้อ 9), โครงชั้นลอย + เสา, ฝ้า/รางไฟ LED แบบเส้น, โคมแขวน, ฐานคอนกรีตของตึก, ป้าย "AGENT OFFICE" แบบตัวอักษรนูน, ฉากหลังเมือง (ตึกแบบ low-poly โทนจาง ทำเป็น 1 GLB)
- เสร็จเมื่อ: preview ห้องตัวอย่าง 6×5 ม. ที่ประกอบจากโมดูล ต่อกันพอดีบนกริด 1 ม. ไม่มีช่องโหว่

**S4 เฟอร์นิเจอร์** · effort `medium` · ไฟล์ `tools/blender/furniture.py`, `assets/furniture/`
- desk_dev, desk_exec, chair_office (ขาแฉก 5 ล้อ เบาะหนัง), monitor_27, monitor_vertical, laptop, keyboard, mug, desk_lamp, meeting_table_8, sofa_3, lounge_chair, coffee_table, bookshelf (มีหนังสือ), cabinet_low, server_rack (มีช่องไฟ `M_status`), planter_long (กระถางยาวคั่นโต๊ะ มีพุ่มไม้), plant_floor_large, plant_small, wall_display (จอใหญ่ติดผนัง), coffee_counter, floor_lamp
- หน้าจอทุกชิ้นใช้ `M_screen` UV 0–1 แยกเป็น mesh ชื่อ `screen` เพื่อให้ runtime ใส่ภาพได้
- เสร็จเมื่อ: preview ชุดโต๊ะ dev 2 ตัว + planter ดูใกล้ภาพ reference (ไม้ + ขาเหล็กดำ + เบาะหนังแทน) และทุกชิ้นอยู่ในงบ polygon

**S5 ตัวละคร** · effort `high` · ไฟล์ `tools/blender/characters.py`, `assets/characters/`
- `base.glb` ตามข้อ 7 (armature, rigid parts, 10 animation) + accessory: lanyard, headset, visor, glasses, glasses_round, clipboard, book, laptop
- เสร็จเมื่อ: preview แสดงตัวละคร 6 บทบาท (ระบายสีตามตารางข้อ 7) ในท่า idle, sit_type, walk และ celebrate · เปิดใน three.js editor แล้ว animation เล่นได้ทุกตัว · หน้าตาเป็นแบบที่ออกแบบเอง

**S6 เสร็จ** · ผู้ใช้เลือกแบบ A + เสริม 4 ข้อ ([spec](mockups/dashboard-s6.spec.md), [mock](mockups/dashboard-s6.html)) · ตรวจ: `node --check` ผ่าน, ส่วน PIXEL OFFICE ไม่เปลี่ยน (diff กับ HEAD), DEMO ที่ 1440/390 ไม่มี console error, คลิกงาน/คน, J/K/Esc, กรองรายชื่อ, ไปที่ตัวละคร ทำงาน · ยังไม่ได้ดูกับ LIVE

**S6 โครง dashboard ใหม่ (ข้อกำหนดเดิม)** (หัวหน้างานทำ หรือส่ง `implementer`) · ไฟล์ `dashboard.html` เฉพาะส่วน HTML/CSS/panel ห้ามแตะส่วน PIXEL OFFICE
- palette: bg #111318, surface #1C2028, elevated #252A33, text #F4F4F5 / #9CA3AF, accent #A78BFA, success #34D399, warning #FBBF24, error #F87171 · ฟอนต์ Geist + IBM Plex Sans Thai จาก cdn.jsdelivr.net (fontsource)
- ฉากกินพื้นที่หลัก · roster / quests / detail / lanes / activity / tokens เป็น panel ที่พับได้หรือเป็น drawer · ฟังก์ชันเดิมต้องครบ (เลือกโปรเจกต์, DEMO fallback, คัดลอกคำสั่ง resume, error)
- ทำก่อน: skill `ui-proposal` (mock 2–3 แบบให้ผู้ใช้เลือก) และใช้ `ux-principles`

**S7 ห้องตัวอย่าง 3D** · Three.js (importmap, เวอร์ชันที่ pin ไว้), `GLTFLoader`, สลับวัสดุตาม `materials.json`, ใช้ instancing กับของซ้ำ · ทำโซน Dev Studio + Manager · ตัวละครจากข้อมูลจริง · ตั้งค่าคุณภาพ Low/Medium/High/Ultra · หยุด render เมื่อแท็บถูกซ่อน และ render เฉพาะตอนที่มีการเปลี่ยนแปลง · ผู้ใช้ต้องตรวจภาพผ่านก่อนเริ่ม S8
**S8 ทั้งออฟฟิศ** · `assets/layout.json` ครบ 9 โซน · waypoint + การเดิน · state machine ของ animation ตามตารางสถานะด้านล่าง · ป้ายชื่อ, bubble, คลิกเลือก, กล้อง zoom/pan/หมุนในช่วงที่กำหนด · Server room แสดง tokens/cost/งานที่รัน/LIMIT
**S9 QA** · `qa-round` · วัด CPU/GPU ตอนเปิดทิ้งไว้ · ทดสอบทุกสถานะด้วย DEMO + ข้อมูลจริง · ลบ asset ที่ไม่ได้ใช้ · อัปเดต AGENTS.md/README

### จับคู่สถานะจริงกับฉาก (ห้ามแต่งกิจกรรมที่ไม่มีในข้อมูล)
`working` นั่งพิมพ์ในโซนตามบทบาท (lead→Manager · Codex/agy→Dev · subagent ที่ readOnly และชื่อมี review/safety→QA · ชื่อมี scout/locator/sifter/research→Research · ที่เหลือ→Dev) · event "แจกงานเบื้องหลัง" → แสดงการส่งงานจากหัวหน้าไปหา worker · `waiting`/`blocked`/`stale` อยู่ที่โต๊ะ มีไฟสถานะเหลือง/แดง/ส้ม · `done` ฉลองแล้วเดินไป Lounge · `idle`/`queued` อยู่ Lounge · `offline` ไม่แสดง · เกจโควตายังไม่มีแหล่งข้อมูล ห้ามแสดงตัวเลขสมมุติ

## Hell Mode (ธีมที่สอง)

แผนเต็ม: [hell-mode.md](hell-mode.md) · reference: `assets/_reference/hell-mode.webp` (ไม่เข้า git)

| # | งาน | สถานะ |
|---|---|---|
| H0 | Audit, floor plan, asset manifest, แบ่ง batch Codex, brief ภาพ ChatGPT | เสร็จ · `docs/hell-mode.md` |
| H1 | ต้นแบบยืนยันแนวภาพ (ยมบาล, พนักงาน, โต๊ะหิน, กรง, ลาวา) | เสร็จ · ผู้ใช้ยืนยันแนวภาพแล้ว · `docs/mockups/hell-prototype.html` เปิดผ่าน `.claude/launch.json` `hell-proto` · ไม่มี console error · ปิดเอฟเฟกต์แล้วยังอ่านออกว่าเป็นนรก · รอผู้ใช้ยืนยันแนวภาพ |
| H2 | Codex Batch E วัสดุ | เสร็จ · Codex gpt-6.2-sol medium (thread `01a2558c-b342-78c0-8510-bd53648d2009`, แก้ 1 รอบ: รอยแตกเป็นวง, กระดาษเป็นกรอบ) · 11 วัสดุใน `assets/hell/materials.json` + 62 webp 2.5 MB · `tools/blender/hell_palette.py` ให้ A–D ใช้ · ตรวจ: ไฟล์อยู่ในขอบเขต, สีเฉลี่ย albedo ตรงตาราง (วัดใน Blender), ภาพ preview · ยังไม่ได้ลองใน Three.js |
| H3 | Codex Batch A–D (ขนานกัน) | เสร็จ · GLB ครบ (env 19, furniture 12, props 16, characters 14) ในงบ tris · โหลดใน Three.js แล้ว · จอ `desk_yama` หันเข้ายมบาลถูกต้อง (ตรวจจาก geometry) · ป้ายกรงที่ติดบานประตู runtime ย้ายไปแขวนเหนือประตูและหันเข้ากล้องแทน (ไม่ต้องแก้ GLB) |
| H4 | ประกอบห้อง + bake (`hell_office.py`) | ยังไม่เริ่ม · ตอนนี้ runtime ประกอบจาก GLB แบบ modular (ไม่ bake) ใช้งานได้แล้ว · bake ทำทีหลังเพื่อลด draw call |
| H5 | Runtime: สลับธีม, ที่ยืนตามสถานะ, LAVA/FLAME/RUNE, perf | เสร็จ (แบบ modular) · ตัวเลือก "ธีม" (`ao.theme`) · ห้องอยู่ใต้ `world` สลับไปกลับได้ ไม่มี texture/geometry รั่ว · ผังห้องสร้างตอนรันจาก `hellLayout(n)` ใน dashboard.html (ไม่มี layout.json แล้ว): ห้องละทีม 1–4 ห้อง (2×2) แต่ละห้องมีบัลลังก์ยมบาล แถวรอ โต๊ะหันหน้าชนกัน 18 ตัว มุมพัก ขอบพื้นสีประจำทีม + ปีกกลาง (ห้องประชุมกระจก, เซิร์ฟเวอร์, คุก 3–6 กรง, แท่นอัญเชิญ, หม้อต้ม 1–2 ใบ) · ทางเดินจาก grid ของสิ่งกีดขวาง · รอยแตกลาวาสุ่มตามขนาดห้อง · โหมด "ทุกโปรเจกต์" (`?project=all`): หน้าเว็บดึง state ของโปรเจกต์ที่มีความเคลื่อนไหวใน 12 ชม. (สูงสุด 4) มารวมเอง ไม่แก้ server · ทดสอบกับข้อมูลจริง 1 ห้อง (20 คน) และ 4 ห้อง (59 คน) ไม่มี error |

## ออฟฟิศหลายทีม (Modern + นรก ใช้คอนเซปเดียวกัน)

เป้าหมาย: ทั้งสองธีมทำงานเหมือนกัน ต่างกันแค่ผังและของตกแต่ง · เริ่มที่ 1 ห้องทีม แล้วเพิ่มห้องพร้อมอนิเมชัน (นรก: อัญเชิญ · Modern: ทีมมาถึง) เมื่อทีม/โปรเจกต์ใหม่เริ่มงาน · รองรับ 8 ห้องขึ้นไป · 1 งาน = 1 ตัวละคร (codex exec / agy / claude -p แต่ละงานเป็นคนละตัว) · OpenBot เข้ามาทาง `ao report --team` ไปก่อน
ผู้ใช้ยืนยันแล้ว: 1 งาน = 1 ตัว · แยกโค้ดฉาก 3D เป็นหลายไฟล์ · OpenBot ทำทางเชื่อมก่อน · ห้องสูงสุด 8+

| # | งาน | ผู้ทำ | สถานะ |
|---|---|---|---|
| A1 | mock ผัง Modern หลายห้อง + อนิเมชันเพิ่มทีม (`docs/mockups/office-rooms-modern.html`) | agy gemini-4-neon-medium | เสร็จ · หัวหน้างานเปิดดูแล้ว: ห้อง 12×9 ม. 3 pod × 4 ที่, ตารางสูงสุด 4 คอลัมน์, ส่วนกลางด้านหน้า (เซิร์ฟเวอร์/ประชุม/ลิฟต์/รอโควตา/คาเฟ่), ปุ่มเพิ่มทีม/ลูกทีม/สุ่มสถานะทำงาน, ไม่มี error · ผู้ใช้: "พื้น ๆ ไป" จะให้ Codex วาดภาพแนวที่ชอบเอง (prompt จากหัวหน้างาน) แล้วส่งกลับมา |
| A2 | mock ผังนรกหลายห้อง + อนิเมชันอัญเชิญ (`docs/mockups/office-rooms-hell.html`) | agy gemini-4-carbon-high | เสร็จ (agy รอบ 2 · รอบแรก headless อ่านไฟล์ไม่ได้ จึงใส่ข้อมูลครบใน brief) · หมู่เกาะห้อง 14×12 ม. ล้อมลานกลาง 20×18 ม. คั่นคลองลาวา + สะพานโซ่, ขยายถึง 12 ห้อง, อัญเชิญ 4 จังหวะ · หัวหน้างานเปิดดูแล้วไม่มี error · รอผู้ใช้เลือก |
| A3 | server: 1 งาน = 1 ตัว, `ao --team`, `project=all` แบ่งห้องคงที่ | Codex gpt-6.2-sol high | เสร็จ · หัวหน้างานแก้เพิ่ม: งานรอบเก่า (>12 ชม. จากงานล่าสุด) ไม่ได้ที่นั่ง, โหมดอัตโนมัติไม่ตามห้องทีมเสมือน · ตรวจ `--once` โปรเจกต์นี้ (4 ตัวงาน), `team:` 3 คน, `all` 2 ห้อง, `--api-key` ไม่ถูกเก็บ |
| A4 | แยกฉาก 3D ออกจาก dashboard.html เป็น core + ธีม (ไม่เปลี่ยนพฤติกรรม) | Codex gpt-6.2-sol high | เสร็จ · `assets/js/office3d/` core 689 / theme-modern 318 / theme-hell 511 / main 76 บรรทัด, dashboard.html เหลือ 1,063 · สัญญาธีม (JSDoc หัว core.js) · หัวหน้างานตรวจใน browser: Modern baked, นรก, สลับธีม, rebuild เป็น 4 ห้อง (จำลอง 5 ทีม) ไม่มี error · `node tools/vendor.js --check` ผ่าน 77 ไฟล์ |
| B0 | สัญญาเพิ่มห้องโดยไม่สร้างฉากใหม่ (`grow`, `buildInto`, `floorAt`, `roomSlots`, `fillRoomPills` + จุดสีสถานะบนป้ายห้อง) | Claude Code | เสร็จ · ตรวจใน browser: นรก slot 0,2,3 → 4 ห้อง ป้ายตรง slot ไม่มี error |
| B1 | Modern แบบ Atrium (ผู้ใช้เลือกแนว B: ห้อง 9×8 ม. ล่าง 4 + ชั้นลอย 4, ห้องประชุมกระจกกลางโถง, อนิเมชันเพิ่มทีมตาม storyboard) แทนห้อง baked | Codex gpt-6.2-sol high | เสร็จ · อาคาร 46×26 ม. ชั้นลอย 1.8 ม. 17 จุด/ห้อง + 95 จุดกลาง · หัวหน้างานแก้: กล้องมองจากทางเข้า (ตามภาพ B), ห้องว่างกลืนกับพื้นโถง · ตรวจใน browser: 1 → 2 → 8 ห้อง (72 คน) เพิ่มห้องโดยไม่ rebuild ทีมเดินเข้าจากทางเข้า ป้ายห้องถูก slot ไม่มี error |
| B1b | Modern atrium: คืนมู้ดเดิม (พื้นหลังมืด, ผนัง charcoal/ระแนง/หน้าต่างวิวเมือง, โลโก้, ของตกแต่ง, ป้ายโซน, แสงโคมอุ่น + เงา) บนผังเดิม | Codex gpt-6.2-sol high (resume) | เสร็จ · point light Low 0 / Medium 12 / High 14 / Ultra 16 · หัวหน้างานแก้: เส้น LED รอบพื้นห้องสว่างแค่ตอนห้องมาถึงแล้วหรี่ลง · กล้องกลับเป็นมุมเฉียง 45° แบบออฟฟิศเดิม + ผนังกระจก/ระแนงสูงเต็มด้านซ้ายพร้อมวิวเมือง (ด้านใกล้กล้องเปิดโล่ง) · แสงรอบห้องอุ่นขึ้น พื้นเป็นแผ่นไม้ยาวสลับโทนแบบเดิม (shader ตามตำแหน่งในโลก, แผ่น 0.2×1.4 ม. ตามแกน X) ใช้ลาย `M_walnut` ร่วมกับโต๊ะ และปรับสีไม้กับผนัง charcoal ให้ค่ามัธยฐานบนจอตรงภาพห้อง baked เดิม (พื้น ~170,114,78 · ผนัง ~28,21,20) ห้องว่างหรี่ไม่ดำ · ตรวจใน browser 1, 3→4, 8 ห้อง ไม่มี error |
| B1c | ห้องว่างมีเฟอร์นิเจอร์ครบแต่ปิดไฟ · ทีมมาถึง = เปิดไฟแทนเฟอร์นิเจอร์โผล่ | Antigravity gemini-4-neon-high | เสร็จ (ตรวจใน browser: 1 ห้อง → 3 ห้อง ห้องว่างมีโต๊ะ/เก้าอี้/จอ ไม่มี error) · `.tmp/dispatch/office-vacant-furniture/` |
| T1 | เลือกโปรเจกต์ใน dropdown → กล้องบินไปห้องนั้น (คงมุมทุกห้อง) | Codex gpt-6.2-sol high (resume atrium) | เสร็จ · `window.ao3d.focusRoom(slot)` + `roomBounds(slot)` ในสัญญาธีม · ตรวจใน browser: เลือก team:5 / team:2 กล้องบินถึงห้องถูก |
| T3 | `/api/version` + `POST /api/update` (token + Origin) + ตัวติดตั้งเขียน VERSION · ส่วน server | Antigravity gemini-4-neon-high | เสร็จ (ตรวจโค้ด + `node --check` แล้ว ยังไม่ได้ลองยิง endpoint จริง เพราะต้องรีสตาร์ต server) · POST ต้องไม่มี body + header `X-AO-Token` จาก `<meta name="ao-token">` · install เก่าไม่มี VERSION จน update รอบแรก |
| T3b | ปุ่ม "อัปเดต" ในแถบหัว | Antigravity gemini-4-neon-high | เสร็จ (โค้ด) · ปุ่มซ่อนเมื่อ `installed:false` · ยังไม่ได้ลองกับ server ใหม่ (ต้องรีสตาร์ต) |
| T2 | แผงเลือก/ปักหมุดห้อง + เหตุผลที่ห้องถูกเลือก (query pin/hide) | Antigravity gemini-4-neon-high | เสร็จ (UI ตรวจใน browser แล้ว: แผงเปิด, เหตุผลแต่ละห้อง, N/8) · pin/hide ฝั่ง server ยังไม่ได้ลอง (ต้องรีสตาร์ต server) |
| B2 | ผังนรก 8 ห้อง + อัญเชิญ | ยังไม่แจก | รอผู้ใช้ส่งภาพนรกที่เลือก |
| B3 | หน้าเว็บใช้ `project=all` ของ server, แยกทีมในรายการ, DEMO หลายห้อง, ป้ายไม่ทับเมื่อคนเยอะ | Codex gpt-6.2-sol medium | เสร็จ · หัวหน้างานตรวจใน browser: server `project=all` จริง, DEMO 3 ทีม (กลุ่มตามทีม + ป้ายห้อง), จำลอง 60 คน 4 ห้อง ป้ายย่อเหลือ 29 ใบ รอคุณ/ติดยังเต็ม ไม่ทับป้ายห้อง ไม่มี error |
| C | รวม ทดสอบใน browser, QA | Claude Code | รอ B |
