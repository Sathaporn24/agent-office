#!/usr/bin/env node
/*
 * Agent Office — one shared dashboard for every project. No dependencies, Node 18+.
 *
 *   node C:\src\agent-office\server.js          then open http://localhost:4317
 *   (or double-click start.cmd)
 *
 * The page follows whichever project you worked in last ("อัตโนมัติ"), or the one you pick.
 * Each project's team is built from what exists on disk:
 *   - Lead:          Claude Code sessions of that project       (~/.claude/projects/<encoded path>/*.jsonl)
 *                    and interactive Codex sessions (CLI, desktop app, IDE) (~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl)
 *   - Project team:  <project>/.claude/agents/*.md
 *   - Personal team: ~/.claude/agents/*.md
 *   - Plugin team:   agents of installed Claude Code plugins (e.g. universal-team:*)
 *   - External:      one worker per run, with a READY seat when an installed tool has no visible work
 *                    (<project>/.tmp/dispatch/<task>/, Bash background tasks started by the lead, `codex exec` sessions)
 *                    and any other tool that reports through `ao run` / `ao report` (~/.agent-office/runs/*.jsonl)
 *   - Lanes:         a markdown table with columns "ช่องงาน | ผู้ทำหลัก | สำรอง" (or Lane | Primary | Backup)
 *                    in .claude/notes/*.md, AGENTS.md, CLAUDE.md or a plugin's context/*.md
 * Optional per-project overrides in <project>/.claude/agent-office.json:
 *   { "dispatchDir": ".tmp/dispatch", "lanesFile": ".claude/notes/team.md" }
 * Optional per-user settings in ~/.agent-office/config.json: { "port": 4317, "roots": ["C:\\src"], "lookbackHours": 24, "roomHours": 12, "maxRooms": 8 }
 *
 * Flags: --port 4317  --roots "C:\src;D:\work"  --project <path> (pin one project)  --once  --diagnose
 * Env:   AGENT_OFFICE_HOME, CLAUDE_CONFIG_DIR, CODEX_HOME, AGENT_OFFICE_ROOTS, LOOKBACK_HOURS (24),
 *        DISPATCH_LOOKBACK_HOURS (168), STALE_MINUTES (20), ROOM_HOURS (12), MAX_ROOMS (8)
 */
const http = require('http');
const https = require('https');
const fs = require('fs');
const path = require('path');
const os = require('os');
const { spawn } = require('child_process');
const { createHash, randomBytes, timingSafeEqual } = require('crypto');

const args = process.argv.slice(2);
const arg = (name, def) => { const i = args.indexOf('--' + name); return i >= 0 && args[i + 1] ? args[i + 1] : def; };

const HOME = os.homedir();
// Per-user home of Agent Office on every OS: config.json, runs/ (reports from `ao`), and app/ when installed by install.ps1/.sh.
const AO_HOME = process.env.AGENT_OFFICE_HOME || path.join(HOME, '.agent-office');
const CONFIG = (() => { try { return JSON.parse(fs.readFileSync(path.join(AO_HOME, 'config.json'), 'utf8')) || {}; } catch { return {}; } })();
const PORT = Number(arg('port', process.env.PORT || CONFIG.port || 4317));
const CLAUDE_DIR = process.env.CLAUDE_CONFIG_DIR || path.join(HOME, '.claude');
const CLAUDE_PROJECTS = path.join(CLAUDE_DIR, 'projects');
const CODEX_DIR = process.env.CODEX_HOME || path.join(HOME, '.codex');
const RUNS_DIR = path.join(AO_HOME, 'runs');
const configRoots = Array.isArray(CONFIG.roots) ? CONFIG.roots.join(';') : CONFIG.roots;
const ROOTS = String(arg('roots', process.env.AGENT_OFFICE_ROOTS || configRoots || path.dirname(__dirname))).split(/[;,]/).map(s => s.trim()).filter(Boolean);
const PINNED = arg('project', CONFIG.project || '');
const LOOKBACK_MS = Number(process.env.LOOKBACK_HOURS || CONFIG.lookbackHours || 24) * 3600e3;
const positiveNumber = (value, fallback) => Number.isFinite(+value) && +value > 0 ? +value : fallback;
const ROOM_HOURS = positiveNumber(process.env.ROOM_HOURS || CONFIG.roomHours, 12);
const MAX_ROOMS = Math.max(1, Math.floor(positiveNumber(process.env.MAX_ROOMS || CONFIG.maxRooms, 8)));
const ROOM_WINDOW_MS = ROOM_HOURS * 3600e3;
const DISCOVERY_MS = Math.max(LOOKBACK_MS, ROOM_WINDOW_MS);
const DISPATCH_LOOKBACK_MS = Number(process.env.DISPATCH_LOOKBACK_HOURS || 168) * 3600e3;
const STALE_MS = Number(process.env.STALE_MINUTES || 20) * 60e3;
const LIMIT_RESET_MS = 5 * 3600e3;   // usage windows reset within ~5h, so an older LIMIT is worth resuming
const RECENT_DONE_MS = 30 * 60e3;    // a finished subagent shows "DONE" this long before going back to "READY"
const LIMIT_RE = /usage limit|rate limit|RESOURCE_EXHAUSTED|\b429\b|quota|try again at/i;

// Approximate API-equivalent prices (USD per 1M tokens) for Claude transcripts; edit as needed.
const PRICING = [
  { match: /opus/i, input: 5, output: 25 },
  { match: /sonnet/i, input: 3, output: 15 },
  { match: /haiku/i, input: 1, output: 5 },
];
const DEFAULT_PRICE = { input: 3, output: 15 };

