# Agent Office

แดชบอร์ดออฟฟิศ 3D สำหรับดูทีม AI agent ทำงานแบบเรียลไทม์ ใช้ได้ทุกโปรเจกต์ในเครื่อง หน้าตาเหมือนกันทุกโปรเจกต์ แต่ทีมเปลี่ยนตามโปรเจกต์ที่เปิดอยู่
ข้อมูลอยู่ในเครื่องเท่านั้น: server ฟังแค่ `127.0.0.1` และอ่าน log ในเครื่องอย่างเดียว (เรียก GitHub API เฉพาะตอนตรวจเวอร์ชันล่าสุดโดยไม่ส่งข้อมูลใด ๆ ในเครื่องออกไป)

## ติดตั้ง (คำสั่งเดียว)

ต้องมี Node.js 18 ขึ้นไป (ถ้ายังไม่มี ตัวติดตั้งบน Windows จะถามว่าจะลงผ่าน winget ไหม)

**Windows** (PowerShell):

```powershell
irm https://raw.githubusercontent.com/Sathaporn24/agent-office/main/install.ps1 | iex
```

**macOS / Linux**:

```sh
curl -fsSL https://raw.githubusercontent.com/Sathaporn24/agent-office/main/install.sh | sh
```

ตัวติดตั้งจะ:
1. วางแอปไว้ที่ `~/.agent-office/app`
2. เพิ่มคำสั่ง `ao` (Windows: เพิ่มใน PATH · macOS/Linux: `~/.local/bin/ao`)
3. ตั้งให้ server รันเองตอนเข้าเครื่อง (Windows: Startup · macOS: launchd · Linux: systemd --user)
4. Windows: วางไอคอน **Agent Office** บนเดสก์ท็อป กดแล้วจะเปิด server ให้ถ้ายังไม่รัน และเปิดออฟฟิศเป็นหน้าต่างแยก (Edge/Chrome `--app`)
5. เปิด http://localhost:4317

ถ้าไม่ใช้ไอคอน กดปุ่มติดตั้งแอปที่แถบที่อยู่ของ Chrome/Edge เพื่อเปิดเป็นหน้าต่างแยกก็ได้ (PWA)

- **อัปเดต**: กดปุ่มอัปเดตในหน้าแดชบอร์ดเมื่อมีเวอร์ชันใหม่ (เฉพาะเครื่องที่ติดตั้งผ่านตัวติดตั้ง — server จะเรียกตัวติดตั้งเดิมให้อัตโนมัติและรีสตาร์ตโดยไม่เปิดแท็บซ้ำ) หรือรันคำสั่งติดตั้งเดิมอีกครั้ง · ถ้ารันจาก git clone ให้ใช้ `git pull` แทน
- **ถอนการติดตั้ง**:
  - Windows: `& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Sathaporn24/agent-office/main/install.ps1))) -Uninstall`
  - macOS/Linux: `curl -fsSL https://raw.githubusercontent.com/Sathaporn24/agent-office/main/install.sh | sh -s -- --uninstall`
  - ถอนแล้วยังเก็บ `~/.agent-office/runs` กับ `config.json` ไว้ ถ้าไม่ใช้แล้วลบเองได้

รันจาก git clone ก็ได้: `node server.js` หรือดับเบิลคลิก `start.cmd` (ไม่ต้องติดตั้งแพ็กเกจเพิ่ม ใช้ออฟไลน์ได้ เพราะ Three.js และฟอนต์อยู่ใน `assets/vendor/` แล้ว)

ไอคอนสำหรับคนที่แก้โค้ดใน clone (Windows): รันครั้งเดียว แล้วไอคอน Agent Office บนเดสก์ท็อปจะชี้มาที่ clone แทน

```powershell
powershell -ExecutionPolicy Bypass -File .\open.ps1 -Shortcut
```

ทุกครั้งที่กดไอคอน ถ้า `server.js` หรือ `config.json` ถูกแก้หลัง server เริ่มรัน หรือพอร์ตนั้นมี Agent Office ชุดอื่นรันอยู่ (เช่นตัวที่ติดตั้งไว้) จะรีสตาร์ตเป็นโค้ดของ clone ให้เอง ส่วน `dashboard.html` และ `assets/` แค่รีเฟรชหน้าต่างก็เห็นของใหม่

## ใครโผล่ในออฟฟิศบ้าง

| ในออฟฟิศ | มาจาก | ต้องตั้งค่าไหม |
|---|---|---|
| หัวหน้างาน (มงกุฎ) | session ของ Claude Code (`~/.claude/projects`) และ session ของ Codex ที่คุยเอง (CLI, แอป desktop, IDE ใน `~/.codex/sessions`) | ไม่ต้อง |
| ทีมโปรเจกต์ / ส่วนตัว / ทีมกลาง | `<project>/.claude/agents/*.md`, `~/.claude/agents/*.md`, agents ของ plugin | ไม่ต้อง |
| Codex / agy (หูฟัง) | หนึ่งตัวละครต่องานจาก dispatch, background task หรือ `codex exec` พร้อมโควตา 5 ชม. / รายสัปดาห์ของ Codex | ไม่ต้อง |
| เครื่องมืออื่น (OpenCode, Cursor, Cline, Gemini CLI, Grok, OpenBot ฯลฯ) | รายงานผ่านคำสั่ง `ao` | ใช้ `ao run` หรือ `ao report` ด้านล่าง |
| ช่องงาน (lanes) | ตาราง `\| ช่องงาน \| ผู้ทำหลัก \| สำรอง \|` ใน `.claude/notes/*.md`, `AGENTS.md`, `CLAUDE.md` หรือ `context/*.md` ของ plugin | ไม่บังคับ |

