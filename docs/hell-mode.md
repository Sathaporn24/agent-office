# Hell Mode: แผนออกแบบและผลิต

ธีมที่สองของฉาก 3D: "นรกที่มีออฟฟิศอยู่ข้างใน" ล้อวัฒนธรรมการทำงานแบบ dark comedy ข้อความหลัก **"อยู่กันแบบครอบครัว"**
ภาพ reference: `assets/_reference/hell-mode.webp` (ใช้เป็นแนว concept, composition, mood เท่านั้น ไม่ใช่เป้าหมาย render)
ต้นแบบยืนยันแนวภาพ: [mockups/hell-prototype.html](mockups/hell-prototype.html)

## 1. Audit ระบบเดิม (สิ่งที่ reuse ได้)

| ส่วน | ของเดิม | ใช้กับ Hell Mode |
|---|---|---|
| Pipeline asset | Codex เขียน `tools/blender/<batch>.py` → GLB + `manifest.json` + preview PNG · `office.py` ประกอบห้อง · `bake.py` bake แสงลง atlas → `office_baked(_low).glb` | ใช้ซ้ำทั้งหมด เพิ่ม `tools/blender/hell_*.py` และ `assets/hell/` |
| ฉาก runtime | `dashboard.html` โหลด `office/layout.json` + baked GLB (unlit `MeshBasicMaterial`) · มี modular fallback · material tag `SCREEN_`/`GLASS_`/`LED_`/`BAKED_` | เพิ่ม tag `LAVA_` (shader ไหล), `FLAME_` (empty → sprite ไฟ), `EMBER_` (emissive กระพริบ) |
| layout schema | `room, walls, zones, lights, desks, lounge, waypoints, edges, items, cameras` | ใช้ schema เดียวกัน เพิ่ม `spots` (cage, wait, cauldron, altar) |
| ตัวละคร | `characters/base.glb` rig 14 bone, 10 animation, socket 5 จุด, accessory ติด socket, สีตาม `C_*` | ใช้ rig และ animation เดิม · ทำ accessory ชุดนรก + สีชุดใหม่ + ท่าหลังค่อม (additive บน spine/head ตอน runtime) |
| state machine | `sync()` แบ่งคนเป็น "อยู่โต๊ะ" (`working/waiting/blocked/stale`) กับ "lounge" · เดินตาม waypoint graph · `celebrate` ตอน done | เปลี่ยนเป็น `spotFor(person, theme)` ให้ theme เลือกจุดตามสถานะ ส่วนอื่นเหมือนเดิม |
| คุณภาพ | `QUALITY` low/medium/high/ultra (fps, bloom, จำนวนไฟ, texture) | ใช้ชุดเดิม Hell เพิ่มแค่ตัวคูณความแรงของ lava/flame |
| ข้อความไทย | CSS2D label + ฟอนต์ IBM Plex Sans Thai ในเครื่อง | ป้ายในฉากเป็น CanvasTexture วาดด้วยฟอนต์เดียวกัน (ไม่อบข้อความลง GLB เพื่อแก้คำได้) |

ข้อจำกัดที่เจอ: ไม่มีสถานะ "reviewing" หรือ "spawn" ใน state จริง → ใช้ข้อมูลที่มี (ดูข้อ 4) ห้ามแต่งเพิ่ม · ห้องประชุมเดิมเป็นของตกแต่ง ไม่มีสถานะใดพาคนเข้าไป

## 2. สถาปัตยกรรมการสลับธีม

