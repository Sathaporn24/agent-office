# S6 spec: โครง dashboard แบบ A (ฉากกลาง + แถบข้าง)

ผู้ใช้เลือกแบบ A และข้อเสนอเสริมทั้ง 4 ข้อ · mockup: [dashboard-s6.html](dashboard-s6.html) แท็บ A
ไฟล์ที่แก้: `dashboard.html` เฉพาะ `<head>` CSS, HTML ของ `.app` และ JS ส่วน `HTML UI` ห้ามแตะบล็อก `PIXEL OFFICE` (ตั้งแต่ `/* ===== PIXEL OFFICE` จนจบ script)

## flow ที่ตกลง
1. เปิด `localhost:4317` → โปรเจกต์ "อัตโนมัติ" ถูกเลือก
2. มองภาพรวม: ฉาก + สรุปบรรทัดเดียว ทำงาน / รอคุณ / ติด
3. คลิกคนในรายชื่อ ตัวละครในฉาก หรือแถวงาน
4. แถบรายละเอียดเปิดด้านขวา: model, tokens, error, สรุป, คำสั่ง resume
5. กด Copy → จบ

## โครง
| ส่วน | grid area | id ที่ render ใช้ |
|---|---|---|
| แถบหัว 56 px: ชื่อ, เลือกโปรเจกต์, branch, LIVE/DEMO, สรุป, นาฬิกา | `top` | `projSel` `proj` `mode` `sum` `clock` |
| รายชื่อ 272 px (กลุ่มเดิม + ตัวกรอง + ที่มาข้อมูลท้ายแถบ) | `rail` | `party` `partyCount` `onlyActive` `srcnote` |
| ฉาก (canvas เดิม letterbox สัดส่วน 400:240 ด้วย container query) | `stage` | `wrap` `cv` `ov` (เดิม) + `focusRing` |
| แถบแท็บล่าง 40 px: งาน / ช่องงาน / กิจกรรม (+ ทีม เฉพาะจอแคบ) + ปุ่มพับ | `dtabs` | `tabQ` `tabL` `tabF` ตัวนับ |
| เนื้อหาแท็บ 272 px (พับได้ → 0) | `dbody` | `quests` `lanes` `feed` |
| รายละเอียด 352 px แสดงเมื่อมี `sel` · ปุ่มปิด | `side` | `detail` |

จอแคบกว่า 980 px: เรียง top / stage (สูง 42vh) / dtabs / dbody · แท็บ "ทีม" แสดงรายชื่อแทน dbody · รายละเอียดเป็น bottom sheet สูง 60vh

## token
palette S6: `--bg #111318 --surface #1C2028 --elevated #252A33 --line #2C313B --text #F4F4F5 --mute #9CA3AF --faint #6B7280 --accent #A78BFA --success #34D399 --warning #FBBF24 --error #F87171 --stale #FB923C` · ฟอนต์ Geist Sans/Mono + IBM Plex Sans Thai (fontsource บน jsdelivr) · มุม 6 / 10
ตัวแปรเดิม (`--green --amber --red --orange --teal --gold --pix`) คงไว้เป็น alias เพราะ CSS ของ `.bub` `.tag` ในฉาก pixel ใช้อยู่ และยังโหลด Press Start 2P ไว้ให้ฉาก pixel จนกว่า S7 จะแทนที่

## สถานะ → สิ่งที่แสดง
| สถานะ | ป้าย (`.chip s-*`) |
|---|---|
| working | จุด + ตัวอักษรเขียว |
| waiting | เหลือง |
| blocked | แดง |
| stale | ส้ม `--stale` |
| done | จุดเทา ตัวอักษรเทา |
| idle / queued | จุดกลวง |
| offline | จุดกลวง จาง |
| LIVE / DEMO | ป้ายขอบเขียว / เหลือง · DEMO มีแถบเหลืองเหนือฉาก "ต่อ server ไม่ได้ · แสดงข้อมูลตัวอย่าง" |
| ไม่มีงาน / ช่องงาน / กิจกรรม / ไม่ได้เลือก | ข้อความ empty เดิม · ไม่ได้เลือก = ซ่อนแถบรายละเอียด |
| โหลดครั้งแรก | แถบหัวแสดง "กำลังโหลด…" ในช่องสรุป |

