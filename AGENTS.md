# Agent Office

แดชบอร์ด pixel office สำหรับดูทีม agent แบบเรียลไทม์ ใช้ได้ทุกโปรเจกต์ในเครื่อง หน้าตาเหมือนกันทุกโปรเจกต์ แต่ทีมเปลี่ยนตามโปรเจกต์ที่เลือก หรือตามที่ใช้ Claude Code / Codex / `ao` ล่าสุดเมื่อตั้งเป็น "อัตโนมัติ"
ติดตั้งบนเครื่องอื่นด้วย `install.ps1` / `install.sh` คำสั่งเดียว (ดู README) · เครื่องมืออื่นที่ไม่มีตัวอ่านเฉพาะรายงานเข้ามาผ่านคำสั่ง `ao`
คำสั่งล่าสุดของผู้ใช้สำคัญกว่าทุกข้อในไฟล์นี้ ถ้าเอกสารกับโค้ดไม่ตรงกัน ให้ยึดตามโค้ดแล้วแจ้งจุดที่ต่าง

## รันและตรวจ

```
node server.js                      # http://localhost:4317 (หรือดับเบิลคลิก start.cmd)
node server.js --once --project C:\src\my-app              # พิมพ์ state JSON แล้วจบ
node server.js --diagnose           # เขียน diagnose.json (อ่านอย่างเดียว) ไว้ดูรูปแบบ log จริง
node --check server.js              # ตรวจ syntax ทุกครั้งหลังแก้ (ทำกับ bin/ao.js และ tools/vendor.js ด้วย)
node tools/vendor.js --check        # ทุกไฟล์ที่ dashboard.html โหลดจาก CDN มีสำเนาใน assets/vendor/npm แล้วหรือยัง
node bin/ao.js --help               # คำสั่งรายงานงานของเครื่องมืออื่น
```

- Node 18 ขึ้นไป **ไม่มี npm dependency และไม่มี build** · `server.js` และ `dashboard.html` เป็นไฟล์เดียวต่อหน้าที่ · ตัวอ่านของแต่ละเครื่องมืออยู่ใน `server.js` เป็นหมวดของตัวเอง
- ฉาก 3D ใช้ Three.js ผ่าน importmap · `dashboard.html` ลิงก์ cdn.jsdelivr.net ไว้ (เปิดแบบไฟล์เดียวหรือ artifact ได้) แต่ตอน server เสิร์ฟหน้า จะเปลี่ยนลิงก์ที่มีสำเนาเป็น `./assets/vendor/npm/...` ให้ใช้ออฟไลน์ได้ · เพิ่ม/เปลี่ยนเวอร์ชันไฟล์จาก CDN แล้วต้องรัน `node tools/vendor.js` (เปลี่ยนเวอร์ชันใช้ `--force`) · ห้ามติดตั้งผ่าน npm · โมเดลและ texture อยู่ใน `assets/` ซึ่ง server เสิร์ฟที่ `/assets/*` เฉพาะนามสกุลใน `ASSET_TYPES`
- ตัวเลือกอื่น: `--port`, `--roots "C:\src;D:\work"` (ค่าเริ่มต้นคือโฟลเดอร์แม่ของ repo นี้), `--project <path>` (ล็อกไว้โปรเจกต์เดียว)
- ค่าตั้งของเครื่อง `~/.agent-office/config.json` → `{ "port", "roots", "project", "lookbackHours" }` (flag และ env มาก่อน)
- env: `AGENT_OFFICE_HOME` (~/.agent-office), `CLAUDE_CONFIG_DIR`, `CODEX_HOME` (~/.codex), `AGENT_OFFICE_ROOTS`, `LOOKBACK_HOURS` (24), `DISPATCH_LOOKBACK_HOURS` (168), `STALE_MINUTES` (20)

## โครงสร้าง

