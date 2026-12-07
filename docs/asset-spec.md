# Agent Office 3D — spec กลางของ asset

ทุก asset ของฉาก 3D ต้องตามไฟล์นี้ ถ้าไม่ตรงกับไฟล์นี้ถือว่าไม่ผ่านการตรวจ
ทิศทางภาพ: โมเดลสถาปัตย์ตัดขวางแบบ isometric โทนขาว/คอนกรีต + ไม้โอ๊ค + กระจก + ต้นไม้ แสงนุ่มอุ่น เงาอ่อน (ภาพ reference: `assets/_reference/` ถ้ามี)
ห้าม: neon, cyberpunk, ม่วง/น้ำเงินจัด, ของที่เป็นกล่องเหลี่ยมเปล่าไม่มี bevel, เฟอร์นิเจอร์การ์ตูนเกินจริง

## 1. เครื่องมือและรูปแบบไฟล์

- ผลิตด้วย Blender 5.3 แบบ headless: `"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python <script.py>`
- ทุกสคริปต์ import `tools/blender/ao_common.py` (สเกล, วัสดุ, UV, export, manifest, ภาพ preview) ห้ามเขียนตัวช่วยพวกนี้ซ้ำ
- โมเดล: `.glb` (glTF 2.0 binary) ไม่ฝัง texture ไม่มีกล้อง ไม่มีไฟ
- Texture: `.webp` สองขนาด `<name>_1k.webp` (1024²) และ `<name>_512.webp` (512²) · normal map แบบ OpenGL (+Y)
- สคริปต์ต้องรันซ้ำได้และให้ผลเหมือนเดิม (seed คงที่) เพราะ asset ทั้งหมดต้องสร้างใหม่ได้จากสคริปต์ใน repo

## 2. พิกัดและสเกล

- 1 หน่วย = 1 เมตร · ใน glTF แกน +Y ชี้ขึ้น (Blender Z-up แล้ว exporter แปลงให้เอง `export_yup=True`)
- ด้านหน้าของวัตถุหันไป **+Z ของ glTF** (= −Y ใน Blender) · คนนั่งโต๊ะหันหน้าไป −Z ของ glTF (หันเข้าหาจอ)
- origin = กึ่งกลางฐานของ footprint (y=0 คือพื้น) · ตัวละคร origin อยู่ระหว่างเท้า
- UV แบบ world-scale: 1 UV unit = 1 เมตร (`ao_common.world_uv`) เพื่อให้ลายไม้/คอนกรีตต่อกันขนาดเท่ากันทุกชิ้น · ชิ้นที่ต้องการ UV เฉพาะ (หน้าจอ, ป้าย) ใช้ 0–1
- ขอบที่มองเห็นต้องมี bevel 4–12 มม. 1–3 segment (ให้ดูเป็นโมเดลจิ๋วที่ทำมาดี ไม่ใช่กล่อง)

## 3. ขนาดมาตรฐาน (ม.)

| ชิ้น | ขนาด กว้าง×ลึก×สูง |
|---|---|
| โต๊ะ developer | 1.6×0.8×0.75 |
| โต๊ะผู้บริหาร | 2.2×0.95×0.76 |
| เก้าอี้ (ความสูงเบาะ) | 0.65×0.65×1.1 (เบาะ 0.48) |
| จอ 27" | 0.62 กว้าง, ขอบล่างจอสูงจากโต๊ะ 0.12 |
| โต๊ะประชุม 8 ที่ | 3.2×1.3×0.75 |
| โซฟา 3 ที่ | 2.2×0.9×0.8 (เบาะ 0.45) |
| ตู้ server | 0.6×1.0×2.0 |
| ชั้นหนังสือ | 1.2×0.38×2.0 |
| ความสูงชั้น (พื้นถึงพื้น) | 3.4 · พื้น slab หนา 0.3 |
| ตัวละคร | สูงรวม 1.7 (ขา 0.6 · ลำตัว 0.6 · หัว 0.5) |

## 4. วัสดุ (ชื่อตายตัว)

ทุก mesh ใช้ได้เฉพาะวัสดุในตารางนี้ ชื่อต้องตรงตัว ตอนรันจริง dashboard จะสลับเป็นวัสดุกลางจาก `assets/materials.json` ตามชื่อ (สีใน GLB มีไว้ให้ภาพ preview ถูกต้อง)