- `assets/hell/` = `layout.json`, `hell_baked.glb`, `hell_baked_low.glb`, `manifest.json` ของแต่ละ batch, accessory ตัวละครชุดนรก
- dashboard: ตัวเลือก "ธีม" ข้างตัวเลือกคุณภาพ เก็บใน `localStorage['ao.theme']`
- ห้องทั้งหมดอยู่ใต้ `world` group เดียว · สลับธีม = dispose `world` + ล้าง `DESKS/LOUNGE/waypoint` → โหลด layout/GLB ของธีมใหม่ → `sync(lastState)` แบบวางทันที
- state ของ agent มาจาก server ทุก 2.5 วิ ไม่ได้เก็บในฉาก จึงไม่หายตอนสลับ · ตัวละครสร้างใหม่ด้วย rig เดิม แค่เปลี่ยนชุด
- server ไม่ต้องแก้ (เสิร์ฟ `/assets/*` อยู่แล้ว)

## 3. Floor plan (24 × 14 ม., กล้อง iso มองจาก +X +Z เหมือนเดิม)

```
 z=0  ┌──── กำแพงหลัง: กำแพงงานกรรม │ ป้าย "อยู่กันแบบครอบครัว" เหนือบัลลังก์ │ ประตูนรก ────┐
      │ [Infernal ]  [BACKLOG][DEADLINE]   ╔═ Judgement Throne ═╗   [Endless Meeting   ] │
      │ [ Core    ]                        ║ ยมบาล + โต๊ะสั่งงาน  ║   [แท่นพิธี 8 เก้าอี้หนาม] │
      │ [เตา 3 ตู้ ]                        ╚═ บันได 2 ขั้น ══════╝   [                   ] │
 z=4  │                     ··· แถวรอคำพิพากษา (waiting) ···                [Rate Limit ] │
      │ [Judgement ]   ┌──── Eternal Work Zone: โต๊ะหิน 10 ตัว (2 แถว × 5) ────┐  [Prison   ] │
      │ [Chamber   ]   │ ▣  ▣  ▣  ▣  ▣                                    │  [กรง 3 ใบ  ] │
      │ [QA 2 โต๊ะ  ]   │ ▣  ▣  ▣  ▣  ▣                                    │  [เหนือลาวา ] │
      │ [ตาชั่งกรรม]   └──────────────────────────────────────────────────┘             │
 z=11 │                         ( Summoning Altar )          [ Copper Cauldron 6 ที่ ]    │
      │                          วงเวทย์บนพื้น                 [ หิน 4 ก้อนรอบกระทะ  ]     │
 z=14 └═══════════════════ ร่องลาวาตามขอบหน้า และขอบขวา (x=24) ═══════════════════════════┘
     x=0                                                                             x=24
```

| โซน | ตำแหน่ง (x, z) | จุดที่คนยืน/นั่ง | ใช้เมื่อ |
|---|---|---|---|
| Judgement Throne บัลลังก์ยมบาล | 9–15, 0–3.5 · ยกพื้น 0.6 ม. | `lead-1` บัลลังก์ · `lead-2` โต๊ะรองข้างบันได | lead ทุกสถานะ |
| Eternal Work Zone แดนทำงานนิรันดร์ | 5–15, 5–11 | `dev-*`, `codex-*`, `agy-*` 10 โต๊ะ | working / blocked (ไม่ใช่ LIMIT) / stale |
| Judgement Chamber ห้องพิพากษา | 0–4, 6–11 | `qa-1`, `research-1` | subagent บทบาท qa/research ที่ working |
| แถวรอคำพิพากษา | 9–15, 3.6–4.4 หน้าบันได | 6 จุดยืน (anim `wait`) | worker ที่ `waiting` |
| Rate Limit Prison | 20–24, 5–9 | กรง 3 ใบ (anim `wait`) | `blocked` + label `LIMIT` |
| Copper Cauldron กระทะทองแดง | 17–23, 10–13.5 | ในกระทะ 6 + หินรอบ 4 (anim `rest`/`idle`) | `idle`, `queued`, `done` หลังเอฟเฟกต์ |
| Summoning Altar แท่นอัญเชิญ | 13–17, 11.5–14 | จุดเกิด | คนใหม่ที่โผล่ระหว่างใช้งาน (ไม่ใช่ตอนโหลดหน้า) |
| Endless Meeting | 16–21, 0–4.5 | ไม่มี (ตกแต่ง + ป้าย "ประชุมอีกนิดเดียว") | ไม่มีสถานะจริงที่พาเข้าห้อง |
| Backlog Wall กำแพงงานกรรม | กำแพงหลัง 3–8 | — | แสดงจำนวน quest RUNNING/QUEUED/LIMIT จริงเป็น CanvasTexture |
| Infernal Core | 0–3, 0–5 | — | แกนเรืองแสงตาม tokens วันนี้ / มี quest RUNNING (ข้อมูลจาก `state` เดิม) |
| ประตูนรก | กำแพงหลัง 21–23 | — | ตกแต่ง + จุดที่วิญญาณ done ลอยออก |