โปรเจกต์ในรายการมาจากโฟลเดอร์ที่เคยใช้ Claude Code, Codex หรือ `ao` อัตโนมัติ ช่อง **อัตโนมัติ** จะตามโปรเจกต์ที่ใช้ล่าสุด

## ให้เครื่องมืออื่นโผล่ในออฟฟิศ: คำสั่ง `ao`

**ครอบคำสั่งเดิม** (ใช้ได้กับทุก CLI): ระหว่างรันจะขึ้น RUNNING พอจบจะเป็น DONE หรือ FAILED ตาม exit code

```sh
ao run -- opencode run "แก้บั๊กหน้า login"
ao run --tool Cursor --title "รีแฟกเตอร์ API" -- cursor-agent -p "..."
ao run --lead -- gemini            # session ที่คุณคุยเอง ให้ขึ้นเป็นหัวหน้างาน
```

**รายงานจาก hook หรือสคริปต์** (ถ้าเครื่องมือมี hook ตอนเริ่ม/จบงาน):

```sh
ao report start   --tool OpenBot --id ob-42 --title "งานจาก OpenBot"
ao report working --id ob-42 --note "Edit login.tsx"
ao report done    --id ob-42
```

state ที่ใช้ได้: `start`, `working` (ใช้ `running` ได้), `waiting`, `done`, `failed`, `limit`, `denied`, `stopped` · ดูตัวเลือกทั้งหมดด้วย `ao --help` · ดูรายงานล่าสุดด้วย `ao list`

รายงานเก็บเป็นไฟล์ JSON lines ที่ `~/.agent-office/runs/` (เก็บ 14 วัน) ไม่ส่งออกนอกเครื่อง ชื่อเรื่องที่สร้างจากคำสั่งจะตัดค่าหลัง flag อย่าง `--api-key` / `--token` ออก

ใช้ `--team "ชื่อทีม"` กับ `ao run` หรือ `ao report` เพื่อส่งงานไปห้องของทีมนั้น ชื่อทีมยาวได้ 60 ตัว ใช้ `--lead` สำหรับหัวหน้า และกำหนด `--id` ให้ต่างกันสำหรับแต่ละคนที่รายงานพร้อมกัน ใช้ ID เดิมตอนอัปเดตสถานะ

```sh
ao report working --team "ทีมผลิตซีรีส์" --lead --tool OpenBot --id series-lead --title "หัวหน้าทีม"
ao report working --team "ทีมผลิตซีรีส์" --tool OpenBot --id series-script --title "เขียนบท"
ao report done --id series-script
```

ทีมปรากฏในรายการโปรเจกต์เป็น `team:ทีมผลิตซีรีส์` และรายงานชุดนี้อยู่ในห้องทีมเท่านั้น

## โหมดทุกโปรเจกต์

`GET /api/state?project=all` และ `node server.js --once --project all` คืนข้อมูลรวม โดยค่าเริ่มต้นเลือกโปรเจกต์และทีมที่เคลื่อนไหวใน 12 ชั่วโมงล่าสุด สูงสุด 8 ห้อง รวมโปรเจกต์ในโหมด **อัตโนมัติ** ด้วย แต่ละทีมใช้ห้องเดิมตราบใดที่อยู่ในรายการ

## ตั้งค่า

ค่าตั้งของเครื่องอยู่ที่ `~/.agent-office/config.json` (ไม่บังคับ):

```json
{ "port": 4317, "roots": ["C:\\src", "D:\\work"], "lookbackHours": 24, "roomHours": 12, "maxRooms": 8 }
```

- `roots`: โฟลเดอร์ที่จะค้นหาโปรเจกต์เพิ่ม (นอกจากที่เจอจาก log)
- `roomHours` และ `maxRooms`: ช่วงเวลาและจำนวนห้องของโหมดทุกโปรเจกต์ กำหนดทับได้ด้วย `ROOM_HOURS` และ `MAX_ROOMS`
- ต่อโปรเจกต์: `<project>/.claude/agent-office.json` → `{ "dispatchDir": ".tmp/dispatch", "lanesFile": ".claude/notes/team.md" }`

ตัวเลือกบรรทัดคำสั่งของ `server.js`: `--port`, `--roots "C:\src;D:\work"`, `--project <path>` (ล็อกไว้โปรเจกต์เดียว), `--once` (พิมพ์ข้อมูลแล้วจบ), `--diagnose` (เขียน `diagnose.json` ไว้ตรวจรูปแบบ log)