| ไฟล์ | หน้าที่ |
|---|---|
| `server.js` | อ่านไฟล์ในเครื่องแล้วประกอบเป็น state ของแต่ละโปรเจกต์ · `GET /api/projects`, `GET /api/state?project=<path\|auto\|all>[&pin=<path>\|…&hide=<path>\|…]` (`pin` ได้ห้องก่อนแต่ไม่เกิน `maxRooms`, `hide` ตัดออก, คง slot ห้องที่เหลือ), `GET /api/version`, `POST /api/update`, `GET /` เสิร์ฟ dashboard (ฝัง `<meta name="ao-token">`) |
| `dashboard.html` | HTML, CSS, UI และ canvas pixel office · poll `api/state` ทุก 2.5 วิ, `api/projects` ทุก 10 วิ และ `api/version` ตอนโหลด/ทุก 30 นาที · มีแผงเลือกห้อง "ห้องในออฟฟิศ" (เก็บ `ao.rooms` ใน `localStorage` ส่ง `pin`/`hide`) และปุ่ม "อัปเดตใหม่" เมื่อ `installed && updateAvailable` (ยืนยันก่อน `POST /api/update` แล้ว poll รอ `local` เปลี่ยนก่อน reload) · ถ้าเรียก API ไม่ได้จะสลับเป็น DEMO ที่ใช้ข้อมูลจำลอง (ใช้เป็น artifact preview บน claude.ai ได้ด้วย) · โหลดฉาก 3D ผ่าน importmap และ `main.js` |
| `assets/js/office3d/` | `main.js` เริ่มฉากและสลับธีม · `core.js` ดูแล renderer กล้อง การเดิน ตัวละครและป้าย · `theme-modern.js` และ `theme-hell.js` กำหนดผัง แสง และการจัดคนผ่านสัญญาธีมเดียวกัน |
| `assets/` | GLB และ texture ของฉาก 3D (ผลิตด้วย Blender Python) เสิร์ฟผ่าน `GET /assets/*` |
| `start.cmd` | เปิดเบราว์เซอร์แล้วรัน server · ถ้าพอร์ตถูกใช้อยู่จะบอกว่ารันอยู่แล้วและจบ |
| `open.ps1` | สิ่งที่ไอคอน Agent Office บนเดสก์ท็อปรัน: เปิด server จากโฟลเดอร์ของตัวเองถ้ายังไม่รัน รีสตาร์ตถ้า `server.js`/`config.json` ใหม่กว่าตอน server เริ่ม หรือพอร์ตเป็นของ Agent Office ชุดอื่น แล้วเปิด Edge/Chrome `--app` · `-Shortcut` สร้างไอคอนบนเดสก์ท็อปที่ชี้มาที่ไฟล์นี้ (ตัวติดตั้งเรียกให้ · ใน clone รันเองครั้งเดียว) · error แสดงเป็น message box เพราะรันแบบซ่อนหน้าต่าง |
| `start-silent.vbs`, `autostart-on.cmd`, `autostart-off.cmd` | รัน server แบบไม่มีหน้าต่าง · เปิด/ปิดการรันเองตอนเข้า Windows (shortcut ใน Startup ของผู้ใช้) |
| `assets/app/` | PWA: `manifest.json` + ไอคอน · ติดตั้งจาก Chrome/Edge ได้ (ไอคอนติดตั้งในแถบที่อยู่) ไม่มี service worker เพื่อไม่ให้ cache หน้าเก่า |
| `assets/vendor/npm/`, `tools/vendor.js` | สำเนา Three.js r170 + addons ที่ใช้ และฟอนต์ fontsource (โครงเดียวกับ path บน CDN) · สคริปต์คัดลอกตาม import และ `url()` ที่อ้างถึงต่อกัน |
| `bin/ao.js`, `bin/ao.cmd` | คำสั่ง `ao`: `ao run -- <cmd>` ครอบคำสั่งแล้วรายงาน RUNNING → DONE/FAILED ตาม exit code (แตะไฟล์ทุก 30 วิ เป็น heartbeat), `ao report <state>` สำหรับ hook, `ao list` · เพิ่ม `--team <ชื่อทีม>` กับ `run` หรือ `report` เพื่อส่งเข้าห้องทีม · เขียนเฉพาะ `~/.agent-office/runs/<id>.jsonl` และลบไฟล์ที่เก่ากว่า 14 วัน |
| `install.ps1`, `install.sh` | ติดตั้งคำสั่งเดียวจาก GitHub (zip/tarball) ไปที่ `~/.agent-office/app` และเขียน commit SHA ลง `VERSION` · เพิ่ม `ao` (Windows: PATH ของผู้ใช้ · อื่น ๆ: `~/.local/bin`) · รันเองตอนเข้าเครื่อง (Startup / launchd / systemd --user / XDG autostart) · รันซ้ำ = อัปเดต · `-Uninstall` / `--uninstall` · ทดสอบเครื่องตัวเองด้วย `-Source <folder>` + `-NoAutostart -NoPath -NoOpen` และ `AGENT_OFFICE_HOME` ชี้ไป scratch |