## 4. พฤติกรรมตามสถานะจริง

| เหตุการณ์ | เงื่อนไขจากข้อมูลจริง | ในฉาก |
|---|---|---|
| New Agent | คน id ใหม่ปรากฏใน poll หลังโหลดหน้าแล้ว | วงเวทย์สว่าง 1.2 วิ ตัวละครโผล่จากแท่นแล้วเดินไปจุดของตัวเอง |
| Working | `status=working` | นั่ง `sit_type` ที่โต๊ะหิน · qa/research นั่งห้องพิพากษา |
| Reviewing | ไม่มีสถานะนี้ · ใช้บทบาท qa (readOnly + ชื่อ review/qa/safety) | ทำงานในห้องพิพากษา ไม่ย้ายคนอื่นไปเอง |
| Waiting | `status=waiting` (YOUR TURN / APPROVE? / WAITING) | worker เดินไปแถวหน้าบันได · ยมบาลไม่ลุกจากบัลลังก์ (ป้าย ! เหมือนเดิม) |
| Idle | `idle` / `queued` | ไปกระทะทองแดง |
| Rate Limited | `blocked` + `label=LIMIT` | เดินเข้ากรง กรงลดลงแล้วยกขึ้น |
| Resumed | จาก LIMIT เป็น `working` | กรงลด ออกเดินกลับโต๊ะ (ทางเดินคำนวณจาก waypoint เดิม) |
| Done | เปลี่ยนเป็น `done` จากสถานะทำงาน | `celebrate` + วิญญาณสีฟ้าลอยขึ้น 1.5 วิ แล้วเดินไปกระทะ |
| Manager Dispatching | lead `working` และ `doing.text` ขึ้นต้น "กำลังแจกงาน" (มาจาก tool `Agent`/`Task` หรือ `codex exec` จริง) | ยมบาล anim `talk` + ชูตรีศูล + แท่นอัญเชิญเรืองแสง |
| failed/denied/stale | `blocked` อื่น / `stale` | อยู่โต๊ะ บอลลูนเดิม (ระเบิด/เมฆ) |

ทุกอย่างเป็น state machine บน `sync()` ไม่มี LLM และไม่มีสถานะปลอม

## 5. Asset Manifest

งบ tris ต่อชิ้น (ไม่รวม instance) · วัสดุ Hell ใหม่ขึ้นต้น `H_`