| ชื่อ | สีฐาน | roughness | metal | หมายเหตุ |
|---|---|---|---|---|
| `M_oak` | #C8A27A | 0.55 | 0 | ลายไม้โอ๊คอ่อน |
| `M_walnut` | #6B4A33 | 0.5 | 0 | |
| `M_plaster` | #EDEBE6 | 0.9 | 0 | ผนังขาว |
| `M_concrete` | #C9C6C0 | 0.8 | 0 | พื้นขัดมัน/ผนังคอนกรีต |
| `M_concrete_dark` | #8E8B86 | 0.75 | 0 | slab/ขอบตึก |
| `M_tile` | #D9D4CC | 0.6 | 0 | กระเบื้องพื้น |
| `M_metal_black` | #2A2A2C | 0.45 | 1 | ขาโต๊ะ กรอบกระจก |
| `M_aluminum` | #B8BCC2 | 0.35 | 1 | |
| `M_copper` | #B87333 | 0.35 | 1 | โคมไฟ |
| `M_marble_black` | #1F1F22 | 0.25 | 0 | |
| `M_glass` | #DDE8EE α0.18 | 0.05 | 0 | กระจกใส |
| `M_glass_smoked` | #59606A α0.45 | 0.1 | 0 | |
| `M_leather_tan` | #A97C50 | 0.6 | 0 | เบาะเก้าอี้ |
| `M_fabric_grey` | #8C8F86 | 0.95 | 0 | โซฟา |
| `M_fabric_sage` | #7E907A | 0.95 | 0 | |
| `M_rubber` | #1A1A1A | 0.9 | 0 | ล้อ ยาง |
| `M_plastic_white` | #F2F2F0 | 0.4 | 0 | |
| `M_leaf` | #4E7A3A | 0.7 | 0 | ใบไม้ (มีแปรสีด้วย vertex color ได้) |
| `M_leaf_light` | #6E9A4B | 0.7 | 0 | |
| `M_pot` | #B9AFA3 | 0.8 | 0 | กระถางเซรามิก/หิน |
| `M_soil` | #3B2E25 | 1 | 0 | |
| `M_paper` | #F5F1E8 | 0.9 | 0 | หนังสือ เอกสาร |
| `M_screen` | #0E1116 | 0.2 | 0 | หน้าจอ UV 0–1 · runtime ใส่ emissive ตามสถานะ |
| `M_led_warm` | #FFD9A8 | 0.5 | 0 | emissive แถบไฟ (runtime) |
| `M_status` | #34D399 | 0.4 | 0 | ไฟสถานะ (runtime เปลี่ยนสี) |
| ตัวละคร: `C_skin` `C_hair` `C_top` `C_bottom` `C_shoe` `C_accent` `C_eye` | ดูข้อ 7 | 0.8 | 0 | runtime เปลี่ยนสีตามตัวละคร |

## 5. งบ polygon (สามเหลี่ยม)

| ประเภท | สูงสุด |
|---|---|
| ชิ้นโครงสร้าง (ผนัง 1 โมดูล, พื้น, กรอบกระจก) | 400 |
| โต๊ะ / ตู้ / ชั้น | 1,500 |
| เก้าอี้ / โซฟา / ต้นไม้ | 3,000 |
| ของบนโต๊ะ (จอ, คีย์บอร์ด, แก้ว) | 400 |
| ตัวละครพื้นฐาน (ไม่รวม accessory) | 1,500 |
| ฉากทั้งออฟฟิศรวม (ทั้งหมด) | 300,000 ที่ Ultra · ของซ้ำใช้ instancing |

## 6. แสงสำหรับ preview และ runtime

- แสงหลัก (sun) อุ่น ~4500K มาจากซ้ายบนด้านหน้า: ทิศ "ไปหา" origin จากตำแหน่ง (−6, 10, 8) ใน glTF
- ท้องฟ้า/ambient สีกลาง เย็นเล็กน้อย ความเข้มต่ำ · ไม่มี bloom แรง
- กล้อง preview: orthographic, มุม isometric (หมุน 45° รอบแกนตั้ง ก้ม 35.264°) มองจาก +X +Z

## 7. ตัวละคร voxel

- ทรงบล็อก หัวโต (หัว 0.5 ลูกบาศก์) หน่วย voxel 0.05–0.1 ม. หน้าตาทำจาก voxel นูน/บุ๋ม (ตา คิ้ว ปาก) ไม่ใช้ texture รูปหน้า
- ออกแบบเอง ห้ามลอกตัวละคร/สไตล์ของเกมหรือแบรนด์ใด
- โครงเดียวใช้ร่วมทุกตัว: `assets/characters/base.glb` (มี armature) · ความต่างของแต่ละตัว = สีวัสดุ `C_*` + accessory ที่ติด socket
- bone: `root, hips, spine, head, upper_arm.L/R, lower_arm.L/R, hand.L/R, upper_leg.L/R, lower_leg.L/R` · socket (empty/bone): `sock_head_top, sock_face, sock_hand.L, sock_hand.R, sock_back`
- ชิ้นส่วนเป็น rigid (น้ำหนัก 1 ต่อ bone เดียว) ไม่ต้อง smooth skin
- animation (24 fps, loop ยกเว้น `celebrate`): `idle, walk, sit_idle, sit_type, think, read, talk, celebrate, rest, wait` · ท่านั่ง (`sit_*`, `rest`) วาง hips ที่สูง 0.48 ตรงกับเบาะ origin ยังอยู่ที่พื้น · `walk` เดินอยู่กับที่ ความเร็วอ้างอิง 1.2 ม./วิ
- accessory แยกไฟล์ `assets/characters/acc_<name>.glb` origin ตรงกับ socket ที่ติด
- สีตั้งต้นของบทบาท (runtime ใช้ค่านี้):