const priceFor = m => PRICING.find(p => p.match.test(m || '')) || DEFAULT_PRICE;
const costOf = (model, u) => {
  const p = priceFor(model);
  return (u.input * p.input + u.output * p.output + u.cacheWrite * p.input * 1.25 + u.cacheRead * p.input * 0.1) / 1e6;
};
const startOfToday = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d.getTime(); };
const readText = f => { try { return fs.readFileSync(f, 'utf8'); } catch { return ''; } };
const readJson = f => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return null; } };
const exists = f => !!f && fs.existsSync(f);
const mtime = f => { try { return fs.statSync(f).mtimeMs; } catch { return 0; } };
const listDir = (d, opts) => { try { return fs.readdirSync(d, opts); } catch { return []; } };
const clip = (s, n) => { s = String(s || '').replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
const promptKey = s => String(s || '').replace(/\s+/g, ' ').trim().slice(0, 200);
const emptyTokens = () => ({ input: 0, output: 0, cacheRead: 0, cacheWrite: 0 });
const sumTokens = t => t.input + t.output + t.cacheRead + t.cacheWrite;
const addTokens = (a, b) => { for (const k in a) a[k] += b[k] || 0; return a; };
const normPath = p => path.resolve(p).replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();

const cache = new Map();
function cached(key, signature, fn) {
  const c = cache.get(key);
  if (c && c.sig === signature) return c.value;
  const value = fn();
  cache.set(key, { sig: signature, value });
  return value;
}
function fileSignature(file) {
  try {
    const st = fs.statSync(file);
    return st.mtimeMs + ':' + st.size;
  } catch { return ''; }
}
const cachedText = file => cached('text:' + file, fileSignature(file), () => readText(file));
const cachedJson = file => cached('json:' + file, fileSignature(file), () => readJson(file));

// ---------- team definitions ----------
function readAgentFile(file, scope, prefix) {
  const text = readText(file);
  const fm = (text.match(/^---\r?\n([\s\S]*?)\r?\n---/) || [])[1] || '';
  const get = k => ((fm.match(new RegExp('^' + k + ':\\s*(.*)$', 'm')) || [])[1] || '').trim().replace(/^["']|["']$/g, '');
  const tools = get('tools');
  const base = get('name') || path.basename(file, '.md');
  return {
    name: prefix ? `${prefix}:${base}` : base, scope, file,
    model: get('model') || 'inherit', effort: get('effort'),
    tools, readOnly: !!tools && !/\b(Edit|Write|MultiEdit|NotebookEdit)\b/.test(tools),
    description: get('description'),
  };
}
function readAgentDir(dir, scope, prefix) {
  const out = [];
  const walk = d => {
    for (const e of listDir(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) walk(p);
      else if (e.name.endsWith('.md')) out.push(cached(`agent:${scope}:${prefix}:${p}`, fileSignature(p), () => readAgentFile(p, scope, prefix)));
    }
  };
  walk(dir);
  return out;
}

// Installed plugins: installed_plugins.json lists install paths (format differs between versions, so walk it).
function pluginDirs() {
  return cached('plugins', mtime(path.join(CLAUDE_DIR, 'plugins', 'installed_plugins.json')) + ':' + Math.floor(Date.now() / 60e3), () => {
    const found = new Map();
    const add = dir => {
      const manifest = readJson(path.join(dir, '.claude-plugin', 'plugin.json'));
      if (!manifest || !manifest.name) return;
      const prev = found.get(manifest.name);
      if (!prev || mtime(dir) > mtime(prev.dir)) found.set(manifest.name, { name: manifest.name, dir });
    };
    const walkJson = v => {
      if (!v || typeof v !== 'object') return;
      for (const [k, x] of Object.entries(v)) {
        if (k === 'installPath' && typeof x === 'string') add(x); else walkJson(x);
      }
    };
    walkJson(readJson(path.join(CLAUDE_DIR, 'plugins', 'installed_plugins.json')));
    if (!found.size) {
      const scan = (d, depth) => {
        if (depth > 5) return;
        if (exists(path.join(d, '.claude-plugin', 'plugin.json'))) { add(d); return; }
        for (const e of listDir(d, { withFileTypes: true })) if (e.isDirectory()) scan(path.join(d, e.name), depth + 1);
      };
      scan(path.join(CLAUDE_DIR, 'plugins'), 0);
    }
    return [...found.values()];
  });
}

function loadTeam(ctx) {
  const project = readAgentDir(path.join(ctx.root, '.claude', 'agents'), 'project');
  const user = readAgentDir(path.join(CLAUDE_DIR, 'agents'), 'user');
  const plugin = pluginDirs().flatMap(p => readAgentDir(path.join(p.dir, 'agents'), 'plugin', p.name));
  const seen = new Set();
  return [...project, ...user, ...plugin].filter(a => !seen.has(a.name) && seen.add(a.name));
}

function externalTools() {
  const t = [];
  if (exists(CODEX_DIR)) t.push('Codex');
  if (exists(path.join(HOME, '.gemini'))) t.push('agy');
  return t;
}

const LANE_HEAD = /^\|\s*(ช่องงาน|lane|งาน\s*\/\s*ช่อง)\s*\|\s*(ผู้ทำหลัก|primary|owner|หลัก)/i;
function laneFiles(ctx) {
  if (ctx.cfg.lanesFile) return [path.resolve(ctx.root, ctx.cfg.lanesFile)];
  const notes = path.join(ctx.root, '.claude', 'notes');
  return [
    ...listDir(notes).filter(f => f.endsWith('.md')).sort().map(f => path.join(notes, f)),
    path.join(ctx.root, 'AGENTS.md'), path.join(ctx.root, 'CLAUDE.md'),
    ...pluginDirs().flatMap(p => listDir(path.join(p.dir, 'context')).filter(f => f.endsWith('.md')).map(f => path.join(p.dir, 'context', f))),
  ];
}
function loadLanes(ctx, team) {
  const names = team.map(a => a.name).sort((a, b) => b.length - a.length);
  for (const file of laneFiles(ctx)) {
    const lanes = cached(`lanes:${ctx.match}:${file}`, fileSignature(file) + ':' + JSON.stringify(names), () => parseLanes(file, names));
    if (lanes.length) return { file, lanes };
  }
  return { file: '', lanes: [] };
}
function parseLanes(file, names) {
  const lines = cachedText(file).split(/\r?\n/);
  const start = lines.findIndex(l => LANE_HEAD.test(l));
  if (start < 0) return [];
  const actorsIn = cell => {
    const found = [];
    const add = (id, at) => { if (at >= 0 && !found.some(f => f.id === id)) found.push({ id, at }); };
    let rest = cell;
    for (const n of names) {
      const i = rest.indexOf(n);
      if (i >= 0) { add('sa:' + n, i); rest = rest.slice(0, i) + ' '.repeat(n.length) + rest.slice(i + n.length); }
    }
    add('ext:Codex', cell.search(/codex/i));
    add('ext:agy', cell.search(/\bagy\b|antigravity/i));
    add('lead', cell.search(/หัวหน้างาน|\blead\b/i));
    return found.sort((a, b) => a.at - b.at).map(f => f.id);
  };
  const out = [];
  for (const line of lines.slice(start + 2)) {
    if (!line.startsWith('|')) break;
    const cells = line.split('|').slice(1, -1).map(c => c.trim());
    if (cells.length < 2) continue;
    const plain = s => (s || '').replace(/`/g, '').replace(/\*\*/g, '');
    out.push({ lane: plain(cells[0]), primaryText: plain(cells[1]), backupText: plain(cells[2] || '-'),
      primary: actorsIn(cells[1]), backup: actorsIn(cells[2] || '') });
  }
  return out;
}

// ---------- Claude Code transcripts ----------
function textOf(content) {
  if (typeof content === 'string') return content;
  if (Array.isArray(content)) return content.filter(c => c && c.type === 'text').map(c => c.text).join(' ');
  return '';
}
const isDelegation = b => b.name === 'Task' || b.name === 'Agent';
function describeTool(b) {
  const i = b.input || {};
  if (isDelegation(b)) return `${b.name} → ${i.subagent_type || 'general-purpose'}${i.description ? ': ' + i.description : ''}`;
  const target = i.file_path ? path.basename(String(i.file_path).replace(/\\/g, '/'))
    : i.command ? String(i.command).split('\n')[0]
    : i.pattern ? `"${i.pattern}"`
    : i.skill || i.description || i.url || i.query || '';
  return clip(`${b.name}${target ? ' ' + target : ''}`, 80);
}

// What a busy agent is doing, as a short Thai phrase for the bubble over its head. Works on the "Name target" text that
// describeTool / codexToolText produce, so Claude Code, subagents, Codex and dispatch runs all read the same way.
// mood "think" (reading, searching, planning) draws a thought cloud; "say" (changing, running, handing out work) a speech bubble.
const BUG_RE = /bug|บั๊ก|บัค|error|exception|crash|fail|fix|พัง|ไม่ทำงาน|ใช้ไม่ได้|ไม่ขึ้น|ผิดพลาด|ค้าง|ติดอะไร|หาสาเหตุ/i;
const act = (mood, text, target = '') => ({ mood, text, target: clip(String(target || '').replace(/^"|"$/g, ''), 40) });
function bashActivity(cmd) {
  const c = String(cmd).replace(/\brtk\s+/g, '');
  const first = c.replace(/^\s*(?:cd\s+("[^"]+"|'[^']+'|\S+)\s*(?:&&|;)\s*)+/, '');
  if (/\bcodex(?:\.exe|\.cmd)?\s+(?:exec|e|review)\b/.test(c)) return act('say', 'กำลังแจกงานให้ Codex');
  if (/\bagy(?:\.exe|\.cmd)?\s/.test(c)) return act('say', 'กำลังแจกงานให้ agy');
  if (/\bclaude(?:\.exe|\.cmd)?\s+(?:[^|;&]*\s)?(?:-p|--print)\b/.test(c)) return act('say', 'กำลังแจกงานให้ claude -p');
  if (/\bgit\s+(?:commit|push|tag)\b/.test(c)) return act('say', 'กำลัง commit / push');
  if (/\bgit\s+(?:diff|log|status|show|blame|fetch)\b/.test(c)) return act('think', 'กำลังดูประวัติ git');
  if (/\bgit\s+(?:merge|rebase|reset|checkout|switch|pull|stash|branch)\b/.test(c)) return act('say', 'กำลังจัดการ branch');
  if (/^(?:grep|rg|find|ls|cat|head|tail|sed\s+-n|wc|type|dir|Get-Content|Get-ChildItem|Select-String)\b/i.test(first)) return act('think', 'กำลังอ่านไฟล์');
  if (/\b(?:test|tests|jest|vitest|pytest|playwright|rspec|phpunit|mocha)\b/.test(c)) return act('say', 'กำลังรันเทสต์');
  if (/\b(?:build|tsc|lint|eslint|prettier|typecheck|clippy)\b|--check\b|\bcargo\s+check\b/.test(c)) return act('say', 'กำลังตรวจ build');
  if (/\b(?:npm|pnpm|yarn|bun|pip|composer)\s+(?:i|install|add)\b|\bwinget\s+install\b/.test(c)) return act('say', 'กำลังติดตั้งแพ็กเกจ');
  if (/\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:dev|start|serve)\b/.test(c)) return act('say', 'กำลังเปิด server');
  if (/\bgh\s+(?:pr|issue|run|repo)\b/.test(c)) return act('think', 'กำลังดูงานบน GitHub');
  if (/\b(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod|irm)\b/i.test(c)) return act('think', 'กำลังเรียกข้อมูลจากเว็บ');
  if (/\b(?:mkdir|cp|mv|rm|Copy-Item|Move-Item|Remove-Item|New-Item)\b/.test(c)) return act('say', 'กำลังจัดไฟล์');
  return act('say', 'กำลังรันคำสั่ง');
}
const SKILL_ACTS = [
  [/ticket-fix|debug|bug/i, 'think', 'กำลังไล่หาบั๊ก'], [/qa|review|audit|security/i, 'think', 'กำลังตรวจงาน'],
  [/commit/i, 'say', 'กำลังเขียนข้อความ commit'], [/plan|orchestrat|design|requirement|proposal/i, 'think', 'กำลังวางแผนงาน'],
  [/test/i, 'say', 'กำลังเขียนเทสต์'], [/manual|doc|handoff/i, 'say', 'กำลังทำเอกสาร'],
];
function activityOf(text, bug) {
  const m = String(text || '').match(/^(\S+)\s*([\s\S]*)$/);
  if (!m) return null;
  const [, name, rest] = m;
  if (name === 'Agent' || name === 'Task') {
    const d = rest.match(/→\s*(\S+?)(?::\s+([\s\S]*))?$/);
    return act('say', `กำลังแจกงานให้ ${d ? d[1].trim().replace(/^[\w-]+:/, '') : 'ลูกทีม'}`, d && d[2]);
  }
  if (/^(Read|NotebookRead|Glob|LS|ToolSearch)$/.test(name)) return act('think', bug ? 'กำลังหาสาเหตุ' : 'กำลังอ่านโค้ด', rest);
  if (name === 'Grep') return act('think', bug ? 'กำลังหาสาเหตุ' : 'กำลังค้นในโค้ด', rest);
  if (/^(Edit|MultiEdit|NotebookEdit|apply_patch)$/.test(name)) return act('say', bug ? 'กำลังแก้บั๊ก' : 'กำลังแก้โค้ด', rest);
  if (name === 'Write') return act('say', 'กำลังเขียนไฟล์', rest);
  if (name === 'Bash' || name === 'PowerShell') return bashActivity(rest);
  if (/^(WebSearch|WebFetch)$/.test(name)) return act('think', 'กำลังค้นข้อมูลบนเว็บ', rest);
  if (/^(TodoWrite|TaskCreate|TaskUpdate|TaskList|EnterPlanMode|ExitPlanMode|update_plan|mcp__ccd_turn__update_plan)$/.test(name)) return act('think', 'กำลังวางแผนงาน');
  if (name === 'AskUserQuestion') return act('say', 'มีคำถามถึงคุณ');
  if (name === 'Skill') {
    const hit = SKILL_ACTS.find(([re]) => re.test(rest));
    return hit ? act(hit[1], hit[2]) : act('think', 'กำลังเปิดคู่มือสกิล', rest.replace(/^[\w-]+:/, ''));
  }
  if (/^(KillShell|KillBash|TaskStop)$/.test(name)) return act('say', 'กำลังหยุดงานที่ค้าง');
  if (/^(BashOutput|TaskOutput|Monitor)$/.test(name)) return act('think', 'กำลังเช็กงานเบื้องหลัง');
  if (/^mcp__(Claude_Browser|claude-in-chrome)__/.test(name)) return act('say', 'กำลังลองในเบราว์เซอร์');
  if (name === 'mcp__ccd_turn__wrap_up') return act('say', 'กำลังสรุปงาน');
  if (/^mcp__claude-artifacts__/.test(name)) return act('say', 'กำลังทำหน้าเว็บ artifact');
  if (/^mcp__/.test(name)) return act('say', 'กำลังใช้ ' + name.split('__').pop().replace(/_/g, ' '));
  return act('say', 'กำลังทำงาน', name);
}
// The step an agent marked in progress in its own task list (desktop app update_plan, TodoWrite, TaskCreate/TaskUpdate).
function trackPlan(s, b, ts) {
  const i = b.input || {};
  const set = list => { s.plan = list; s.planAt = ts; };
  if (b.name === 'mcp__ccd_turn__update_plan') {
    const plan = (s.plan || []).map(x => ({ ...x }));
    if (Array.isArray(i.items)) return set(i.items.map(x => ({ text: String(x.content || ''), status: x.status })));
    const cur = plan.findIndex(x => x.status === 'in_progress');
    if (i.advance && cur >= 0) { plan[cur].status = 'completed'; const nx = plan.findIndex((x, k) => k > cur && x.status === 'pending'); if (nx >= 0) plan[nx].status = 'in_progress'; }
    for (const n of i.done || []) if (plan[n - 1]) plan[n - 1].status = 'completed';
    if (i.start && plan[i.start - 1]) { plan.forEach(x => { if (x.status === 'in_progress') x.status = 'pending'; }); plan[i.start - 1].status = 'in_progress'; }
    return set(plan);
  }
  // wrap_up checks off the whole list in the desktop app.
  if (b.name === 'mcp__ccd_turn__wrap_up') return set((s.plan || []).map(x => ({ ...x, status: 'completed' })));
  if (b.name === 'TodoWrite' && Array.isArray(i.todos)) return set(i.todos.map(t => ({ text: String(t.activeForm || t.content || ''), status: t.status })));
  // TaskCreate ids are handed out in order (#1, #2, …) within a session.
  if (b.name === 'TaskCreate') return set([...(s.plan || []), { id: String((s.plan || []).length + 1), text: String(i.activeForm || i.subject || ''), status: 'pending' }]);
  if (b.name === 'TaskUpdate') {
    return set((s.plan || []).map(x => x.id === String(i.taskId) ? { ...x, status: i.status || x.status, text: String(i.activeForm || i.subject || x.text) } : x));
  }
}
const currentStep = plan => { const x = (plan || []).find(p => p.status === 'in_progress'); return x ? clip(x.text, 70) : ''; };
// The desktop app wraps pasted text in <pasted_content id="…">…</pasted_content>; what is inside is still the user's prompt.
const PASTED = /<\/?pasted_content\b[^>]*>/g;
const promptText = t => String(t || '').replace(PASTED, ' ').trim();
function isHumanPrompt(e) {
  if (e.type !== 'user' || e.isMeta) return false;
  const c = e.message && e.message.content;
  if (Array.isArray(c) && c.some(x => x && x.type === 'tool_result')) return false;
  const t = promptText(textOf(c));
  return t && !t.startsWith('<') && !t.startsWith('Caveat:');
}

// A background shell finishes when a later line mentions its id together with a final status
// (task notifications, BashOutput/TaskOutput results); the exact wording differs between versions.
function noticeShellEnd(shells, line, e) {
  for (const sh of shells) {
    if (sh.end || !sh.shellId || !line.includes(sh.shellId)) continue;
    if (e.type === 'assistant') continue;
    const st = line.match(/status\W{0,4}(completed|failed|killed|stopped|cancelled|error)/i);
    const ex = line.match(/exit(?:ed)?(?:\s+with)?\s*code\W{0,4}(-?\d+)/i);
    if (!st && !ex) continue;
    sh.end = e.timestamp ? Date.parse(e.timestamp) : Date.now();
    sh.exit = ex ? Number(ex[1]) : /completed/i.test(st[1]) ? 0 : 1;
    sh.killed = !!st && /killed|stopped|cancelled/i.test(st[1]);
  }
}

const WORKER_CLI = [
  { tool: 'Codex', re: /\bcodex(?:\.exe|\.cmd)?\s+(?:exec|e|review)\b/ },
  { tool: 'agy', re: /\bagy(?:\.exe|\.cmd)?\s/ },
  { tool: 'claude -p', re: /\bclaude(?:\.exe|\.cmd)?\s+(?:[^|;&]*\s)?(?:-p|--print)\b/ },
];
function toLocalPath(p) {
  p = p.replace(/^["']|["']$/g, '');
  if (process.platform === 'win32') { const m = p.match(/^\/([a-zA-Z])\/(.*)$/); if (m) p = `${m[1]}:/${m[2]}`; }
  return p;
}
// Pull tool, model, effort and log files out of a background `codex exec` / `agy -p` / `claude -p` command.
function parseWorkerCommand(sh) {
  const cmd = sh.command;
  const cli = WORKER_CLI.find(c => c.re.test(cmd));
  if (!cli) return null;
  const vars = {};
  for (const m of cmd.matchAll(/(?:^|[\s;&(])([A-Za-z_]\w*)=("[^"]*"|'[^']*'|[^\s;&|]+)/g)) vars[m[1]] = m[2].replace(/^["']|["']$/g, '');
  const sub = v => v.replace(/\$\{?([A-Za-z_]\w*)\}?/g, (_, k) => vars[k] ?? '');
  const cdm = cmd.match(/\bcd\s+("[^"]+"|'[^']+'|[^\s;&|]+)/);
  const base = cdm ? toLocalPath(sub(cdm[1])) : (sh.cwd || process.cwd());
  const abs = p => p ? path.resolve(base, toLocalPath(sub(p))) : undefined;
  const grab = re => { const m = cmd.match(re); return m ? m[1] : undefined; };
  const out = grab(/(?<![2&\d])>\s*("[^"]+"|'[^']+'|[^\s;&|]+)/);
  const err = grab(/2>\s*("[^"]+"|'[^']+'|[^\s;&|]+)/);
  const last = grab(/(?:\s-o|--output-last-message)\s+("[^"]+"|'[^']+'|[^\s;&|]+)/);
  const brief = grab(/<\s*("[^"]+"|'[^']+'|[^\s;&|]+)/) || grab(/\$\(cat\s+("[^"]+"|'[^']+'|[^\s)]+)\)/);
  const model = grab(/(?:\s-m|--model)\s+["']?([\w.:-]+)/);
  const effort = grab(/model_reasoning_effort\W{1,3}(\w+)/) || grab(/--effort\s+(\w+)/);
  const F = { 'brief.md': abs(brief), 'last.md': abs(last), 'run.err': abs(err) };
  const outAbs = abs(out);
  if (outAbs) F[/\.jsonl$/i.test(outAbs) ? 'run.jsonl' : 'run.json'] = outAbs;
  const dir = outAbs ? path.dirname(outAbs) : F['brief.md'] ? path.dirname(F['brief.md']) : '';
  return { tool: cli.tool, model, effort, F, dir };
}

function parseTranscript(file) {
  const s = {
    file, sidechain: /[\\/]subagents[\\/]/.test(file), cwd: '', branch: '', title: '', summary: '', firstPrompt: '',
    model: '', lastActivity: 0, lastTool: '', lastKind: '', messages: 0, sessionId: path.basename(file, '.jsonl'),
    lastPrompt: '', promptAt: 0, started: 0, origin: '', activity: null, plan: [], planAt: 0, step: '',
    tokens: emptyTokens(), tokensToday: 0, cost: 0, costToday: 0, events: [], delegations: [], shells: [], ended: false,
  };
  const usageById = new Map(), openCalls = new Map(), openShells = new Map();
  let sidechainLines = 0, mainLines = 0;
  for (const line of readText(file).split('\n')) {
    if (!line.trim()) continue;
    let e; try { e = JSON.parse(line); } catch { continue; }
    if (e.type === 'summary' && e.summary) { s.summary = e.summary; continue; }
    if (s.shells.length) noticeShellEnd(s.shells, line, e);
    if (e.type !== 'user' && e.type !== 'assistant') continue;
    if (e.isSidechain) sidechainLines++; else mainLines++;
    // Older Claude Code versions wrote subagent turns inline; keep them out of the lead's numbers.
    if (e.isSidechain && !s.sidechain && mainLines > 0) continue;
    if (e.cwd) s.cwd = e.cwd;
    if (e.gitBranch) s.branch = e.gitBranch;
    const ts = e.timestamp ? Date.parse(e.timestamp) : 0;
    if (ts) { s.lastActivity = Math.max(s.lastActivity, ts); if (!s.started) s.started = ts; }
    s.messages++;
    const m = e.message || {};
    if (e.type === 'user') {
      const content = Array.isArray(m.content) ? m.content : [];
      for (const r of content.filter(x => x && x.type === 'tool_result')) {
        const d = openCalls.get(r.tool_use_id);
        if (d) { d.end = ts; d.error = !!r.is_error; openCalls.delete(r.tool_use_id); }
        const sh = openShells.get(r.tool_use_id);
        if (sh) {
          const txt = typeof r.content === 'string' ? r.content : textOf(r.content);
          const id = txt.match(/\bID[:\s]+([\w-]{4,})/i) || txt.match(/\b(b[a-z0-9]{5,}|bash_\d+|shell_\d+)\b/);
          if (id) sh.shellId = id[1];
          if (r.is_error) { sh.end = ts; sh.exit = -1; }
          openShells.delete(r.tool_use_id);
        }
      }
      if (e.isMeta) continue; // task notifications and reminders are not a turn of the conversation
      if (isHumanPrompt(e) || (!s.firstPrompt && typeof m.content === 'string')) {
        const t = promptText(textOf(m.content));
        if (!s.firstPrompt) s.firstPrompt = t;
        if (!s.origin && e.turnOrigin) s.origin = e.turnOrigin;
        if (!s.title) s.title = clip(t, 90);
        s.lastPrompt = t; s.promptAt = ts; s.activity = act('think', 'กำลังอ่านคำสั่ง');
        s.events.push({ t: ts, text: 'คุณสั่ง: ' + clip(t, 70) });
        s.lastKind = 'prompt';
      } else s.lastKind = 'tool_result';
      continue;
    }
    if (m.model && m.model !== '<synthetic>') s.model = m.model;
    if (m.usage) {
      usageById.set(m.id || e.uuid, { ts, model: m.model, u: {
        input: m.usage.input_tokens || 0, output: m.usage.output_tokens || 0,
        cacheRead: m.usage.cache_read_input_tokens || 0, cacheWrite: m.usage.cache_creation_input_tokens || 0 } });
    }
    const tools = (Array.isArray(m.content) ? m.content : []).filter(b => b && b.type === 'tool_use');
    for (const b of tools) {
      s.lastTool = describeTool(b);
      s.activity = activityOf(s.lastTool, BUG_RE.test(s.lastPrompt || s.firstPrompt));
      trackPlan(s, b, ts);
      s.events.push({ t: ts, text: s.lastTool });
      if (b.name === 'Bash' && b.input && b.input.run_in_background) {
        const sh = { toolUseId: b.id, command: String(b.input.command || ''), description: b.input.description || '',
          cwd: e.cwd || s.cwd, start: ts, shellId: '', end: 0, exit: null, killed: false };
        s.shells.push(sh); openShells.set(b.id, sh);
      }
      if (/^(KillShell|KillBash|TaskStop)$/.test(b.name)) {
        const target = b.input && (b.input.shell_id || b.input.bash_id || b.input.task_id || b.input.id);
        const sh = s.shells.find(x => x.shellId && x.shellId === target);
        if (sh && !sh.end) { sh.end = ts; sh.killed = true; }
      }
      if (isDelegation(b)) {
        const i = b.input || {};
        const d = { toolUseId: b.id, type: i.subagent_type || 'general-purpose', description: i.description || '',
          promptKey: promptKey(i.prompt), start: ts, end: 0, error: false, background: !!i.run_in_background };
        s.delegations.push(d); openCalls.set(b.id, d);
      }
    }
    s.lastKind = tools.length ? 'tool_use' : 'text';
    if (!tools.length && m.stop_reason === 'end_turn') s.events.push({ t: ts, text: 'ตอบเสร็จ · รอคุณ' });
  }
  s.ended = s.lastKind === 'text';
  // A list left over from an earlier request does not describe the current one.
  s.step = s.planAt >= s.promptAt ? currentStep(s.plan) : '';
  if (sidechainLines && !mainLines) s.sidechain = true;
  const today = startOfToday();
  for (const { ts, model, u } of usageById.values()) {
    addTokens(s.tokens, u);
    const c = costOf(model || s.model, u);
    s.cost += c;
    if (ts >= today) { s.tokensToday += sumTokens(u); s.costToday += c; }
  }
  s.title = s.summary || s.title || 'Claude Code session';
  s.events = s.events.slice(-40);
  return s;
}

function walkJsonl(dir, out = []) {
  let list; try { list = fs.readdirSync(dir, { withFileTypes: true }); } catch { return out; }
  for (const d of list) {
    const p = path.join(dir, d.name);
    if (d.isDirectory()) walkJsonl(p, out); else if (d.name.endsWith('.jsonl')) out.push(p);
  }
  return out;
}
function loadTranscripts(ctx, now) {
  const encoded = ctx.match.replace(/[^a-z0-9]/g, '-');
  let dirs; try { dirs = fs.readdirSync(CLAUDE_PROJECTS); } catch { return []; }
  const out = [];
  for (const name of dirs) {
    const n = name.toLowerCase();
    if (n !== encoded && !n.startsWith(encoded + '-')) continue;
    for (const file of walkJsonl(path.join(CLAUDE_PROJECTS, name))) {
      let st; try { st = fs.statSync(file); } catch { continue; }
      if (now - st.mtimeMs > LOOKBACK_MS) continue;
      const s = cached(file, st.mtimeMs + ':' + st.size, () => parseTranscript(file));
      if (!s.lastActivity) continue;
      const cwd = (s.cwd || '').toLowerCase().replace(/\\/g, '/');
      if (cwd && cwd !== ctx.match && !cwd.startsWith(ctx.match + '/')) continue;
      out.push(s);
    }
  }
  return out;
}

function leadStatus(s, now) {
  const age = now - s.lastActivity;
  const midTurn = s.lastKind === 'tool_use' || s.lastKind === 'tool_result' || s.lastKind === 'prompt';
  const waitingOnAgent = s.delegations.some(d => !d.end && !d.background);
  if (midTurn && (age < 90e3 || (waitingOnAgent && age < STALE_MS))) return ['working', 'WORKING'];
  if (midTurn) return age < STALE_MS ? ['waiting', 'APPROVE?'] : ['idle', 'IDLE'];
  return age < 30 * 60e3 ? ['waiting', 'YOUR TURN'] : ['idle', 'IDLE'];
}

// ---------- .tmp/dispatch ----------
function stripShell(cmd) {
  const m = String(cmd).match(/-Command\s+["'](.*)["']\s*$/s);
  return clip((m ? m[1] : cmd).replace(/\\"/g, '"'), 80);
}
const RUN_FILES = ['brief.md', 'run.jsonl', 'run.json', 'run.err', 'last.md'];
function parseDispatch(dir) {
  const F = {};
  for (const n of RUN_FILES) F[n] = path.join(dir, n);
  const w = parseRun(path.basename(dir), F);
  w.dir = dir;
  return w;
}
// F maps the dispatch file names to real paths (or undefined when a run has no such file).
function parseRun(name, F) {
  const f = n => F[n];
  const has = n => !!F[n] && fs.existsSync(F[n]);
  const brief = readText(f('brief.md'));
  const firstLine = (brief.split('\n').find(l => l.trim()) || '').replace(/^#+\s*/, '');
  const titleMatch = firstLine.match(/^[A-Z]\d+\s*:\s*(.*)$/);
  const w = {
    id: 'dp:' + name, task: name, title: clip(titleMatch ? titleMatch[1] : firstLine || name, 90),
    tool: '-', resume: '', lastTool: '', lastActivity: 0, error: '', retryAt: '', summary: '', denied: '',
    tokens: emptyTokens(), cost: 0, events: [],
  };
  const logs = ['run.jsonl', 'run.json', 'run.err'].filter(n => has(n));
  w.lastActivity = Math.max(0, ...logs.map(n => mtime(f(n))));
  w.started = mtime(f('brief.md'));
  let finished = false, failed = false;
  let limitText = readText(f('run.err'));

  if (has('run.jsonl')) {
    w.tool = 'Codex';
    for (const line of readText(f('run.jsonl')).split('\n')) {
      if (!line.startsWith('{')) continue;
      let e; try { e = JSON.parse(line); } catch { continue; }
      if (e.thread_id) w.resume = e.thread_id;
      if (e.usage) {
        const cachedIn = e.usage.cached_input_tokens || 0;
        w.tokens.input += (e.usage.input_tokens || 0) - cachedIn;
        w.tokens.cacheRead += cachedIn;
        w.tokens.output += e.usage.output_tokens || 0;
      }
      if (e.type === 'turn.completed') finished = true;
      if (e.type === 'turn.failed' || e.type === 'error') {
        failed = true;
        const msg = e.message || (e.error && e.error.message) || '';
        limitText += '\n' + msg;
        w.error = clip(msg, 160);
        const retry = msg.match(/try again at ([^.]+)/i);
        if (retry) w.retryAt = retry[1].trim();
      }
      const it = e.item;
      if (e.type === 'item.started' && it) {
        if (it.type === 'command_execution') w.lastTool = 'Bash ' + stripShell(it.command);
        else if (it.type === 'file_change') w.lastTool = 'Edit ' + (it.changes || []).map(c => path.basename(String(c.path).replace(/\\/g, '/'))).join(', ');
        else if (it.type) w.lastTool = it.type;
        if (it.type === 'file_change') w.events.push({ text: clip(w.lastTool, 80) });
      }
      if (e.type === 'item.completed' && it && it.type === 'agent_message') w.events.push({ text: '“' + clip(it.text, 90) + '”' });
    }
  } else if (has('run.json')) {
    const raw = readText(f('run.json')).trim();
    let j = null; try { j = JSON.parse(raw); } catch { /* still streaming */ }
    if (j) {
      w.tool = j.conversation_id ? 'agy' : 'claude -p';
      w.resume = j.conversation_id || j.session_id || '';
      const u = j.usage || {};
      w.tokens.input = u.input_tokens || 0;
      w.tokens.output = (u.output_tokens || 0) + (u.thinking_tokens || 0);
      w.tokens.cacheRead = u.cache_read_tokens || u.cache_read_input_tokens || 0;
      w.tokens.cacheWrite = u.cache_creation_input_tokens || 0;
      if (j.total_cost_usd) w.cost = j.total_cost_usd;
      finished = j.status === 'SUCCESS' || j.type === 'result';
      failed = j.is_error === true || (!!j.status && j.status !== 'SUCCESS');
      if (j.denied_actions && j.denied_actions.length) w.denied = j.denied_actions.map(d => d.display_name || d.action).join(', ');
      w.summary = clip(j.result || j.response || '', 300);
      if (failed) limitText += '\n' + raw.slice(0, 2000);
    } else if (raw) w.tool = raw.includes('conversation_id') ? 'agy' : 'claude -p';
  }
  if (!w.summary) w.summary = clip(readText(f('last.md')), 300);
  const errText = readText(f('run.err')).trim();
  if (!w.error && errText && (failed || LIMIT_RE.test(errText))) w.error = clip(errText.split('\n').slice(-3).join(' '), 160);
  if (w.denied && !w.summary && !w.error) w.error = `ถูกปฏิเสธสิทธิ์: ${w.denied}`;

  if (LIMIT_RE.test(limitText)) w.label = 'LIMIT';
  else if (failed) w.label = 'FAILED';
  else if (finished && w.denied && !w.summary) w.label = 'DENIED';
  else if (finished) w.label = 'DONE';
  else if (!w.lastActivity) w.label = 'QUEUED';
  else w.label = 'RUNNING';
  if (!w.lastActivity) w.lastActivity = w.started;
  return w;
}
const QUEST_STATUS = { STOPPED: 'stale', RUNNING: 'working', 'STALE?': 'stale', 'RESUME?': 'stale', LIMIT: 'blocked', FAILED: 'blocked', DENIED: 'blocked', DONE: 'done', QUEUED: 'queued', WAITING: 'blocked' };
function loadQuests(ctx, now) {
  let dirs; try { dirs = fs.readdirSync(ctx.dispatchDir, { withFileTypes: true }).filter(d => d.isDirectory()); } catch { return []; }
  return dirs.map(d => {
    const dir = path.join(ctx.dispatchDir, d.name);
    const sig = RUN_FILES.map(n => fileSignature(path.join(dir, n))).join(';');
    const w = cached(dir, sig, () => parseDispatch(dir));
    let label = w.label;
    if (label === 'RUNNING' && now - w.lastActivity > STALE_MS) label = 'STALE?';  // background twins are relabelled later
    if (label === 'LIMIT' && now - w.lastActivity > LIMIT_RESET_MS) label = 'RESUME?';
    const archived = now - w.lastActivity > DISPATCH_LOOKBACK_MS;
    const events = [{ t: w.started, text: `แจกงาน → ${w.tool}` },
      ...w.events.slice(-10).map(e => ({ t: w.lastActivity, text: e.text }))];
    if (label !== 'RUNNING') events.push({ t: w.lastActivity, text: label === 'DONE' ? 'ส่งงานแล้ว ✓'
      : w.retryAt ? `${label} · ลองใหม่ได้ ${w.retryAt}` : `${label}${w.error ? ': ' + clip(w.error, 90) : ''}` });
    return { ...w, events, label, status: QUEST_STATUS[label], archived };
  }).sort((a, b) => a.task.localeCompare(b.task));
}

// ---------- background workers started by the lead (Bash run_in_background) ----------
function shellLabel(sh, logLabel, now) {
  if (logLabel && !['RUNNING', 'QUEUED'].includes(logLabel)) return logLabel;
  if (sh.end) return sh.killed ? 'STOPPED' : sh.exit === 0 ? 'DONE' : 'FAILED';
  return now - sh.start > 6 * 3600e3 ? 'STALE?' : 'RUNNING';
}
// A `claude -p` run, often hidden behind a wrapper script and run in another repo, writes its own transcript under the
// folder it ran in. It is the lead's worker there, not a lead of that folder, so it is matched back to the lead's shell.
const SESSION_ID_RE = /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi;
const SCRIPT_RE = /\.(?:sh|ps1|cmd|bat|py|js|mjs)\b/i;
const WORKER_START_MS = 60e3;
function claudeSessions(now) {
  const files = cached('claude-files', Math.floor(now / 30e3), () => walkJsonl(CLAUDE_PROJECTS).filter(f => !/[\\/]subagents[\\/]/.test(f)));
  const out = [];
  for (const file of files) {
    let st; try { st = fs.statSync(file); } catch { continue; }
    if (now - st.mtimeMs > LOOKBACK_MS) continue;
    const s = cached(file, st.mtimeMs + ':' + st.size, () => parseTranscript(file));
    if (!s.sidechain && s.started) out.push(s);
  }
  return out;
}
// Arguments that look like task ids (CMT-gw, a4-T5, FIX3-svc): they name the run and appear in its brief.
function taskNames(cmd) {
  const words = String(cmd).match(/(?<![\w/\\.$:-])[A-Za-z][\w.]*-[\w.-]+/g) || [];
  return [...new Set(words.filter(w => /\d|[A-Z]/.test(w) && !/^[0-9a-f]{8}-/i.test(w)))];
}
// lead shell -> the claude -p sessions it started. A session id in the command is a resumed run. Otherwise the session
// must start within a minute of the shell and not be typed by a person; a task id from the command that appears in the
// session's first prompt decides between runs that started together, then the closest start time.
function workerRuns(now) {
  return cached('worker-runs', Math.floor(now / 5e3), () => {
    const sessions = claudeSessions(now), byId = new Map(sessions.map(s => [s.sessionId.toLowerCase(), s]));
    const shells = [], runs = [], taken = new Set();
    for (const lead of sessions) for (const sh of lead.shells) {
      const info = parseWorkerCommand(sh);
      if (info ? info.tool !== 'claude -p' : !SCRIPT_RE.test(sh.command)) continue;
      shells.push({ lead, sh, names: taskNames(sh.command), found: false });
    }
    const add = (x, s, task) => { runs.push({ leadId: x.lead.sessionId, sh: x.sh, session: s, task }); x.found = true; };
    for (const x of shells) for (const id of x.sh.command.match(SESSION_ID_RE) || []) {
      const s = byId.get(id.toLowerCase());
      if (s && s !== x.lead) add(x, s, x.names[0] || '');
    }
    const fresh = (x, s) => s !== x.lead && !taken.has(s.sessionId) && s.origin !== 'human'
      && s.started >= x.sh.start - 2e3 && s.started - x.sh.start <= WORKER_START_MS;
    const nearest = (x, list) => list.sort((a, b) => Math.abs(a.started - x.sh.start) - Math.abs(b.started - x.sh.start))[0];
    const claim = (x, s, task) => { taken.add(s.sessionId); add(x, s, task); };
    for (const x of shells) if (!x.found) for (const name of x.names) {
      const hits = sessions.filter(s => fresh(x, s) && s.firstPrompt.includes(name));
      // A brief may mention sibling tasks; the one that names this task first is its own.
      const first = Math.min(...hits.map(s => s.firstPrompt.indexOf(name)));
      const s = nearest(x, hits.filter(h => h.firstPrompt.indexOf(name) === first));
      if (s) claim(x, s, name);
    }
    for (const x of shells.filter(y => !y.found).sort((a, b) => a.sh.start - b.sh.start)) {
      const s = nearest(x, sessions.filter(y => fresh(x, y)));
      if (s) claim(x, s, x.names[0] || '');
    }
    return runs;
  });
}
function sessionQuest(run, siblings, s, now) {
  const { sh, session: w } = run;
  let label = shellLabel(sh, null, now);
  // One shell can start several runs; each is done when its own transcript ends.
  if (label === 'RUNNING' && siblings > 1 && w.ended) label = 'DONE';
  if (label === 'RUNNING' && now - w.lastActivity > STALE_MS) label = 'STALE?';
  const task = run.task || clip(sh.description || w.title, 40);
  const repo = path.basename(w.cwd || '');
  const events = [{ t: sh.start, text: `แจกงานเบื้องหลัง → claude -p${repo ? ' ใน ' + repo : ''}` },
    ...w.events.filter(e => !e.text.startsWith('คุณสั่ง') && !e.text.startsWith('ตอบเสร็จ')).slice(-8)];
  if (label !== 'RUNNING') events.push({ t: sh.end || w.lastActivity, text: label === 'DONE' ? 'ส่งงานแล้ว ✓' : `${label}${sh.exit != null && sh.exit !== 0 ? ' (exit ' + sh.exit + ')' : ''}` });
  return { id: 'bg:' + sh.toolUseId + ':' + w.sessionId, task, tool: 'claude -p', title: w.title, repo, model: w.model, effort: '',
    background: true, shellId: sh.shellId, exit: sh.exit, logsAt: '', leadId: 'lead:' + s.sessionId, session: w.sessionId,
    resume: w.sessionId, lastTool: w.lastTool, doing: w.activity, step: w.step, error: '', retryAt: '', summary: '',
    tokens: w.tokens, cost: w.cost, started: sh.start, lastActivity: Math.max(w.lastActivity, sh.end || 0),
    label, status: QUEST_STATUS[label], archived: false, events };
}
function loadBackgroundQuests(ctx, leads, dispatchQuests, now) {
  const out = [], runs = workerRuns(now);
  for (const s of leads) for (const sh of s.shells) {
    const info = parseWorkerCommand(sh);
    const hasLog = !!info && ['run.jsonl', 'run.json'].some(n => info.F[n] && fs.existsSync(info.F[n]));
    const mine = hasLog ? [] : runs.filter(r => r.sh.toolUseId === sh.toolUseId && r.leadId === s.sessionId);
    if (mine.length) { out.push(...mine.map(r => sessionQuest(r, mine.length, s, now))); continue; }
    if (!info) continue;
    const sig = Object.values(info.F).map(mtime).join(':');
    const name = info.dir ? path.basename(info.dir) : clip(sh.description || info.tool, 40);
    const run = hasLog ? cached('bg:' + sh.toolUseId, sig, () => parseRun(name, info.F)) : null;
    const label = shellLabel(sh, run && run.label, now);
    const where = info.dir ? path.relative(ctx.root, info.dir).replace(/\\/g, '/') : '';
    const extra = { model: info.model || '', effort: info.effort || '', background: true, shellId: sh.shellId, exit: sh.exit,
      logsAt: hasLog ? where : '', leadId: 'lead:' + s.sessionId };
    const twin = info.dir && dispatchQuests.find(q => q.dir && path.resolve(q.dir) === path.resolve(info.dir));
    if (twin) {
      const lastActivity = Math.max(twin.lastActivity, sh.end || sh.start);
      Object.assign(twin, extra, { label, status: QUEST_STATUS[label], lastActivity, archived: now - lastActivity > DISPATCH_LOOKBACK_MS });
      continue;
    }
    const startTxt = `แจกงานเบื้องหลัง → ${info.tool}${info.model ? ' ' + info.model : ''}${info.effort ? ' · ' + info.effort : ''}`;
    const events = [{ t: sh.start, text: startTxt }, ...(run ? run.events.slice(-8).map(e => ({ t: run.lastActivity, text: e.text })) : [])];
    if (sh.end || (run && label !== 'RUNNING')) events.push({ t: sh.end || run.lastActivity, text: label === 'DONE' ? 'ส่งงานแล้ว ✓' : `${label}${sh.exit != null && sh.exit !== 0 ? ' (exit ' + sh.exit + ')' : ''}` });
    out.push({
      ...(run || { title: '', resume: '', lastTool: '', error: '', retryAt: '', summary: '', tokens: emptyTokens(), cost: 0 }),
      ...extra, id: 'bg:' + sh.toolUseId, task: name, tool: info.tool,
      title: (run && run.title && run.title !== name ? run.title : '') || sh.description || name,
      started: sh.start, lastActivity: Math.max(sh.end || sh.start, run ? run.lastActivity : 0),
      label, status: QUEST_STATUS[label], archived: false, events,
    });
  }
  return out;
}

// ---------- Codex sessions (~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl) ----------
// Rollouts grow to tens of MB, so only the head (session meta, first prompt) and the tail (current turn, latest
// cumulative token count) are read. Interactive sessions (CLI, desktop app, IDE) are leads; `codex exec` runs are quests.
const CODEX_HEAD = 512 * 1024, CODEX_TAIL = 1024 * 1024;
function readSlice(file, start, len) {
  let fd; try { fd = fs.openSync(file, 'r'); } catch { return ''; }
  try { const buf = Buffer.alloc(len); const n = fs.readSync(fd, buf, 0, len, start); return buf.toString('utf8', 0, n); }
  catch { return ''; } finally { fs.closeSync(fd); }
}
function codexFiles(now, lookback) {
  const all = cached('codex-files', Math.floor(now / 10e3), () =>
    walkJsonl(path.join(CODEX_DIR, 'sessions')).filter(f => path.basename(f).startsWith('rollout-')));
  const out = [];
  for (const file of all) {
    let st; try { st = fs.statSync(file); } catch { continue; }
    if (now - st.mtimeMs <= lookback) out.push({ file, st });
  }
  return out;
}
function codexToolText(p) {
  if (p.name === 'apply_patch' || /\*\*\* (Update|Add|Delete) File:/.test(p.input || '')) {
    const files = [...String(p.input || p.arguments || '').matchAll(/\*\*\* (?:Update|Add|Delete) File: ([^\n\\"]+)/g)].map(m => path.basename(m[1].trim().replace(/\\/g, '/')));
    return clip('Edit ' + ([...new Set(files)].join(', ') || 'files'), 80);
  }
  let cmd = '';
  if (p.type === 'function_call') {
    try { const a = JSON.parse(p.arguments || '{}'); cmd = a.cmd || a.command || ''; } catch { /* not JSON */ }
    if (Array.isArray(cmd)) cmd = cmd.join(' ');
  } else {
    const m = String(p.input || '').match(/["']?(?:cmd|command)["']?\s*:\s*(["'`])((?:\\.|(?!\1).){1,160})\1/);
    if (m) cmd = m[2].replace(/\\(["'`\\])/g, '$1');
  }
  return clip(cmd ? 'Bash ' + cmd : p.name || 'tool', 80);
}
function parseCodexSession(file, size) {
  const s = { file, id: '', cwd: '', originator: '', source: '', exec: false, branch: '', model: '', effort: '', title: '',
    started: 0, lastActivity: 0, turnOpen: false, pendingCall: false, aborted: false, lastTool: '', lastMessage: '', error: '',
    activity: null, step: '',
    tokens: emptyTokens(), tokensBeforeToday: 0, rateLimits: null, events: [], importedTurns: 0, ownTurns: 0 };
  const today = startOfToday();
  const whole = size <= CODEX_HEAD + CODEX_TAIL;
  const chunks = whole ? [readSlice(file, 0, size)] : [readSlice(file, 0, CODEX_HEAD), readSlice(file, size - CODEX_TAIL, CODEX_TAIL)];
  chunks.forEach((text, part) => {
    const lines = text.split('\n');
    if (!whole) { if (part === 0) lines.pop(); else lines.shift(); }  // drop the lines cut in half
    let turnEvents = 0, items = 0;
    for (const line of lines) {
      if (!line.startsWith('{')) continue;
      let e; try { e = JSON.parse(line); } catch { continue; }
      const p = e.payload || {}, ts = e.timestamp ? Date.parse(e.timestamp) : 0;
      if (ts) s.lastActivity = Math.max(s.lastActivity, ts);
      if (e.type === 'session_meta') {
        s.id = p.id || p.session_id || s.id; s.cwd = s.cwd || p.cwd || '';
        s.originator = p.originator || ''; s.source = p.source || ''; s.branch = (p.git && p.git.branch) || '';
        s.started = Date.parse(p.timestamp || e.timestamp) || ts;
      } else if (e.type === 'turn_context') {
        s.model = p.model || s.model; s.effort = p.effort || s.effort;
      } else if (e.type === 'event_msg') {
        if (p.type === 'task_started') {
          s.turnOpen = true; s.pendingCall = false; s.aborted = false; turnEvents++;
          if (/^external-import/.test(p.turn_id || '')) s.importedTurns++; else s.ownTurns++;
        }
        else if (p.type === 'task_complete') { s.turnOpen = false; s.pendingCall = false; turnEvents++; if (p.last_agent_message) s.lastMessage = p.last_agent_message; }
        else if (p.type === 'turn_aborted') { s.turnOpen = false; s.pendingCall = false; s.aborted = true; turnEvents++; }
        else if (p.type === 'user_message') {
          const t = String(p.message || '').split('\n').map(l => l.replace(/^#+\s*/, '').trim()).find(l => l && !l.startsWith('[') && !l.startsWith('<')) || '';
          if (t && !s.title) s.title = clip(t, 90);
          if (t) { s.events.push({ t: ts, text: 'คุณสั่ง: ' + clip(t, 70) }); s.step = ''; s.activity = act('think', 'กำลังอ่านคำสั่ง'); }
        } else if (p.type === 'agent_message' && p.message) s.events.push({ t: ts, text: '“' + clip(p.message, 90) + '”' });
        else if (p.type === 'token_count' && p.info && p.info.total_token_usage) {
          const u = p.info.total_token_usage, cachedIn = u.cached_input_tokens || 0;
          s.tokens = { input: (u.input_tokens || 0) - cachedIn, output: u.output_tokens || 0, cacheRead: cachedIn, cacheWrite: u.cache_write_input_tokens || 0 };
          if (ts && ts < today) s.tokensBeforeToday = sumTokens(s.tokens);
          if (p.rate_limits) s.rateLimits = { ...p.rate_limits, at: ts };
        } else if (p.type === 'error' || p.type === 'stream_error') s.error = clip(p.message || '', 160);
      } else if (e.type === 'response_item') {
        // `codex exec` logs its prompt only as a user message item, after injected AGENTS.md / environment blocks.
        if (p.type === 'message' && p.role === 'user' && !s.title) {
          const text = (Array.isArray(p.content) ? p.content : []).map(c => c && c.text || '').join('\n');
          if (!/^\s*(# AGENTS\.md instructions|<)/.test(text)) {
            const t = text.split('\n').map(l => l.replace(/^#+\s*/, '').trim()).find(l => l && !l.startsWith('[') && !l.startsWith('<'));
            if (t) s.title = clip(t, 90);
          }
        }
        if (/(^|_)call$/.test(p.type || '')) {
          items++; s.pendingCall = true;
          // `wait` only polls a command that is still running, so keep showing that command
          if (p.name !== 'wait') {
            s.lastTool = codexToolText(p); s.activity = activityOf(s.lastTool, BUG_RE.test(s.title));
            s.events.push({ t: ts, text: s.lastTool });
          }
          if (p.name === 'update_plan') {
            try { s.step = currentStep((JSON.parse(p.arguments || '{}').plan || []).map(x => ({ text: x.step, status: x.status }))); } catch { /* partial line */ }
          }
        } else if (/_output$/.test(p.type || '')) { items++; s.pendingCall = false; }
      }
    }
    // A turn longer than the tail window shows only tool calls; calls happen inside a turn, so it is still open.
    if (!whole && part === 1 && !turnEvents && items) s.turnOpen = true;
  });
  s.exec = s.source === 'exec' || /exec/i.test(s.originator);
  s.tokensToday = s.lastActivity >= today ? Math.max(0, sumTokens(s.tokens) - s.tokensBeforeToday) : 0;
  s.events = s.events.slice(-40);
  return s;
}
function codexSessions(now, lookback) {
  return codexFiles(now, lookback).map(({ file, st }) =>
    cached('cx:' + file, st.mtimeMs + ':' + st.size + ':' + startOfToday(),
      () => ({ ...parseCodexSession(file, st.size), fileMtime: st.mtimeMs })))
    // The desktop app can import another agent's chats (e.g. Claude Code) as threads; those are not Codex work.
    .filter(s => s.id && s.cwd && s.lastActivity && !(s.importedTurns && !s.ownTurns));
}
const underRoot = (p, ctx) => { const n = normPath(p); return n === ctx.match || n.startsWith(ctx.match + '/'); };
function codexLeadStatus(s, now) {
  const age = now - s.lastActivity;
  // A running shell command writes nothing until it ends, so an open call may stay quiet for a while.
  if (s.turnOpen && age < (s.pendingCall ? STALE_MS : 5 * 60e3)) return ['working', 'WORKING'];
  if (s.turnOpen) return ['idle', 'IDLE'];  // the turn never closed: the app was closed or the run killed
  return age < 30 * 60e3 ? ['waiting', 'YOUR TURN'] : ['idle', 'IDLE'];
}
function codexQuest(s, now) {
  let label = s.error && LIMIT_RE.test(s.error) ? 'LIMIT' : s.turnOpen ? (now - s.lastActivity > STALE_MS ? 'STALE?' : 'RUNNING')
    : s.aborted ? 'STOPPED' : s.error ? 'FAILED' : 'DONE';
  if (label === 'LIMIT' && now - s.lastActivity > LIMIT_RESET_MS) label = 'RESUME?';
  const retry = s.error.match(/try again at ([^.]+)/i);
  const events = [{ t: s.started, text: `เริ่มงาน → Codex exec${s.model ? ' ' + s.model : ''}${s.effort ? ' · ' + s.effort : ''}` }, ...s.events.slice(-8)];
  if (label !== 'RUNNING') events.push({ t: s.lastActivity, text: label === 'DONE' ? 'ส่งงานแล้ว ✓' : `${label}${s.error ? ': ' + clip(s.error, 90) : ''}` });
  return { id: 'cx:' + s.id, task: clip(s.title, 32) || s.id.slice(0, 8), title: s.title || 'codex exec', tool: 'Codex',
    model: s.model, effort: s.effort, resume: s.id, lastTool: label === 'RUNNING' ? s.lastTool : '', error: s.error,
    doing: s.activity, step: s.step,
    retryAt: retry ? retry[1].trim() : '', summary: clip(s.lastMessage, 300), tokens: s.tokens, cost: 0,
    started: s.started, lastActivity: s.lastActivity, label, status: QUEST_STATUS[label], archived: false, events };
}
// Quota is per account, not per project: take the newest numbers any recent session wrote.
function codexQuota(sessions) {
  const latest = sessions.filter(s => s.rateLimits).sort((a, b) => b.rateLimits.at - a.rateLimits.at)[0];
  if (!latest) return null;
  const r = latest.rateLimits, win = w => w && { used: w.used_percent, resetsAt: (w.resets_at || 0) * 1000, minutes: w.window_minutes };
  return { at: r.at, plan: r.plan_type || '', primary: win(r.primary), secondary: win(r.secondary) };
}

// ---------- reports from any other tool (`ao run` / `ao report` → ~/.agent-office/runs/<id>.jsonl) ----------
// One JSON object per line; later lines update earlier ones. Keys: t (ms), state, tool, title, cwd, model, effort,
// team, role ("lead" | "worker"), pid (of the `ao run` wrapper), note, error, resume, exit, tokens {input, output, ...}.
const REPORT_LABEL = { start: 'RUNNING', working: 'RUNNING', waiting: 'WAITING', done: 'DONE', failed: 'FAILED',
  limit: 'LIMIT', denied: 'DENIED', stopped: 'STOPPED' };
function parseReport(file) {
  const r = { file, id: path.basename(file, '.jsonl'), tool: '', title: '', cwd: '', team: '', model: '', effort: '', role: 'worker', pid: 0,
    started: 0, lastActivity: 0, state: '', exit: null, note: '', error: '', resume: '', tokens: emptyTokens(), events: [] };
  for (const line of readText(file).split('\n')) {
    if (!line.startsWith('{')) continue;
    let e; try { e = JSON.parse(line); } catch { continue; }
    const timestamp = Number(e.t);
    const t = Number.isFinite(timestamp) ? timestamp : 0;
    for (const k of ['tool', 'title', 'cwd', 'model', 'effort', 'role', 'resume']) if (e[k]) r[k] = String(e[k]);
    if (typeof e.team === 'string' && e.team.trim()) r.team = Array.from(e.team.trim()).slice(0, 60).join('');
    if (e.pid) r.pid = Number(e.pid) || 0;
    if (t && !r.started) r.started = t;
    if (t) r.lastActivity = Math.max(r.lastActivity, t);
    if (e.exit != null) r.exit = Number(e.exit);
    if (e.error) r.error = clip(e.error, 160);
    if (e.tokens && typeof e.tokens === 'object') r.tokens = { input: +e.tokens.input || 0, output: +e.tokens.output || 0,
      cacheRead: +e.tokens.cacheRead || 0, cacheWrite: +e.tokens.cacheWrite || 0 };
    if (e.note) { r.note = clip(e.note, 80); r.events.push({ t, text: r.note }); }
    if (typeof e.state === 'string' && Object.hasOwn(REPORT_LABEL, e.state) && e.state !== r.state) {
      const prev = r.state, lbl = REPORT_LABEL[e.state];
      r.state = e.state;
      const text = !prev && lbl === 'RUNNING' ? `เริ่มงาน → ${r.tool || 'tool'}` : lbl === 'RUNNING' ? (prev === 'waiting' ? 'ทำงานต่อ' : '')
        : lbl === 'WAITING' ? 'รอคุณ' : lbl === 'DONE' ? 'ส่งงานแล้ว ✓'
        : `${lbl}${r.exit != null && r.exit !== 0 ? ' (exit ' + r.exit + ')' : ''}${r.error ? ': ' + clip(r.error, 90) : ''}`;
      if (text) r.events.push({ t, text });
    }
  }
  r.tool = clip(r.tool || 'tool', 32);
  r.events = r.events.slice(-20);
  return r;
}
const pidAlive = pid => { try { process.kill(pid, 0); return true; } catch (e) { return e.code === 'EPERM'; } };
function loadReports(now, lookback) {
  const out = [];
  for (const name of listDir(RUNS_DIR)) {
    if (!name.endsWith('.jsonl')) continue;
    const file = path.join(RUNS_DIR, name);
    let st; try { st = fs.statSync(file); } catch { continue; }
    if (now - st.mtimeMs > lookback) continue;
    const r = cached('ao:' + file, st.mtimeMs + ':' + st.size, () => parseReport(file));
    if ((!r.cwd && !r.team) || !r.started) continue;
    let label = REPORT_LABEL[r.state] || 'RUNNING';
    let { lastActivity } = r;
    // `ao run` touches its file every 30 s; a dead wrapper or a silent hook means the work stopped somewhere.
    if (label === 'RUNNING' || label === 'WAITING') {
      if (r.pid) lastActivity = Math.max(lastActivity, st.mtimeMs);
      if (r.pid && !pidAlive(r.pid)) label = 'STOPPED';
      else if (now - st.mtimeMs > STALE_MS) label = 'STALE?';
    }
    if (label === 'LIMIT' && now - r.lastActivity > LIMIT_RESET_MS) label = 'RESUME?';
    out.push({ ...r, label, lastActivity, fileMtime: st.mtimeMs });
  }
  return out;
}
function reportQuest(r) {
  return { id: 'ao:' + r.id, task: clip(r.title || r.tool, 32), title: r.title || r.tool, tool: r.tool, model: r.model, effort: r.effort,
    resume: r.resume, lastTool: r.label === 'RUNNING' ? r.note : '', error: r.error, retryAt: '', summary: '',
    tokens: r.tokens, cost: 0, exit: r.exit, started: r.started, lastActivity: r.lastActivity, label: r.label,
    status: QUEST_STATUS[r.label], archived: false, logsAt: r.file.replace(HOME, '~').replace(/\\/g, '/'), events: r.events };
}
function appendReportLeads(reports, people, events, today) {
  for (const r of reports.filter(x => x.role === 'lead')) {
    const id = 'lead:ao:' + r.id;
    const [status, label] = r.label === 'RUNNING' ? ['working', 'WORKING'] : r.label === 'WAITING' ? ['waiting', 'YOUR TURN']
      : ['LIMIT', 'FAILED', 'DENIED'].includes(r.label) ? ['blocked', r.label] : ['idle', 'IDLE'];
    people.push({ id, kind: 'lead', name: 'หัวหน้างาน', title: r.title || r.tool, model: r.model, effort: r.effort, status, label, waitingOn: 0,
      lastTool: status === 'working' ? r.note : '', lastActivity: r.lastActivity, tokens: r.tokens,
      tokensToday: r.lastActivity >= today ? sumTokens(r.tokens) : 0, cost: 0, costToday: 0, resume: r.resume, tool: r.tool,
      doing: status === 'working' && r.note ? act('say', clip(r.note, 40)) : null, step: '' });
    events.push(...r.events.map(e => ({ ...e, who: id })));
  }
}

// ---------- virtual teams ----------
const TEAM_PREFIX = 'team:';
const isVirtualProject = p => p.startsWith(TEAM_PREFIX);
function loadVirtualTeams(reports) {
  const teams = new Map();
  for (const r of reports) {
    if (!r.team) continue;
    const key = TEAM_PREFIX + r.team;
    const team = teams.get(key) || { name: r.team, path: key, lastActivity: 0, reports: [] };
    team.lastActivity = Math.max(team.lastActivity, r.lastActivity);
    team.reports.push(r);
    teams.set(key, team);
  }
  return teams;
}
function collectVirtualTeam(ctx, now, team) {
  const reports = team?.reports || [];
  const quests = reports.filter(r => r.role !== 'lead').map(reportQuest);
  const people = [], events = [];
  const today = startOfToday();
  markRounds(quests);
  appendReportLeads(reports, people, events, today);
  appendQuestWorkers(quests, people, now, today);
  return officeState(ctx, now, { people, quests, events, lanes: [], sources: { ...emptySources(), reports: reports.length } });
}

// ---------- one project's office ----------
function gitRoot(p) {
  let d = path.resolve(p);
  while (true) {
    if (exists(path.join(d, '.git'))) return d;
    const up = path.dirname(d);
    if (up === d) return path.resolve(p);
    d = up;
  }
}
function makeCtx(root) {
  if (isVirtualProject(root)) return { root, name: root.slice(TEAM_PREFIX.length), virtual: true };
  root = path.resolve(root);
  const cfg = cachedJson(path.join(root, '.claude', 'agent-office.json')) || cachedJson(path.join(root, '.agent-office.json')) || {};
  return { root, name: path.basename(root), match: normPath(root), cfg,
    dispatchDir: path.resolve(root, cfg.dispatchDir || path.join('.tmp', 'dispatch')) };
}
function gitBranch(ctx) {
  const head = cachedText(path.join(ctx.root, '.git', 'HEAD')).trim();
  return head.startsWith('ref:') ? head.replace(/^ref:\s*refs\/heads\//, '') : head.slice(0, 8);
}

function collect(ctx, now, inputs) {
  if (ctx.virtual) return collectVirtualTeam(ctx, now, inputs.teams.get(ctx.root));
  const today = startOfToday();
  const team = loadTeam(ctx);
  const teamNames = team.map(r => r.name);
  const { file: lanesFile, lanes } = loadLanes(ctx, team);
  const transcripts = loadTranscripts(ctx, now);
  const workers = new Set(workerRuns(now).map(r => r.session.sessionId));
  const leads = transcripts.filter(t => !t.sidechain && !workers.has(t.sessionId));
  const subTranscripts = transcripts.filter(t => t.sidechain);
  const dispatchQuests = loadQuests(ctx, now);
  const quests = [...loadBackgroundQuests(ctx, leads, dispatchQuests, now), ...dispatchQuests];
  const reports = inputs.reports.filter(r => r.cwd && !r.team && now - r.fileMtime <= LOOKBACK_MS && underRoot(r.cwd, ctx));
  quests.push(...reports.filter(r => r.role !== 'lead').map(reportQuest));
  const codex = inputs.codex.filter(s => underRoot(s.cwd, ctx));
  for (const s of codex.filter(x => x.exec)) {
    // `codex exec` started from a dispatch folder, a background shell or `ao run` is already a quest; only fill the gaps.
    const twin = quests.find(q => q.tool === 'Codex' && (q.resume === s.id || (!q.resume && Math.abs((q.started || 0) - s.started) < 120e3)));
    if (!twin) { quests.push(codexQuest(s, now)); continue; }
    if (!twin.resume) twin.resume = s.id;
    if (!sumTokens(twin.tokens)) twin.tokens = s.tokens;
    if (!twin.model) twin.model = s.model;
    if (!twin.effort) twin.effort = s.effort;
    if (!twin.doing) twin.doing = s.activity;
    if (!twin.step) twin.step = s.step;
  }
  markRounds(quests);
  const people = [], events = [];

  // Lead sessions
  for (const s of leads) {
    let [status, label] = leadStatus(s, now);
    const waitingOn = quests.filter(q => q.background && q.leadId === 'lead:' + s.sessionId && q.status === 'working').length;
    if (waitingOn && status !== 'working') { status = 'waiting'; label = `WAIT ×${waitingOn}`; }
    people.push({ id: 'lead:' + s.sessionId, kind: 'lead', name: 'หัวหน้างาน', title: s.title, branch: s.branch, model: s.model,
      status, label, waitingOn, lastTool: s.lastTool, lastActivity: s.lastActivity, tokens: s.tokens, tokensToday: s.tokensToday,
      cost: s.cost, costToday: s.costToday, resume: s.sessionId, tool: 'Claude Code',
      doing: status === 'working' ? s.activity : null, step: s.step });
    events.push(...s.events.map(e => ({ ...e, who: 'lead:' + s.sessionId })));
  }
  for (const s of codex.filter(x => !x.exec)) {
    const id = 'lead:cx:' + s.id, [status, label] = codexLeadStatus(s, now);
    people.push({ id, kind: 'lead', name: 'หัวหน้างาน', title: s.title || 'Codex session', branch: s.branch, model: s.model, effort: s.effort,
      status, label, waitingOn: 0, lastTool: status === 'working' ? s.lastTool : '', lastActivity: s.lastActivity, tokens: s.tokens,
      tokensToday: s.tokensToday, cost: 0, costToday: 0, resume: s.id, tool: 'Codex', app: s.originator,
      doing: status === 'working' ? s.activity : null, step: s.step });
    events.push(...s.events.map(e => ({ ...e, who: id })));
  }
  appendReportLeads(reports, people, events, today);
  if (!people.some(p => p.kind === 'lead')) people.push({ id: 'lead', kind: 'lead', name: 'หัวหน้างาน', title: 'ไม่มี session ของหัวหน้างานใน 24 ชม.',
    status: 'offline', label: 'NO LOG', lastActivity: 0, tokens: emptyTokens(), tokensToday: 0, cost: 0, costToday: 0, tool: '' });

  // Subagent calls, matched to their own transcripts by the prompt the lead sent
  const byPrompt = new Map(subTranscripts.map(t => [promptKey(t.firstPrompt), t]));
  const delegations = leads.flatMap(s => s.delegations.map(d => {
    const t = byPrompt.get(d.promptKey);
    const open = !d.end && (d.background ? (t && now - t.lastActivity < STALE_MS) : now - s.lastActivity < STALE_MS);
    return { ...d, open, transcript: t, leadId: 'lead:' + s.sessionId };
  }));
  const idFor = type => teamNames.includes(type) ? 'sa:' + type : null;
  for (const d of delegations) {
    const who = idFor(d.type) || 'adhoc:' + d.toolUseId;
    events.push({ t: d.start, who, text: `รับงานจากหัวหน้างาน: ${clip(d.description, 60)}` });
    if (d.end) events.push({ t: d.end, who, text: d.error ? 'ส่งผลกลับ (error)' : 'ส่งผลกลับหัวหน้างาน ✓' });
    if (d.transcript) events.push(...d.transcript.events.filter(e => !e.text.startsWith('คุณสั่ง') && !e.text.startsWith('ตอบเสร็จ')).map(e => ({ ...e, who })));
  }
  const subStats = list => {
    const tokens = emptyTokens(); let tokensToday = 0, costToday = 0, cost = 0;
    for (const d of list) if (d.transcript) {
      addTokens(tokens, d.transcript.tokens); tokensToday += d.transcript.tokensToday;
      cost += d.transcript.cost; costToday += d.transcript.costToday;
    }
    return { tokens, tokensToday, cost, costToday };
  };
  for (const r of team) {
    const mine = delegations.filter(d => d.type === r.name).sort((a, b) => b.start - a.start);
    const last = mine[0], open = mine.filter(d => d.open);
    let status = 'idle', label = 'READY';
    if (open.length) { status = 'working'; label = open.length > 1 ? `WORKING ×${open.length}` : 'WORKING'; }
    else if (last && last.end && now - last.end < RECENT_DONE_MS) { status = 'done'; label = last.error ? 'ERROR' : 'DONE'; }
    const t = (open[0] || last || {}).transcript;
    people.push({ id: 'sa:' + r.name, kind: 'subagent', scope: r.scope, name: r.name, title: r.name, model: (t && t.model) || r.model, declaredModel: r.model,
      effort: r.effort, readOnly: r.readOnly, tools: r.tools, description: r.description, file: r.file, status, label,
      task: last ? last.description : '', lastTool: open.length ? ((t && t.lastTool) || last.description) : '',
      doing: open.length ? (t && t.activity) || act('think', 'กำลังอ่านงานที่ได้รับ') : null, step: open.length ? (t && t.step) || '' : '',
      lastActivity: last ? (last.end || (t && t.lastActivity) || last.start) : 0, calls: mine.length, ...subStats(mine), tool: 'Subagent' });
  }
  for (const d of delegations.filter(d => d.open && !idFor(d.type))) {
    const t = d.transcript;
    people.push({ id: 'adhoc:' + d.toolUseId, kind: 'adhoc', name: d.type, title: d.type, model: t && t.model, status: 'working', label: 'WORKING',
      task: d.description, lastTool: (t && t.lastTool) || d.description, lastActivity: (t && t.lastActivity) || d.start,
      doing: (t && t.activity) || act('think', 'กำลังอ่านงานที่ได้รับ'), step: (t && t.step) || '',
      ...subStats([d]), tool: 'Subagent (built-in)' });
  }

  // A claude -p run matched to its own transcript is a person of its own while busy or just finished, named by its task.
  const bySession = new Map();
  for (const q of quests.filter(x => x.session && !x.archived && !x.oldRound)) {
    const cur = bySession.get(q.session);
    if (!cur || q.started > cur.started) bySession.set(q.session, q);
  }
  for (const q of bySession.values()) {
    if (q.status === 'done' && now - q.lastActivity > RECENT_DONE_MS) continue;
    const id = 'ext:cp:' + q.session, mine = quests.filter(x => x.session === q.session);
    for (const x of mine) x.worker = id;
    const working = q.status === 'working';
    people.push({ id, kind: 'external', name: q.task, title: q.repo ? `${q.task} · ${q.repo}` : q.task, tool: q.tool, status: q.status,
      label: q.label, models: [], usedModels: q.model ? [q.model] : [], quests: mine.map(x => x.id), focus: q.task,
      lastTool: working ? q.lastTool : '', doing: working ? q.doing || act('say', 'กำลังทำงาน') : null, step: working ? q.step : '',
      lastActivity: q.lastActivity, tokens: q.tokens, tokensToday: q.lastActivity >= today ? sumTokens(q.tokens) : 0,
      cost: q.cost, costToday: 0 });
  }

  appendQuestWorkers(quests, people, now, today);

  // Lanes look up people by ID, so each tool points to the job whose status the lane should show.
  const bestByTool = new Map();
  const external = people.filter(p => p.kind === 'external').sort((a, b) =>
    WORKER_PRIORITY.indexOf(a.status) - WORKER_PRIORITY.indexOf(b.status) || b.lastActivity - a.lastActivity);
  for (const p of external) if (!bestByTool.has(p.tool)) bestByTool.set(p.tool, p.id);
  const laneTools = lanes.flatMap(l => [...l.primary, ...l.backup]).filter(id => id.startsWith('ext:')).map(id => id.slice(4));
  const tools = new Set([...externalTools(), ...laneTools, ...quests.map(q => q.tool).filter(t => t && t !== '-')]);
  const laneModels = tool => [...new Set(lanes.flatMap(l => [l.primaryText, l.backupText])
    .flatMap(t => t.match(tool === 'Codex' ? /gpt-[\w.-]+/g : /gemini-[\w.-]+/g) || []))];
  const modelsByTool = new Map([...tools].map(tool => [tool, tool === 'Codex' || tool === 'agy' ? laneModels(tool) : []]));
  for (const tool of tools) {
    if (bestByTool.has(tool)) continue;
    const id = 'ext:' + tool;
    bestByTool.set(tool, id);
    people.push({ id, kind: 'external', name: tool, title: tool === 'agy' ? 'agy (Antigravity)' : tool, tool, status: 'idle', label: 'READY',
      quests: [], usedModels: [], focus: '', lastTool: '', doing: null, step: '', lastActivity: 0, tokens: emptyTokens(),
      tokensToday: 0, cost: 0, costToday: 0 });
  }
  for (const p of people.filter(p => p.kind === 'external')) {
    p.models = modelsByTool.get(p.tool) || [];
    p.quota = p.tool === 'Codex' ? inputs.quota : null;
  }
  const lanePerson = id => id.startsWith('ext:') ? bestByTool.get(id.slice(4)) || id : id;
  const resolvedLanes = lanes.map(l => ({ ...l, primary: l.primary.map(lanePerson), backup: l.backup.map(lanePerson) }));

  const rel = f => f ? (f.startsWith(ctx.root) ? path.relative(ctx.root, f) : f.replace(HOME, '~')).replace(/\\/g, '/') : '';
  const sources = { claudeFound: exists(CLAUDE_PROJECTS), transcripts: transcripts.length, codexFound: exists(CODEX_DIR),
    codexSessions: codex.length, reports: reports.length, dispatchFound: exists(ctx.dispatchDir),
    dispatchDir: rel(ctx.dispatchDir), lanesFile: rel(lanesFile),
    team: { project: team.filter(a => a.scope === 'project').length, user: team.filter(a => a.scope === 'user').length,
      plugin: team.filter(a => a.scope === 'plugin').length } };
  return officeState(ctx, now, { people, lanes: resolvedLanes, quests, events, sources });
}

// The current round = runs started within 12h of the newest one; older rounds stay listed but dimmed and get no seat.
function markRounds(quests) {
  const newest = quests.reduce((n, q) => Math.max(n, q.started || q.lastActivity), 0);
  for (const q of quests) q.oldRound = (q.started || q.lastActivity) < newest - 12 * 3600e3;
}
const WORKER_PRIORITY = ['working', 'blocked', 'stale', 'queued', 'done'];
const questWorkerId = q => 'ext:q:' + q.id;
function appendQuestWorkers(quests, people, now, today) {
  for (const q of quests) {
    if (q.worker || q.archived || q.oldRound || !WORKER_PRIORITY.includes(q.status)) continue;
    if (q.status === 'done' && now - q.lastActivity > RECENT_DONE_MS) continue;
    q.worker = questWorkerId(q);
    const model = [q.model, q.effort].filter(Boolean).join(' · ');
    people.push({ id: q.worker, kind: 'external', name: q.task, title: `${q.tool} · ${q.task}`, tool: q.tool, status: q.status,
      label: q.label, models: [], usedModels: model ? [model] : [], quests: [q.id], focus: q.task,
      lastTool: q.lastTool || '', retryAt: q.retryAt || '',
      doing: q.status === 'working' ? q.doing || activityOf(q.lastTool, BUG_RE.test(q.title)) || act('say', 'กำลังทำงาน') : null,
      step: q.step || '', lastActivity: q.lastActivity, tokens: q.tokens,
      tokensToday: q.lastActivity >= today ? sumTokens(q.tokens) : 0, cost: q.cost, costToday: 0 });
  }
}

const emptySources = () => ({ claudeFound: false, transcripts: 0, codexFound: false, codexSessions: 0, reports: 0,
  dispatchFound: false, dispatchDir: '', lanesFile: '', team: { project: 0, user: 0, plugin: 0 } });
function officeState(ctx, now, { people, lanes, quests, events, sources }) {
  for (const q of quests) {
    events.push(...(q.events || []).map(e => ({ ...e, who: q.worker || questWorkerId(q), quest: q.task })));
  }
  const current = quests.filter(q => !q.archived && !q.oldRound);
  return {
    generatedAt: now, project: { name: ctx.name, path: ctx.root, branch: ctx.virtual ? '' : gitBranch(ctx) },
    sources, people, lanes,
    quests: quests.map(({ events: _e, doing: _d, ...q }) => q),
    round: { total: current.length, done: current.filter(q => q.label === 'DONE').length,
      stuck: current.filter(q => q.status === 'blocked' || q.status === 'stale').length },
    events: events.filter(e => e.t).sort((a, b) => b.t - a.t).slice(0, 80),
  };
}

// ---------- which projects exist, and which one is active ----------
function firstCwd(file) {
  const fd = (() => { try { return fs.openSync(file, 'r'); } catch { return null; } })();
  if (fd == null) return '';
  try {
    const buf = Buffer.alloc(65536);
    const n = fs.readSync(fd, buf, 0, buf.length, 0);
    const m = buf.toString('utf8', 0, n).match(/"cwd"\s*:\s*"((?:[^"\\]|\\.)*)"/);
    return m ? JSON.parse('"' + m[1] + '"') : '';
  } catch { return ''; } finally { fs.closeSync(fd); }
}
function officeInputs(now) {
  const reports = loadReports(now, DISCOVERY_MS);
  const discoveredCodex = codexSessions(now, DISCOVERY_MS);
  const codex = discoveredCodex.filter(s => now - s.fileMtime <= LOOKBACK_MS);
  return { reports, teams: loadVirtualTeams(reports), discoveredCodex, codex, quota: codexQuota(codex) };
}
function listProjects(now = Date.now(), inputs = officeInputs(now)) {
  const { reports, teams, discoveredCodex } = inputs;
  // A report can open a room between discovery scans.
  const activity = JSON.stringify([discoveredCodex.map(s => [s.cwd, s.lastActivity]), reports.map(r => [r.cwd, r.team, r.lastActivity])]);
  return cached('projects', Math.floor(now / 5e3) + ':' + activity, () => {
    const byPath = new Map(), workers = new Set(workerRuns(now).map(r => r.session.sessionId));
    const put = (root, lastActivity) => {
      if (!exists(root)) return;
      const key = normPath(root);
      const cur = byPath.get(key) || { name: path.basename(root), path: path.resolve(root), lastActivity: 0 };
      cur.lastActivity = Math.max(cur.lastActivity, lastActivity || 0);
      byPath.set(key, cur);
    };
    for (const d of listDir(CLAUDE_PROJECTS)) {
      const dir = path.join(CLAUDE_PROJECTS, d);
      const files = listDir(dir).filter(f => f.endsWith('.jsonl')).map(f => ({ f: path.join(dir, f), m: mtime(path.join(dir, f)) }))
        .sort((a, b) => b.m - a.m);
      if (!files.length) continue;
      const cwd = cached('cwd:' + dir, files[0].f, () => {
        for (const { f } of files) {
          const cwd = firstCwd(f);
          if (cwd) return cwd;
        }
        return '';
      });
      const own = files.find(x => !workers.has(path.basename(x.f, '.jsonl')));
      if (cwd) put(gitRoot(cwd), own ? own.m : 0);
    }
    for (const s of discoveredCodex) put(gitRoot(s.cwd), s.lastActivity);
    for (const r of reports) if (r.cwd && !r.team) put(gitRoot(r.cwd), r.lastActivity);
    for (const root of ROOTS) for (const e of listDir(root, { withFileTypes: true })) {
      if (!e.isDirectory()) continue;
      const p = path.join(root, e.name);
      if (exists(path.join(p, '.git')) || exists(path.join(p, '.claude'))) put(p, 0);
    }
    const self = normPath(__dirname);
    const projects = [...byPath.entries()].filter(([key]) => key !== self).map(([, p]) => p);
    for (const { reports: _reports, ...team } of teams.values()) projects.push(team);
    return projects
      .sort((a, b) => b.lastActivity - a.lastActivity || a.name.localeCompare(b.name));
  });
}
function resolveProject(q, projects) {
  if (PINNED && PINNED !== 'all') return isVirtualProject(PINNED) ? PINNED : path.resolve(PINNED);
  if (isVirtualProject(q)) return q;
  const list = projects || listProjects();
  if (q && q !== 'auto') {
    const hit = list.find(p => p.name === q || (!isVirtualProject(p.path) && normPath(p.path) === normPath(q)));
    if (hit) return hit.path;
    if (exists(q)) return path.resolve(q);
  }
  // A team that only reports through `ao --team` has its own room; following it would pull "auto" away from the user's session.
  return (list.find(p => p.lastActivity && !isVirtualProject(p.path)) || list[0] || { path: process.cwd() }).path;
}

// ---------- the shared office ----------
const roomSlots = new Map();
const projectIdentity = p => isVirtualProject(p) ? p : normPath(p);
function parseRoomPrefs(params) {
  if (!params) return { pin: [], hide: [] };
  const split = key => params.getAll(key).flatMap(v => String(v || '').split('|')).map(s => s.trim()).filter(Boolean);
  return { pin: split('pin'), hide: split('hide') };
}
function activeRooms(ctx, projects, now, prefs) {
  const auto = projectIdentity(ctx.root);
  const byId = new Map(projects.map(p => [projectIdentity(p.path), p.path]));
  if (!byId.has(auto)) byId.set(auto, ctx.root);

  const hidden = new Set((prefs?.hide || []).map(projectIdentity));
  const selected = [];
  const seen = new Set();
  const add = root => {
    if (!root || selected.length >= MAX_ROOMS) return;
    const id = projectIdentity(root);
    if (hidden.has(id) || seen.has(id)) return;
    seen.add(id);
    selected.push(root);
  };

  // Only allow known projects/teams from discovery so query params cannot scan arbitrary paths.
  for (const p of prefs?.pin || []) add(byId.get(projectIdentity(p)));
  add(ctx.root);
  for (const p of projects) {
    if (p.lastActivity && now - p.lastActivity <= ROOM_WINDOW_MS) add(p.path);
  }

  const retained = new Set(selected.map(projectIdentity));
  for (const id of roomSlots.keys()) if (!retained.has(id)) roomSlots.delete(id);

  const used = new Set(roomSlots.values());
  let free = 0;
  return selected.map(root => {
    const id = projectIdentity(root);
    if (!roomSlots.has(id)) {
      while (used.has(free)) free++;
      roomSlots.set(id, free);
      used.add(free);
    }
    const key = createHash('sha256').update(id).digest('hex').slice(0, 8);
    return { slot: roomSlots.get(id), key, root };
  }).sort((a, b) => a.slot - b.slot);
}
function collectAll(ctx, projects, now, inputs, prefs) {
  const out = { generatedAt: now, project: { name: 'ทุกโปรเจกต์', path: 'all', branch: '' },
    sources: emptySources(), people: [], lanes: [], quests: [], events: [],
    round: { total: 0, done: 0, stuck: 0 }, rooms: [] };
  const dispatchDirs = new Set(), lanesFiles = new Set();
  for (const { slot, key, root } of activeRooms(ctx, projects, now, prefs)) {
    const state = collect(root === ctx.root ? ctx : makeCtx(root), now, inputs);
    const { name, path, branch } = state.project;
    const prefix = id => key + '/' + id;
    const details = { room: slot, projectName: name };
    const stats = { people: state.people.length, working: 0, waiting: 0, blocked: 0, done: 0 };
    for (const p of state.people) {
      out.people.push({ ...p, ...details, id: prefix(p.id), ...(p.quests && { quests: p.quests.map(prefix) }) });
      if (p.status === 'stale') stats.blocked++;
      else if (Object.hasOwn(stats, p.status)) stats[p.status]++;
    }
    out.rooms.push({ slot, key, name, path, branch, stats });
    for (const q of state.quests) out.quests.push({ ...q, ...details, id: prefix(q.id),
      ...(q.worker && { worker: prefix(q.worker) }), ...(q.leadId && { leadId: prefix(q.leadId) }) });
    for (const l of state.lanes) out.lanes.push({ ...l, room: slot, primary: l.primary.map(prefix), backup: l.backup.map(prefix) });
    for (const e of state.events) out.events.push({ ...e, room: slot, who: prefix(e.who) });
    for (const k of Object.keys(out.round)) out.round[k] += state.round[k];
    for (const k of ['transcripts', 'codexSessions', 'reports']) out.sources[k] += state.sources[k];
    for (const k of ['claudeFound', 'codexFound', 'dispatchFound']) out.sources[k] ||= state.sources[k];
    for (const k of Object.keys(out.sources.team)) out.sources.team[k] += state.sources.team[k];
    if (state.sources.dispatchDir) dispatchDirs.add(state.sources.dispatchDir);
    if (state.sources.lanesFile) lanesFiles.add(state.sources.lanesFile);
  }
  out.sources.dispatchDir = [...dispatchDirs].join(' · ');
  out.sources.lanesFile = [...lanesFiles].join(' · ');
  out.events = out.events.sort((a, b) => b.t - a.t).slice(0, 80);
  return out;
}
function collectState(q, prefs) {
  const now = Date.now();
  if (q !== 'all' && isVirtualProject(PINNED || q)) {
    const ctx = makeCtx(PINNED || q);
    return collectVirtualTeam(ctx, now, loadVirtualTeams(loadReports(now, DISCOVERY_MS)).get(ctx.root));
  }
  const inputs = officeInputs(now);
  if (q !== 'all' && PINNED && PINNED !== 'all') return collect(makeCtx(resolveProject(q)), now, inputs);
  const projects = listProjects(now, inputs);
  if (q === 'all' || PINNED === 'all') return collectAll(makeCtx(resolveProject('auto', projects)), projects, now, inputs, prefs);
  return collect(makeCtx(resolveProject(q, projects)), now, inputs);
}

// ---------- version & self-update ----------
const APP_DIR = path.join(AO_HOME, 'app');
const INSTALLER = path.join(APP_DIR, process.platform === 'win32' ? 'install.ps1' : 'install.sh');
const UPDATE_REPO = /^[\w.-]+\/[\w.-]+$/.test(process.env.AO_REPO || '') ? process.env.AO_REPO : 'Sathaporn24/agent-office';
const UPDATE_BRANCH = process.env.AO_BRANCH || 'main';
const VERSION_CACHE_MS = 30 * 60e3;
const VERSION_ERR_CACHE_MS = 2 * 60e3;
// Per-process token embedded into dashboardHtml so only the local dashboard page can trigger POST /api/update.
const UPDATE_TOKEN = randomBytes(24).toString('hex');
const isInstalled = () => normPath(__dirname) === normPath(APP_DIR) && exists(INSTALLER);

function readGitCommit(dir) {
  const dotGit = path.join(dir, '.git');
  let gitDir = '';
  try {
    const st = fs.statSync(dotGit);
    if (st.isDirectory()) gitDir = dotGit;
    else if (st.isFile()) {
      const m = readText(dotGit).match(/^gitdir:\s*(.+)$/m);
      if (m) gitDir = path.resolve(dir, m[1].trim());
    }
  } catch { return null; }
  if (!gitDir) return null;
  const head = readText(path.join(gitDir, 'HEAD')).trim();
  if (!head) return null;
  let sha = head;
  if (head.startsWith('ref:')) {
    const ref = head.slice(4).trim();
    const commonText = readText(path.join(gitDir, 'commondir')).trim();
    const commonDir = commonText ? path.resolve(gitDir, commonText) : gitDir;
    sha = readText(path.join(gitDir, ref)).trim() || readText(path.join(commonDir, ref)).trim();
    if (!sha) {
      const line = readText(path.join(commonDir, 'packed-refs')).split(/\r?\n/)
        .find(l => l && !l.startsWith('#') && !l.startsWith('^') && l.split(/\s+/)[1] === ref);
      if (line) sha = line.split(/\s+/)[0];
    }
  }
  return /^[0-9a-f]{7,40}$/i.test(sha) ? sha.toLowerCase() : null;
}
function localVersion() {
  const gitSha = readGitCommit(__dirname);
  if (gitSha) return gitSha;
  const v = readText(path.join(__dirname, 'VERSION')).replace(/^\uFEFF/, '').split(/\r?\n/)[0].trim();
  if (!v) return null;
  return /^[0-9a-f]{7,40}$/i.test(v) ? v.toLowerCase() : v;
}
function sameVersion(a, b) {
  if (!a || !b) return false;
  const x = String(a).trim().toLowerCase(), y = String(b).trim().toLowerCase();
  if (x === y) return true;
  const hex = /^[0-9a-f]{7,40}$/;
  return hex.test(x) && hex.test(y) && (x.startsWith(y) || y.startsWith(x));
}

let versionCache = null;
let versionInFlight = null;
function fetchLatestCommit() {
  return new Promise(resolve => {
    let settled = false;
    const done = latest => { if (!settled) { settled = true; resolve(latest); } };
    try {
      const req = https.get({
        hostname: 'api.github.com',
        path: `/repos/${UPDATE_REPO}/commits/${encodeURIComponent(UPDATE_BRANCH)}`,
        headers: { 'User-Agent': 'agent-office', Accept: 'application/vnd.github+json' },
      }, res => {
        if (res.statusCode !== 200) { res.resume(); return done(null); }
        let body = '';
        res.setEncoding('utf8');
        res.on('data', chunk => {
          body += chunk;
          if (body.length > 256 * 1024) { req.destroy(); done(null); }
        });
        res.on('end', () => {
          try {
            const sha = JSON.parse(body)?.sha;
            done(typeof sha === 'string' && /^[0-9a-f]{7,40}$/i.test(sha) ? sha.toLowerCase() : null);
          } catch { done(null); }
        });
        res.on('error', () => done(null));
      });
      req.setTimeout(5000, () => { req.destroy(); done(null); });
      req.on('error', () => done(null));
    } catch { done(null); }
  });
}
async function getVersionInfo() {
  const now = Date.now();
  const ttl = versionCache && versionCache.latest ? VERSION_CACHE_MS : VERSION_ERR_CACHE_MS;
  if (!versionCache || now - versionCache.checkedAt >= ttl) {
    if (!versionInFlight) {
      versionInFlight = fetchLatestCommit().then(latest => {
        versionCache = { latest, checkedAt: Date.now() };
        return versionCache;
      }).finally(() => { versionInFlight = null; });
    }
    await versionInFlight;
  }
  const local = localVersion();
  const { latest, checkedAt } = versionCache;
  return {
    local,
    latest,
    updateAvailable: Boolean(local && latest && !sameVersion(local, latest)),
    installed: isInstalled(),
    checkedAt,
  };
}

let updateStartedAt = 0;
function tokenMatches(value) {
  if (typeof value !== 'string') return false;
  const a = Buffer.from(value), b = Buffer.from(UPDATE_TOKEN);
  return a.length === b.length && timingSafeEqual(a, b);
}
function isLocalOrigin(req) {
  const p = server.address()?.port || PORT;
  const host = String(req.headers.host || '').toLowerCase();
  const origin = String(req.headers.origin || '').toLowerCase();
  const okHost = host === `127.0.0.1:${p}` || host === `localhost:${p}` || (p === 80 && (host === '127.0.0.1' || host === 'localhost'));
  const okOrigin = origin === `http://127.0.0.1:${p}` || origin === `http://localhost:${p}` || (p === 80 && (origin === 'http://127.0.0.1' || origin === 'http://localhost'));
  return okHost && okOrigin;
}
function handleUpdate(req, res, json) {
  if (req.method !== 'POST') {
    res.writeHead(405, { Allow: 'POST', 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    return res.end(JSON.stringify({ error: 'method not allowed' }));
  }
  if (!isLocalOrigin(req)) return json(403, { error: 'invalid origin or host' });
  if (!tokenMatches(req.headers['x-ao-token'])) return json(403, { error: 'invalid token' });
  const cl = Number(req.headers['content-length'] || 0);
  if (!Number.isFinite(cl) || cl !== 0) return json(400, { error: 'unexpected request body' });
  let hasBody = false;
  req.on('data', chunk => {
    if (chunk.length && !hasBody) {
      hasBody = true;
      json(400, { error: 'unexpected request body' });
      req.destroy();
    }
  });
  req.on('end', () => {
    if (hasBody) return;
    if (!isInstalled()) return json(409, { error: 'not installed', installed: false });
    const now = Date.now();
    if (updateStartedAt && now - updateStartedAt < 120e3) return json(409, { error: 'update already in progress' });
    // Run only the fixed installer inside this install with fixed flags; never pass request data to a shell.
    const [cmd, cmdArgs] = process.platform === 'win32'
      ? ['powershell', ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', INSTALLER, '-NoOpen']]
      : ['sh', [INSTALLER, '--no-open']];
    const env = { ...process.env };
    const pathKey = Object.keys(env).find(k => k.toLowerCase() === 'path') || 'PATH';
    const nodeDir = path.dirname(process.execPath);
    env[pathKey] = env[pathKey] ? nodeDir + path.delimiter + env[pathKey] : nodeDir;
    try {
      updateStartedAt = now;
      // Spawn outside APP_DIR so Windows does not lock the folder while the installer replaces it.
      const child = spawn(cmd, cmdArgs, {
        cwd: AO_HOME,
        env,
        detached: true,
        stdio: 'ignore',
        windowsHide: true,
      });
      child.on('error', () => { updateStartedAt = 0; });
      child.on('exit', () => { updateStartedAt = 0; });
      child.unref();
    } catch (err) {
      updateStartedAt = 0;
      return json(500, { error: String(err && err.message || err) });
    }
    return json(202, { status: 'updating' });
  });
}

// ---------- entry points ----------
const HTML = path.join(__dirname, 'dashboard.html');
const ASSETS = path.join(__dirname, 'assets');
const ASSET_TYPES = {
  '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.bin': 'application/octet-stream',
  '.png': 'image/png', '.webp': 'image/webp', '.jpg': 'image/jpeg', '.ktx2': 'image/ktx2', '.svg': 'image/svg+xml',
  '.json': 'application/json; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.hdr': 'application/octet-stream',
  '.css': 'text/css; charset=utf-8', '.woff2': 'font/woff2', '.woff': 'font/woff',
};
// dashboard.html links the CDN so it still works as a single file (file://, artifact preview). When tools/vendor.js has
// copied a file into assets/vendor/npm, serve the page pointing at that copy so the office works offline.
const CDN = 'https://cdn.jsdelivr.net/npm/';
const VENDOR = path.join(ASSETS, 'vendor', 'npm');
function dashboardHtml() {
  return cached('html', mtime(HTML) + ':' + mtime(VENDOR), () => readText(HTML)
    .replace(/<head>/i, `<head>\n<meta name="ao-token" content="${UPDATE_TOKEN}">`)
    .replace(/https:\/\/cdn\.jsdelivr\.net\/npm\/([^"'\s)]+)/g,
      // "./" matters: an import map treats a value without it as a bare module name and drops it.
      (url, rest) => exists(path.join(VENDOR, ...decodeURIComponent(rest).split('/').filter(Boolean))) ? './assets/vendor/npm/' + rest : url));
}
if (args.includes('--diagnose')) {
  // Read-only dump to check how this machine's Claude Code records background workers and subagents.
  const ctx = makeCtx(resolveProject(arg('project', 'auto')));
  const now = Date.now(), out = { claudeProjects: CLAUDE_PROJECTS, project: ctx.root, plugins: pluginDirs(), transcripts: [] };
  for (const t of ctx.virtual ? [] : loadTranscripts(ctx, now)) {
    const raw = readText(t.file).split('\n');
    const ids = t.shells.map(x => x.shellId).filter(Boolean);
    const types = {};
    for (const l of raw) { try { const e = JSON.parse(l); types[e.type] = (types[e.type] || 0) + 1; } catch {} }
    out.transcripts.push({ file: t.file, sidechain: t.sidechain, title: t.title, ended: t.ended, types,
      delegations: t.delegations.map(d => ({ type: d.type, description: d.description, start: d.start, end: d.end })),
      shells: t.shells.map(x => ({ ...x, command: clip(x.command, 400), parsed: parseWorkerCommand(x) })),
      mentions: raw.filter(l => ids.some(id => l.includes(id)) || /task-notification|BashOutput|TaskOutput/i.test(l))
        .slice(-25).map(l => clip(l, 700)) });
  }
  const file = path.join(__dirname, 'diagnose.json');
  fs.writeFileSync(file, JSON.stringify(out, null, 2));
  console.log('wrote ' + file);
  process.exit(0);
}
if (args.includes('--once')) {
  console.log(JSON.stringify(collectState(arg('project', 'auto')), null, 2));
  process.exit(0);
}

const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://localhost');
  const json = (code, body) => { res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' }); res.end(JSON.stringify(body)); };
  try {
    if (u.pathname === '/api/projects') {
      const projects = listProjects();
      return json(200, { pinned: !!PINNED, auto: resolveProject('auto', projects), projects, maxRooms: MAX_ROOMS, roomHours: ROOM_HOURS });
    }
    if (u.pathname === '/api/state') return json(200, collectState(u.searchParams.get('project') || 'auto', parseRoomPrefs(u.searchParams)));
    if (u.pathname === '/api/version') {
      if (req.method !== 'GET') {
        res.writeHead(405, { Allow: 'GET', 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
        return res.end(JSON.stringify({ error: 'method not allowed' }));
      }
      return getVersionInfo().then(info => json(200, info), err => json(500, { error: String(err && err.stack || err) }));
    }
    if (u.pathname === '/api/update') return handleUpdate(req, res, json);
  } catch (err) { return json(500, { error: String(err && err.stack || err) }); }
  if (u.pathname === '/' || u.pathname === '/index.html') {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
    return res.end(dashboardHtml());
  }
  if (u.pathname.startsWith('/assets/')) {
    let file;
    try { file = path.resolve(ASSETS, '.' + decodeURIComponent(u.pathname.slice('/assets'.length))); } catch { file = ''; }
    // Resolve then re-check the prefix so "..", encoded slashes or drive letters cannot reach files outside assets/.
    const type = ASSET_TYPES[path.extname(file).toLowerCase()];
    if (type && file.startsWith(ASSETS + path.sep) && fs.statSync(file, { throwIfNoEntry: false })?.isFile()) {
      res.writeHead(200, { 'Content-Type': type, 'Cache-Control': 'no-cache' });
      return fs.createReadStream(file).pipe(res);
    }
  }
  res.writeHead(404); res.end('not found');
});
server.on('error', err => {
  if (err.code === 'EADDRINUSE') { console.log(`Agent Office is already running → http://localhost:${PORT}`); process.exit(0); }
  throw err;
});
server.listen(PORT, '127.0.0.1', () => {
  console.log(`Agent Office → http://localhost:${PORT}`);
  console.log(`claude  : ${CLAUDE_PROJECTS}${exists(CLAUDE_PROJECTS) ? '' : '  (not found)'}`);
  console.log(`codex   : ${CODEX_DIR}${exists(CODEX_DIR) ? '' : '  (not found)'}`);
  console.log(`reports : ${RUNS_DIR}  (ao run / ao report)`);
  console.log(`roots   : ${ROOTS.join(', ')}`);
  console.log(`plugins : ${pluginDirs().map(p => p.name).join(', ') || '-'}`);
  console.log(`offline : ${exists(VENDOR) ? 'yes (assets/vendor)' : 'no — run node tools/vendor.js'}`);
  console.log(PINNED ? `project : ${PINNED === 'all' ? PINNED : resolveProject('auto')} (pinned)`
    : `project : follows your latest session (${makeCtx(resolveProject('auto')).name} now)`);
});