| ID | ชิ้น | Batch | งบ tris | วัสดุ | หมายเหตุ |
|---|---|---|---|---|---|
| A01 | `floor_basalt_1x1` (4 แบบ) | A | 120 | H_basalt, H_crack_glow | แผ่นหินเอียงต่างกันเล็กน้อย ร่องเรืองแสงที่ขอบ |
| A02 | `floor_edge_lava` | A | 200 | H_basalt, LAVA_ | ขอบตัดขวางหนา 0.6 เห็นลาวาไหลในร่อง |
| A03 | `wall_volcanic_1m` (3 แบบ) | A | 260 | H_basalt, H_basalt_dark | ก้อนหินซ้อน ยอดหยัก |
| A04 | `wall_banner_mount` | A | 150 | H_iron_rust | คานแขวนป้ายผ้า |
| A05 | `pillar_spike` S/M/L | A | 180 | H_obsidian | เสาหินแหลม 1.2/2.2/3.4 ม. |
| A06 | `chain_link` + `chain_1m` | A | 40/400 | H_iron_rust | link เดียวใช้ instancing |
| A07 | `stairs_dais` + `dais_2tier` | A | 400 | H_basalt, H_gold_trim | บัลลังก์ยกพื้น |
| A08 | `hell_gate` | A | 1200 | H_obsidian, H_iron_rust, EMBER_ | ประตูโค้งบนกำแพงหลัง |
| B01 | `desk_obsidian` | B | 350 | H_obsidian, H_basalt | ท็อปเหลี่ยมคม ขาแท่นหินสอบ · มี mesh `screen` |
| B02 | `chair_spiked` | B | 260 | H_iron_rust, H_basalt | เก้าอี้เหล็กหลังสูงหนามบน ไม่มีเบาะ |
| B03 | `throne_yama` | B | 900 | H_basalt, H_gold_trim, H_cloth_red | พนักสูง 2.4 ม. ยอดแหลม กะโหลกประดับ (low-poly การ์ตูน) |
| B04 | `desk_yama` | B | 500 | H_obsidian, H_gold_trim | โต๊ะสั่งงาน จอ 2 ตัว ม้วนเอกสาร ตราประทับ |
| B05 | `altar_meeting` | B | 700 | H_obsidian, LAVA_ | แท่นพิธี 8 ที่ มีร่องลาวากลางโต๊ะ |
| B06 | `furnace_server` | B | 600 | H_basalt, H_iron_rust, EMBER_ | เตาหินมีแกนแดง ช่องไฟ `EMBER_` ใช้แทนไฟ LED |
| B07 | `storage_cage_shelf`, `scroll_niche` | B | 300 | H_iron_rust, H_paper_old | ชั้นเอกสาร |
| B08 | `monitor_crt_hell`, `keyboard_bone`, `paper_stack`, `mug_skull` | B | 120 ต่อชิ้น | H_obsidian, H_paper_old | คอมพิวเตอร์ต้องยังอ่านออกว่าเป็นออฟฟิศ |
| C01 | `cage_hanging` | C | 500 | H_iron_rust | มีประตู, ป้าย "RATE LIMIT" เป็น plane `SIGN_` |
| C02 | `torch_wall`, `torch_stand` | C | 120 | H_iron_rust | empty `FLAME_*` ที่ปลาย |
| C03 | `cauldron_copper` | C | 900 | H_copper, LAVA_ | ปากกว้าง 3.2 ม. ฟองเดือด, ฐานไฟ `FLAME_` |
| C04 | `altar_summon` | C | 400 | H_basalt, EMBER_ | วงเวทย์ emissive แยก mesh `RUNE_` ให้ runtime สั่งสว่าง |
| C05 | `banner_torn` (3 ขนาด) | C | 60 | `SIGN_` | ผ้าขาดชายล่าง ข้อความวาดตอน runtime |
| C06 | `board_backlog`, `board_deadline` | C | 150 | H_obsidian, `SIGN_` | กระดานที่ runtime วาดตัวเลขจริง |
| C07 | `symbol_trident`, `skull_pile`, `spike_rock` | C | 200 | H_basalt, H_bone | ของตกแต่งไม่น่ากลัวเกิน |
| C08 | `scale_judgement` | C | 300 | H_copper | ตาชั่งกรรมในห้องพิพากษา |
| D01 | `acc_yama_crown` (ชฎา) | D | 400 | H_gold_trim, H_gem | socket `sock_head_top` |
| D02 | `acc_yama_robe` (ไหล่ + ผ้าคลุม) | D | 500 | H_cloth_red, H_gold_trim | socket `sock_back` |
| D03 | `acc_yama_trident` | D | 200 | H_gold_trim, H_iron_rust | socket `sock_hand.R` |
| D04 | `acc_yama_brows_beard` | D | 150 | C_hair | socket `sock_face` คิ้วขมวด หนวด |
| D05 | `acc_tie_loose`, `acc_shirt_torn`, `acc_eyebags`, `acc_hair_messy` (3 แบบ) | D | 80–200 | C_accent, C_shirt | ชุดพนักงานตกนรก ผสมต่อ agent ด้วย hash |
| D06 | `acc_badge_damned` | D | 80 | H_iron_rust | ป้ายพนักงานห้อยคอ (แทน lanyard) |
| E01 | วัสดุ `H_basalt, H_basalt_dark, H_obsidian, H_cracked_stone, H_iron_rust, H_copper, H_gold_trim, H_bone, H_paper_old, H_cloth_red, H_gem` | E | — | — | albedo/rough(/normal) 1k + 512 webp + `assets/hell/materials.json` |
| E02 | `LAVA_` shader, `FLAME_` sprite atlas (8 เฟรม), `EMBER_` pulse, วิญญาณ done, วงเวทย์ spawn | E | — | — | runtime ใน `dashboard.html` ไม่ใช้ volumetric |