## ข้อความ เดิม → ใหม่
| เดิม | ใหม่ |
|---|---|
| การ์ด กำลังทำงาน / งาน worker รอบนี้ / ติด LIMIT… / Tokens วันนี้ | สรุปบรรทัดเดียว: `n ทำงาน · n รอคุณ · n ติด · รอบนี้ d/t · tokens วันนี้ X` (title บอกชื่อคน/งาน และราคาเทียบ API) |
| PARTY / QUESTS / DETAIL / TEAM LANES / ACTIVITY | ทีม / งาน / รายละเอียด / ช่องงาน / กิจกรรม |
| คลิกคนในรายชื่อ ในออฟฟิศ หรืองานใน QUESTS … | คลิกคนในรายชื่อ ตัวละครในฉาก หรือแถวงาน … |

## ข้อเสนอเสริมที่ผู้ใช้เลือก
1. **กรองเฉพาะที่มีสถานะ** · checkbox บนรายชื่อ ค่าเริ่มต้นเปิด จำใน localStorage `ao.onlyActive` · ซ่อน idle/offline/queued แล้วแสดงแถว "ซ่อน n คนที่ว่าง · แสดง"
2. **ไปที่ตัวละคร** · ปุ่มในรายละเอียด (คน หรือ งานที่หาผู้ทำได้) วางวงแหวนสี accent กะพริบ 2 วิ ที่ตำแหน่งตัวละครใน `actors` (อ่านอย่างเดียว ไม่แก้โค้ด PIXEL OFFICE) · กล้องจริงทำใน S8
3. **ปุ่มลัด** · `J`/`K` เลื่อนงานถัดไป/ก่อนหน้า, `C` คัดลอกคำสั่ง resume ของที่เลือก, `Esc` ปิดรายละเอียด · ไม่ทำงานเมื่อโฟกัสอยู่ใน select/input · บอกปุ่มลัดใน title ของแท็บ "งาน"
4. **ตัวเลขบนแท็บเบราว์เซอร์** · `document.title` = `(n) Agent Office · <project>` เมื่อ n = งานติด (blocked/stale รอบนี้) + หัวหน้างานที่รอคุณ (YOUR TURN / APPROVE?) > 0

## เสร็จเมื่อ
- ฟังก์ชันเดิมครบ: เลือกโปรเจกต์ (และ disabled เมื่อ pinned), DEMO fallback, คัดลอกคำสั่ง resume, error ของงาน, คลิกตัวละครในฉาก, ช่องงาน + "หลักติด → ใช้สำรอง", กิจกรรม, รอบก่อนแบบจาง
- ไม่มี scroll ทั้งหน้าที่ 1280×800 ขึ้นไป · ข้อความจาก log ผ่าน `esc()` ทุกจุด
- `node --check server.js` ผ่าน · ไม่มี error ใน console ทั้งโหมด DEMO (file://) และ LIVE

## คำสั่งตรวจ
```
node --check server.js
node server.js   # แล้วเปิด http://localhost:4317 (ผู้ใช้เป็นคนเปิด server)
```
checklist browser: 1440 และ 390 · คลิกแถวงาน → แถบขวาเปิด · ปิด → ฉากขยาย · Copy · J/K/C/Esc · กรองรายชื่อ · พับแถบล่าง · ไปที่ตัวละคร

## นอกขอบเขต
เกจโควตา, ปุ่มสั่ง resume จากหน้าเว็บ, ฉาก 3D (S7), กล้อง (S8), แก้ server.js