| ตัวละคร | `C_top` | `C_bottom` | accessory |
|---|---|---|---|
| Claude Code (หัวหน้างาน) | #C96F4E blazer + เสื้อใน #F2EDE4 | #3A3A3C | `acc_lanyard` |
| Codex | #2F4A6D hoodie | #2E3238 | `acc_headset` |
| Antigravity (agy) | #6E8B74 jacket | #3B3F3A | `acc_visor` |
| reviewer subagent | #8A8F98 | #34373C | `acc_glasses`, `acc_clipboard` |
| research subagent | #B49A6A cardigan | #44403A | `acc_glasses_round`, `acc_book` |
| developer subagent / อื่นๆ | เลือกจาก #5E7C8A #9C6B5A #7A8450 #6D6A8C #A0855B ตาม hash ชื่อ | #33363B | `acc_laptop` เมื่อเดิน |

## 8. ชื่อไฟล์และที่เก็บ

```
assets/
  materials.json            # ชื่อวัสดุ → ค่าตามข้อ 4 + path texture + ขนาด tile (ม.)
  textures/<mat>_{albedo,normal,rough}_{1k,512}.webp
  env/<piece>.glb           # โครงสร้าง (snake_case)
  furniture/<piece>.glb
  characters/base.glb, acc_<name>.glb
  fx/                       # sprite/SVG ของป้ายและ effect
  <batch>/manifest.json     # สร้างโดย ao_common.write_manifest
  _preview/<batch>-*.png    # ภาพตรวจงาน ไม่ commit
tools/blender/<batch>.py    # สคริปต์ผลิต 1 ไฟล์ต่อ batch
```

manifest ต่อชิ้น: `file, tris, bbox(ม.), materials[], animations[]` — หัวหน้างานใช้ตรวจขนาดและงบ polygon

## 9. แผนผังออฟฟิศ (ม., พิกัด glTF: x ไปขวา, z เข้าหากล้อง)

ตัวตึก 24×16 ชั้นล่าง + ชั้นลอย ผนังเต็มความสูงเฉพาะด้านหลัง (z=0) และด้านซ้าย (x=0) ด้านหน้าเปิดให้เห็นภายในแบบโมเดลตัดขวาง ตั้งบนฐานคอนกรีตยื่น 0.6

| โซน | x | z | ชั้น | ของหลัก |
|---|---|---|---|---|
| Manager (Claude Code) | 0–7 | 0–5 | ล่าง | ผนังกระจก, โต๊ะผู้บริหาร, จอใหญ่ติดผนัง 2 จอ |
| Meeting | 7–13 | 0–5 | ล่าง | ห้องกระจก, โต๊ะ 8 ที่ |
| Pantry | 13–16 | 0–5 | ล่าง | เคาน์เตอร์กาแฟ (ตกแต่ง) |
| Stairs | 16–18 | 1–6 | ล่าง→ลอย | บันไดไม้ ราวกระจก |
| Server room | 18–24 | 0–6 | ล่าง (ใต้ชั้นลอย) | ตู้ server 6 ตู้, ผนังกระจกสีควัน |
| Research | 16–24 | 0–6 | ลอย (y=3.4) | ชั้นหนังสือ, โต๊ะ 4 ตัว, ราวกระจก |
| Dev Studio (Codex, agy, dev) | 0–12 | 6–16 | ล่าง | โต๊ะ 2 แถว × 4, กระถางยาวคั่นแถว |
| Review & QA | 12–18 | 7–16 | ล่าง | โต๊ะ 4 ตัว, จอแนวตั้ง |
| Lounge | 18–24 | 7–16 | ล่าง | โซฟา 2 ตัว, เก้าอี้นั่งเล่น, โต๊ะกลาง, โคมไฟ, ต้นไม้ใหญ่ |

ตำแหน่งจริงของเฟอร์นิเจอร์อยู่ใน `assets/layout.json` (หัวหน้างานเป็นคนทำ ตอนประกอบฉาก)