## 6. แบ่งงาน Codex

กติกาเดียวกับ S2–S5 ใน [progress.md](progress.md): brief ที่ `.tmp/dispatch/hell-<batch>/brief.md`, Codex เขียนได้เฉพาะ `tools/blender/hell_<batch>.py` และ `assets/hell/<batch>/`, ส่งมอบ GLB + `manifest.json` + `assets/_preview/hell-<batch>-*.png`, หัวหน้างานตรวจ preview เทียบต้นแบบ แล้วส่งกลับด้วย `codex exec resume` ถ้าไม่ผ่าน

| ลำดับ | Batch | effort | รอ | เสร็จเมื่อ |
|---|---|---|---|---|
| 1 | E วัสดุ | medium | — | ลูกบอลวัสดุ 11 ชนิดดูออก, texture รวม ≤ 8 MB |
| 2 | A Environment | medium | E | ห้องตัวอย่าง 6×5 ม. ต่อกริดพอดี เห็นลาวาตามขอบ |
| 2 | B Furniture | medium | E | ชุดโต๊ะหิน+เก้าอี้ 2 ชุด + บัลลังก์ ใน preview อ่านออกว่าเป็นของนรก แม้เป็นภาพขาวดำ |
| 2 | C Props | medium | E | กรง, กระทะ, แท่นอัญเชิญ, คบเพลิง อยู่ในงบ |
| 2 | D Characters | high | E | ยมบาล + พนักงาน 3 แบบ ทุก animation เดิมเล่นได้ ไม่มีชิ้นทะลุตัวตอน `sit_type`/`walk` |
| 3 | ประกอบห้อง + bake | high | A–D | `tools/blender/hell_office.py` → `assets/hell/layout.json` + `hell_baked(_low).glb` |
| 4 | Runtime (หัวหน้างานทำเอง) | — | 3 | สลับธีม, `spotFor`, LAVA/FLAME/RUNE, เทียบ fps กับ Modern |

A–D รันพร้อมกันได้ (ไฟล์ไม่ทับกัน) หลัง E เสร็จ

## 7. Brief ภาพสำหรับ ChatGPT (ผู้ใช้ส่งเอง)

ใน session นี้ไม่มีช่องทางเรียก ChatGPT · ภาพที่ได้ใช้เป็น reference ให้ Codex ปั้นโมเดล ไม่นำไปแทนฉาก 3D · ข้อความไทยไม่ให้ AI วาด (มักสะกดผิด) runtime วาดเอง
ทุกภาพ: วางไฟล์ที่ `assets/_reference/hell/<ID>.png`