ลำดับใน `server.js`: config/helpers → team definitions (`loadTeam`, `pluginDirs`, `loadLanes`) → Claude transcripts (`parseTranscript`, `loadTranscripts`, `leadStatus`) → dispatch (`parseRun`, `loadQuests`) → background workers (`parseWorkerCommand`, `loadBackgroundQuests`) → Codex sessions (`parseCodexSession`, `codexSessions`, `codexQuest`, `codexQuota`) → reports จาก `ao` (`parseReport`, `loadReports`, `reportQuest`) → `collect(ctx)` → project discovery (`listProjects`, `resolveProject`) → version & self-update (`localVersion`, `getVersionInfo`, `handleUpdate`) → entry points (`dashboardHtml` ฝัง `ao-token` และเปลี่ยนลิงก์ CDN เป็นสำเนาในเครื่อง)
`ctx` = `{ root, name, match, cfg, dispatchDir }` ทุกฟังก์ชันที่เกี่ยวกับโปรเจกต์ต้องรับ `ctx` ห้ามกลับไปใช้ค่า global ของโปรเจกต์

## แหล่งข้อมูล → คนในออฟฟิศ

| kind | มาจาก | สถานะ |
|---|---|---|
| `lead` (มงกุฎ, โต๊ะทอง) | `~/.claude/projects/<encoded path>/*.jsonl` ที่ไม่ใช่ sidechain · 1 session = 1 คน · `tool: "Claude Code"` | WORKING (กลางเทิร์น <90 วิ หรือรอ subagent) · `WAIT ×n` (ตอบจบแล้วแต่ worker เบื้องหลังยังรัน) · YOUR TURN · APPROVE? · IDLE · NO LOG |
| `lead` ของ Codex | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` ที่ `source` ไม่ใช่ `exec` (CLI, แอป desktop, IDE) และ `cwd` อยู่ในโปรเจกต์ · อ่านแค่ต้นไฟล์ 512 KB + ท้ายไฟล์ 1 MB เพราะไฟล์ใหญ่ได้หลายสิบ MB · ข้าม thread ที่แอป desktop import มาจากเครื่องมืออื่น (`turn_id` ขึ้นต้น `external-import`) | `task_started` ที่ยังไม่มี `task_complete` = WORKING (มีคำสั่งค้าง <20 นาที, ไม่มี <5 นาที) · YOUR TURN 30 นาทีหลังจบเทิร์น · IDLE |
| `lead` จาก `ao` | `~/.agent-office/runs/*.jsonl` ที่ `role: "lead"` (`ao run --lead` / `ao report --lead`) · รายงานที่มี `team` แสดงเฉพาะในห้องทีมเสมือน | WORKING · YOUR TURN (`waiting`) · LIMIT/FAILED/DENIED · IDLE |
| `subagent` scope `project` / `user` / `plugin` | `<project>/.claude/agents`, `~/.claude/agents`, `<installPath>/agents` ของ plugin จาก `~/.claude/plugins/installed_plugins.json` (ชื่อเป็น `plugin:name`) | WORKING เมื่อ tool_use `Agent`/`Task` ที่มี `subagent_type` ตรงกันยังไม่มี tool_result · DONE 30 นาทีหลังจบ · READY · tokens จับคู่จาก transcript ใน `subagents/` ด้วย prompt 200 ตัวแรก |
| `adhoc` | subagent ที่ไม่มีไฟล์นิยาม (Explore, general-purpose) | แสดงเฉพาะตอนที่ทำงานอยู่ |
| `external` Codex / agy / เครื่องมืออื่น (หูฟัง) | 1 quest ที่ยังไม่มีผู้ทำ = 1 ตัวละคร `ext:q:<quest id>` · `ext:<tool>` แสดง READY เมื่อไม่มีตัวงานของเครื่องมือนั้น · Codex มี `quota` (5 ชม. / รายสัปดาห์) จาก `rate_limits` ล่าสุดของ session ในเครื่อง | working / blocked / stale / queued หรือ done ใน 30 นาทีล่าสุด · ช่องงานอ้างตัวละครสถานะสูงสุดตามลำดับนี้ |
| `external` ลูกทีม `claude -p` (`ext:cp:<session>`) | shell เบื้องหลังของหัวหน้า (คำสั่ง `claude -p` หรือสคริปต์ `.sh/.ps1/…` ที่ครอบไว้) จับคู่กับ transcript ใน `~/.claude/projects` **ทุกโปรเจกต์**: มี session id ในคำสั่ง = resume · ไม่งั้นต้องเริ่มภายใน 60 วิ หลัง shell และ `turnOrigin` ไม่ใช่ `human` · ชื่องานจาก argument แบบ `CMT-gw` ที่พบใน prompt แรก ถ้าไม่มีใช้เวลาเริ่มที่ใกล้สุด · 1 session = 1 คน ชื่อ = ชื่องาน · session ที่ถูกจับคู่ไม่นับเป็นหัวหน้าของโฟลเดอร์ที่มันรัน และไม่ทำให้โฟลเดอร์นั้นเป็นโปรเจกต์ล่าสุดในโหมดอัตโนมัติ | ตาม exit code ของ shell (DONE/FAILED/STOPPED) · shell เดียวรันหลายงาน: งานที่ transcript จบแล้ว = DONE · ไม่มีความเคลื่อนไหว >20 นาที = STALE? · แสดงเป็นคนขณะทำงานและ 30 นาทีหลังจบ |
| quest (ไม่ใช่คน) | `<project>/.tmp/dispatch/<task>/` (brief.md, run.jsonl=codex, run.json=agy/claude -p, run.err, last.md) **และ** Bash `run_in_background` ที่หัวหน้างานรัน `codex exec` / `agy -p` / `claude -p` **และ** session `codex exec` (`cx:`) ที่ไม่ซ้ำกับ quest ข้างต้น (จับคู่ด้วย thread id หรือเวลาเริ่มห่างกันไม่เกิน 2 นาที) **และ** รายงานจาก `ao` (`ao:`) | RUNNING, DONE, LIMIT, FAILED, DENIED, WAITING, STALE? (ไม่มี output >20 นาที), RESUME? (LIMIT ที่นานเกิน 5 ชม.), STOPPED (`ao run` ตายโดยไม่ได้เขียนบรรทัดจบ: pid ไม่อยู่แล้ว) |
| lanes | ตารางแรกที่ header เป็น `\| ช่องงาน \| ผู้ทำหลัก \| …` (หรือ Lane/Primary) ใน `.claude/notes/*.md` → `AGENTS.md` → `CLAUDE.md` → `context/*.md` ของ plugin หรือ `lanesFile` ใน config | จุดสีบอกสถานะของผู้ทำหลักและตัวสำรอง ถ้าผู้ทำหลักติดจะเตือน "หลักติด → ใช้สำรอง" |

- บอลลูนบนหัว: `doing` = `{ mood, text, target }` จาก `activityOf()` แปลง tool ล่าสุด (ข้อความแบบ `describeTool` / `codexToolText`) เป็นประโยคไทย เช่น Read ตอนคำสั่งล่าสุดพูดถึงบั๊ก → "กำลังหาสาเหตุ", Edit → "กำลังแก้โค้ด/แก้บั๊ก", Agent → "กำลังแจกงานให้ …", Bash แยกตามคำสั่ง (เทสต์, build, git, codex exec) · mood `think` วาดเมฆความคิด `say` วาดบอลลูนพูด · `step` = ขั้นที่ agent ตั้ง `in_progress` เองใน `update_plan` (แอป desktop), `TodoWrite`, `TaskCreate/TaskUpdate` หรือ `update_plan` ของ Codex · สถานะอื่นหน้าเว็บเลือกรูปเอง (`bubbleOf`): รอคุณ = ป้าย ! เหลือง, ติด = ระเบิดแดง, เสร็จ = เขียว
- รอบงาน = quest ที่เริ่มภายใน 12 ชม. จาก quest ล่าสุด ที่เก่ากว่านั้นจะอยู่ในกลุ่ม "รอบก่อน" แบบจาง และไม่ถูกนับในสถิติ
- background task: ดึง model (`-m/--model`), effort (`model_reasoning_effort` / `--effort`) และไฟล์ log (`>`, `2>`, `-o`, `<`, `$(cat …)` รวมถึงแทนค่าตัวแปร `d=…`) จากคำสั่ง · ถือว่างานจบเมื่อเจอบรรทัดที่มี shell id พร้อม `status … completed/failed/killed` หรือ `exit code N` หรือเมื่อหัวหน้างานเรียก `KillShell`/`TaskStop`
- config ต่อโปรเจกต์ (ไม่บังคับ): `<project>/.claude/agent-office.json` → `{ "dispatchDir": ".tmp/dispatch", "lanesFile": "..." }`

## กติกา

- **อ่านอย่างเดียว** กับโปรเจกต์, `~/.claude` และ `~/.codex` ห้ามเขียน แก้ หรือลบไฟล์ของโปรเจกต์อื่น (ยกเว้น `diagnose.json` ใน repo นี้) · server ไม่เขียนอะไรเลย · `ao` เขียนได้เฉพาะ `~/.agent-office/runs` · ตัวติดตั้งเขียนได้เฉพาะ `~/.agent-office`, shortcut/launchd/systemd/autostart ของตัวเอง และ PATH ของผู้ใช้
- ไม่มี API ให้เขียนข้อมูลเข้า server (รายงานผ่านไฟล์เท่านั้น) เพื่อไม่ให้หน้าเว็บอื่นในเบราว์เซอร์ยิงข้อมูลปลอมเข้า `127.0.0.1` ได้ · **ข้อยกเว้นเดียว**: `POST /api/update` ที่สั่ง spawn ตัวติดตั้งของ `~/.agent-office/app` ด้วย path และ flag คงที่ (`-NoOpen` / `--no-open`) เท่านั้น (ไม่รับ body และไม่รับ argument จาก request, ถ้ารันจาก git clone ตอบ `409`) และกันเว็บอื่นด้วย 2 ชั้น: ตรวจทั้ง `Host` และ `Origin` ต้องเป็น `127.0.0.1:<port>` หรือ `localhost:<port>` และตรวจ header `X-AO-Token` ด้วย `timingSafeEqual` เทียบกับ token สุ่มต่อการเปิด server ที่ฝังใน `<meta name="ao-token">` ของหน้า dashboard
- listen เฉพาะ `127.0.0.1` ข้อมูลใน transcript เป็นข้อมูลส่วนตัว ห้ามส่งออกนอกเครื่อง · `GET /api/version` เรียกออกนอกเครื่องได้เฉพาะ `GET https://api.github.com/repos/<repo>/commits/<branch>` (cache 30 นาที, ไม่ส่งข้อมูลใด ๆ ในเครื่องออกไป) · `ao` ห้ามเก็บค่าหลัง flag ที่ชื่อมี key/token/secret/pass/auth
- ข้อความจาก log ทุกจุดต้องผ่าน `esc()` ก่อนใส่ลง HTML
- parse ไฟล์ซ้ำเฉพาะเมื่อ mtime หรือขนาดเปลี่ยน (ผ่าน `cached()`) เพราะ poll ถี่
- ตัวติดตั้งหยุดได้เฉพาะ server ที่รันจาก `~/.agent-office/app` (`start-silent.vbs` ส่ง path เต็มของ `server.js` ให้หาเจอ) และลบ shortcut ใน Startup และไอคอนบนเดสก์ท็อปเฉพาะเมื่อชี้มาที่ install นั้น เพราะ `autostart-on.cmd` และ `open.ps1 -Shortcut` ของ git clone ใช้ชื่อ shortcut เดียวกัน · ข้อความในตัวติดตั้งเป็นภาษาอังกฤษ ASCII เพราะ PowerShell 5.1 อ่านไฟล์ UTF-8 ที่ไม่มี BOM เพี้ยน
- UI เป็นภาษาไทย · ป้ายสถานะใช้ตัวอักษรอังกฤษ เพราะฟอนต์ pixel (Press Start 2P) ไม่มีตัวไทย · ฟอนต์มาจาก fontsource (สำเนาใน `assets/vendor/npm/@fontsource`)
- คอมเมนต์อธิบายเฉพาะ "ทำไม" ห้ามใส่ ticket ID, วันที่ หรือประวัติงาน · ห้ามเก็บโค้ดเก่าไว้ในคอมเมนต์
- รายงานผลเป็นภาษาไทย 3 ส่วน: สิ่งที่แก้ / ผลการตรวจ (คำสั่งที่รันจริง) / ข้อจำกัด

## ยังไม่ได้ยืนยันกับข้อมูลจริง (ทำก่อน)

ทั้งหมดนี้เขียนตามรูปแบบที่ Claude Code ใช้ตามปกติ และทดสอบด้วย log จำลองเท่านั้น เพราะเครื่องมือที่สร้างไม่มีสิทธิ์อ่าน `~/.claude`:

1. **background task จริง** ที่หัวหน้างานสั่ง `codex exec` และ `agy -p` เบื้องหลังพร้อมกัน: เจอครบทั้งสองงานพร้อม model และ effort หรือไม่ · พอจบแล้วเปลี่ยนเป็น DONE หรือค้างที่ RUNNING (ให้ดูรูปแบบข้อความแจ้งงานจบใน `noticeShellEnd`) · ดึง shell id จาก tool_result ได้หรือไม่
2. **ทีมกลางจาก plugin**: `installed_plugins.json` มีโครงสร้างที่ `pluginDirs()` อ่านได้หรือไม่ และเห็น `universal-team:*` ครบ 9 ตัวหรือไม่
3. **subagent**: transcript ของ subagent อยู่ใน `<session>/subagents/*.jsonl` หรือเขียนรวมไว้ในไฟล์หลัก (`isSidechain`) · จับคู่ด้วย prompt ได้หรือไม่
4. **โหมดอัตโนมัติ**: session ที่เปิดจากแอป Claude desktop เขียน log ลง `~/.claude/projects` ด้วย `cwd` ที่ถูกต้องหรือไม่
5. **lead** ตอนรอ permission (APPROVE?) และตอนรอ subagent แสดงถูกหรือไม่
6. **Codex**: เทียบกับ log จริงแล้วเฉพาะ `codex exec` และแอป desktop (`originator: "Codex Desktop"`) · CLI แบบ TUI ยังไม่เคยเห็น log จริง · ยังไม่รู้ว่าตอนรออนุมัติคำสั่งบันทึกอะไร (ตอนนี้จะขึ้น WORKING จนครบ 20 นาที)
7. **ตัวติดตั้ง**: `install.ps1` ทดสอบครบ (ติดตั้ง/อัปเดตผ่าน `iex`/ถอน) รวมดาวน์โหลด zip จาก GitHub จริงแล้ว · `install.sh` ทดสอบใน Git Bash เท่านั้น ส่วน launchd / systemd / XDG ยังไม่ได้ลองบน macOS หรือ Linux จริง
8. **Antigravity** ไม่บันทึกโฟลเดอร์งานไว้ใน `brain/<id>/.system_generated/logs/transcript.jsonl` จึงยังไม่อ่านตรง (เห็นเฉพาะงานที่ dispatch หรือรายงานผ่าน `ao`)

วิธีตรวจ: เปิดแดชบอร์ดไว้ข้าง ๆ ขณะทำงานจริง หรือรัน `--diagnose` แล้วอ่าน `diagnose.json`

## งานถัดไป (ยังไม่ได้ทำ ต้องถามผู้ใช้ก่อนเริ่ม)

- **หลายโปรเจกต์พร้อมกันในออฟฟิศเดียว**: ทีมที่รัน 3–4 โปรเจกต์พร้อมกัน แต่ละโปรเจกต์มีหัวหน้า 1 คนกับลูกทีม 4–7 คน (เช่น "ทีมผลิตซีรีย์": หัวหน้า, โครงเรื่อง, บท, วิดีโอ, โพสต์, รวมตอน · "ละครสั้น": หัวหน้า, บท, วิดีโอ, โพสต์ YouTube) ต้องเห็นทุกทีมในหน้าเดียวโดยไม่ต้องสลับโปรเจกต์
  - Server มี `GET /api/state?project=all` แล้ว · โปรเจกต์หรือทีมที่เคลื่อนไหวใน `roomHours` (12 ชม.) มีห้องคงที่ สูงสุด `maxRooms` (8) และรวมโปรเจกต์อัตโนมัติเสมอ · งานหน้าเว็บถัดไปคือใช้ state นี้กับผังทั้งสองธีม รวมชื่อ สี สถิติ และช่องงานรายห้อง
  - รองรับ 30–50 ตัวละครพร้อมกัน: ป้ายชื่อต้องไม่ซ้อนกัน (ยุบเป็นตัวเลขหรือแสดงเฉพาะที่ซูม/สถานะสำคัญ) · สถิติแถบหัวรวมทุกโปรเจกต์และแยกต่อโปรเจกต์
  - ห้อง bake ปัจจุบันมี 14 โต๊ะ ไม่พอ ต้องเลือกระหว่างขยายผัง/หลายชั้น หรือจัดโต๊ะแบบ procedural ต่อโซน
  - ตัวอย่างอ้างอิง: เพื่อนของผู้ใช้ทำแดชบอร์ดของตัวเองไว้แล้ว เป็นห้องเดียวแบ่งโซนตาม "กิลด์" (Shopee / Series / Short Film) มีห้องหัวหน้าใหญ่ เลขา และมุมพักผ่อน ใช้เป็นแนวคิดได้ แต่ห้ามลอกหน้าตา
  - OpenBot ส่งรายงานผ่าน `ao report --team <ชื่อทีม>` ได้แล้ว โดยมี path `team:<ชื่อทีม>` และรายงานด้วย ID แยกกันสำหรับแต่ละคน · งานต่อยอดคือตัวอ่านกลุ่ม/agent/สถานะของ OpenBot จากข้อมูลในเครื่อง
- ตัวอ่านเฉพาะของ OpenCode, Cursor CLI, Cline, Gemini CLI ฯลฯ (เขียนเมื่อมี log จริงให้ทดสอบ ระหว่างนี้ใช้ `ao`)
- ดูทีมข้ามเครื่อง (เครื่องหนึ่งเป็นศูนย์กลาง เครื่องอื่นส่งเฉพาะสรุปสถานะผ่าน LAN/Tailscale พร้อมรหัสลับ) ขัดกับกฎ listen `127.0.0.1` ต้องให้ผู้ใช้ตัดสินก่อน
- ปุ่มแจกงานหรือ resume จากหน้าแดชบอร์ด (สั่ง `codex exec resume`, `agy --conversation`, `claude --resume`) ต้องผ่านการยืนยันก่อนรันทุกครั้ง
- เกจโควตาในฉาก/แถบหัว: Codex มีข้อมูลจริงแล้ว (แสดงในแผงรายละเอียดของ Codex) · Claude Code ยังไม่มีแหล่งข้อมูล
- เปลี่ยนจาก polling เป็น SSE หรือ `fs.watch` ถ้าเริ่มกินเครื่อง
- ตาราง `PRICING` ใน `server.js` เป็นราคาประมาณ ควรอัปเดตให้ตรงราคาปัจจุบัน
- แผง "สกิลของทีม": อ่าน `.claude/skills` ของโปรเจกต์ `~/.claude/skills` และ `skills/` ของ plugin แล้วไฮไลต์สกิลที่หัวหน้างานกำลังใช้ (ดูจาก tool_use `Skill` ใน transcript)