| ID | ชื่อ | ใช้ทำ | มุม / ขนาด / พื้นหลัง |
|---|---|---|---|
| HM-REF-01 | Yama character sheet | D01–D04 | front, 3/4, side, back · 2048×1024 · พื้นโปร่งใส PNG |
| HM-REF-02 | Damned worker sheet (3 แบบ) | D05–D06 | front + 3/4 ต่อแบบ · 2048×1024 · โปร่งใส PNG |
| HM-REF-03 | Furniture concept sheet | B01–B06 | isometric 30° · 2048×2048 · โปร่งใส PNG |
| HM-REF-04 | Hell props sheet | C01–C08 | isometric 30° · 2048×2048 · โปร่งใส PNG |
| HM-TEX-01 | Basalt / cracked stone tile | E01 | top-down ไม่มีเงา · 1024×1024 seamless · PNG ทึบ |
| HM-TEX-02 | Lava surface | E02 | top-down · 1024×1024 seamless · PNG ทึบ |

Prompt (คัดลอกได้ทั้งก้อน แก้แค่บรรทัดแรก):

```
HM-REF-01 — Yama, ruler of a hell office (character turnaround sheet)
Purpose: reference for a stylized low-poly chibi 3D character used in a real-time isometric office game. Not a final render.
Shape and silhouette: big head (1:2.2 head-to-body), slightly larger and broader than the workers, fierce frowning face with thick angry brows and a short black beard, Thai-style pointed golden crown (chada) with tiered rings, broad shoulder guards, long dark red and black robe with gold trim, holding a golden trident in the right hand. Clear readable silhouette.
Material: flat-shaded low-poly facets, matte cloth, polished gold, no fine texture detail.
Color palette: deep crimson #7A1010, near-black #1A0D0D, gold #D4A437, skin dark ruddy #8F4A33.
Camera: orthographic turnaround — front, three-quarter, side, back — characters standing in T-pose-free neutral stance, same scale, evenly spaced.
Resolution: 2048x1024. Transparent background. Output PNG.
Constraints: game-ready low-poly look (under 3k triangles), no gore, no realistic rendering, no text, no logo, no background scenery.
```

```
HM-REF-02 — Damned office workers, 3 variants (character sheet)
Purpose: reference for stylized low-poly chibi 3D office workers who died and now work forever in hell. They are tired humans, not demons.
Shape and silhouette: same chibi proportions (big head), hunched posture, messy hair, dark eye bags, pale greyish skin, old white office shirt slightly torn at the hem and sleeve, loosened red tie, grey slacks, a hanging employee badge. Variant A: glasses and a coffee mug. Variant B: headset, hair sticking up. Variant C: rolled-up sleeves, holding a stack of papers.
Material: flat-shaded low-poly facets, matte fabric.
Color palette: shirt #D9D4C5, tie #8E1B1B, slacks #2B2D33, skin #C9B8A6, eye bags #5B4660.
Camera: orthographic front and three-quarter view per variant, same scale, side by side.
Resolution: 2048x1024. Transparent background. Output PNG.
Constraints: comedic exhaustion through pose and expression only — no blood, no wounds, no horns, no text.
```

```
HM-REF-03 — Hell office furniture concept sheet
Purpose: reference for low-poly 3D furniture in a real-time isometric "office inside hell" scene.
Items: (1) work desk = sharp-edged obsidian slab on a tapered basalt pedestal, with a monitor, keyboard and paper stacks; (2) chair = rusted iron frame with a tall back topped by three spikes, no cushion; (3) Yama throne = tall basalt throne with pointed top, gold trim and a small cartoon skull emblem, on a two-step dais; (4) meeting altar = large ritual stone table for 8 with a glowing lava groove down the middle; (5) server = stone furnace cabinet with glowing red energy core slots.
Material: basalt (dark grey-purple, rough), obsidian (glossy black with sharp facets), rusted iron, gold trim, emissive lava orange.
Color palette: #231C1F, #3A2E30, #0E0B10, #6B3A2A, #D4A437, lava #FF5A1F to #FFC23D.
Camera: isometric 30 degrees, each item isolated, consistent scale, laid out in a grid.
Resolution: 2048x2048. Transparent background. Output PNG.
Constraints: strong simple silhouettes, flat-shaded low-poly, no modern office furniture, no soft cushions or plants, no text.
```

```
HM-REF-04 — Hell props concept sheet
Purpose: reference for low-poly 3D props in a real-time isometric hell office.
Items: hanging iron cage on a chain (fits one person, has a small door), wall torch and standing torch, giant copper cauldron (3 m wide) with bubbling lava-orange liquid and fire underneath, summoning altar = round stone platform with a glowing rune circle, torn red cloth banner on an iron pole, spike rock cluster, judgement scale in copper.
Material: rusted iron, copper with green patina spots, basalt, emissive orange runes.
Color palette: #231C1F, #3A2E30, #B4633A copper, #4E7A6A patina, lava #FF5A1F, glow #FFC23D.
Camera: isometric 30 degrees, each item isolated, consistent scale, grid layout.
Resolution: 2048x2048. Transparent background. Output PNG.
Constraints: flat-shaded low-poly, clear silhouettes, no gore, no text or letters on banners (text is added in-engine).
```

```
HM-TEX-01 — Cracked basalt floor tile, seamless
Purpose: albedo reference for a tiling floor material in a real-time game.
Shape: irregular cracked volcanic stone slabs, thin cracks with faint orange glow inside some cracks.
Color palette: #231C1F to #3A2E30 stone, crack glow #FF5A1F.
Camera: straight top-down, flat even lighting, no shadows, no perspective.
Resolution: 1024x1024, seamless tiling on all edges. Opaque PNG.
Constraints: low-frequency detail that still reads at small scale, no text.
```

```
HM-TEX-02 — Lava surface, seamless
Purpose: reference for an animated emissive lava material in a real-time game.
Shape: slow-moving molten lava with darker cooling crust plates and bright cracks between them.
Color palette: crust #3A0E08, mid #C2280C, hot #FF5A1F, core #FFC23D.
Camera: straight top-down, no shadows.
Resolution: 1024x1024, seamless tiling. Opaque PNG.
Constraints: stylized, not photographic, no text.
```

## 8. Performance

- ฉากหลัก bake แสงลง atlas เหมือน Modern (unlit) · draw call เป้าหมาย ≤ Modern + 15%
- ร่องลาวาทั้งหมดใช้ material `LAVA_` ตัวเดียว (shader noise, time uniform ร่วม) · ไฟใช้ sprite instanced จาก empty `FLAME_*`
- point light สำหรับตัวละคร ≤ 4 (เท่าเดิม) · ปิดได้ใน Low
- bloom/vignette ตาม `QUALITY` เดิม · Low ต้องยังดูเป็นนรก (สีหิน + ลาวา emissive ไม่พึ่งแสง)
- วัดเทียบ Modern ด้วย `window.ao3d.stats()` (calls, triangles) และ fps ที่ Medium/Ultra

## 9. ต้นแบบ (Representative Prototype)

`docs/mockups/hell-prototype.html` · Three.js procedural ล้วน + `characters/base.glb` จริง (rig/animation เดิม) · มีครบ: ยมบาลบนบัลลังก์, พนักงาน 1 ตัวนั่งพิมพ์ที่โต๊ะหิน, กรง Rate Limit มีคนติด, ร่องลาวา, คบเพลิง, ป้าย "อยู่กันแบบครอบครัว" · ปุ่มปิดเอฟเฟกต์ (ตรวจข้อ "ดูเป็นนรกแม้ปิดแสง") · ปุ่มสาธิตยมบาลสั่งงาน
ใช้ยืนยันรูปทรง สัดส่วน สี และอารมณ์ก่อนสั่ง Codex ผลิต Batch A–E · ต้นแบบนี้ไม่ใช่ asset สุดท้าย

เปิดดู: รัน static server ที่ root ของ repo แล้วเปิด `/docs/mockups/hell-prototype.html` (ดู `.claude/launch.json` ชื่อ `hell-proto`)
