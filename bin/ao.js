#!/usr/bin/env node
/*
 * ao — let any agent tool show up in Agent Office. No dependencies, Node 18+.
 *
 *   ao run [options] -- <command> [args...]   run a command; the office shows it RUNNING, then DONE or FAILED by exit code
 *   ao report <state> [options]               one status line, for a tool's hooks or your own scripts
 *                                             state: start | working (running) | waiting | done | failed | limit | denied | stopped
 *   ao list                                   recent runs, as the office reads them
 *
 * Options  --tool <name>     who does the work (default: the command's name, e.g. opencode → OpenCode)
 *          --title "<text>"  what the task is (default: the command's arguments)
 *          --id <id>         run id; reuse it to update the same run (report defaults to $AO_RUN_ID, then one run per team/tool)
 *          --cwd <path>      project folder (default: the current folder)
 *          --team "<name>"   show in a virtual team room (up to 60 characters); use distinct ids for multiple members
 *          --lead            show as a lead (a session you drive)
 *          --model <name>  --effort <level>  --note "<what it is doing now>"  --error "<text>"  --resume <id>
 *          --tokens <input>,<output>   running total, if the tool tells you
 *
 * Reports are JSON lines in ~/.agent-office/runs/<id>.jsonl ($AGENT_OFFICE_HOME/runs). Nothing leaves this machine.
 */
const fs = require('fs');
const path = require('path');
const os = require('os');
const { spawn } = require('child_process');
const { createHash } = require('crypto');

const AO_HOME = process.env.AGENT_OFFICE_HOME || path.join(os.homedir(), '.agent-office');
const RUNS = path.join(AO_HOME, 'runs');
const KEEP_DAYS = 14;
const STATES = ['start', 'working', 'waiting', 'done', 'failed', 'limit', 'denied', 'stopped'];
const NAMES = { codex: 'Codex', agy: 'agy', antigravity: 'agy', claude: 'claude -p', opencode: 'OpenCode', 'cursor-agent': 'Cursor',
  cursor: 'Cursor', cline: 'Cline', gemini: 'Gemini CLI', grok: 'Grok', qwen: 'Qwen Code', aider: 'Aider', goose: 'Goose',
  amp: 'Amp', droid: 'Droid', copilot: 'Copilot CLI', pi: 'Pi', openbot: 'OpenBot', kiro: 'Kiro', crush: 'Crush' };

const usage = () => {
  console.log(fs.readFileSync(__filename, 'utf8').match(/\/\*([\s\S]*?)\*\//)[1].replace(/^ \* ?/gm, '').trim());
  process.exit(0);
};

function parseArgs(argv) {
  const dash = argv.indexOf('--');
  const own = dash >= 0 ? argv.slice(0, dash) : argv;
  const o = { _: [], command: dash >= 0 ? argv.slice(dash + 1) : [] };
  for (let i = 0; i < own.length; i++) {
    const a = own[i];
    if (a === '--lead') o.lead = true;
    else if (a === '-h' || a === '--help') o.help = true;
    else if (a.startsWith('--')) {
      const [k, v] = a.includes('=') ? [a.slice(2, a.indexOf('=')), a.slice(a.indexOf('=') + 1)] : [a.slice(2), own[++i]];
      if (v === undefined) fail(`--${k} ต้องมีค่า`);
      o[k] = v;
    } else o._.push(a);
  }
  return o;
}
function fail(msg) { console.error('ao: ' + msg); process.exit(2); }

const slug = s => String(s || '').toLowerCase().replace(/[^\w.-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'tool';
const baseName = cmd => path.basename(String(cmd)).replace(/\.(exe|cmd|bat|ps1|js|mjs|sh)$/i, '').toLowerCase();
const toolName = cmd => NAMES[baseName(cmd)] || baseName(cmd);
const niceTool = t => t && (NAMES[String(t).toLowerCase()] || t);
const fileOf = id => path.join(RUNS, slug(id) + '.jsonl');

function write(id, rec) {
  fs.mkdirSync(RUNS, { recursive: true });
  const clean = {};
  for (const [k, v] of Object.entries({ t: Date.now(), ...rec })) if (v !== undefined && v !== '' && v !== null) clean[k] = v;
  fs.appendFileSync(fileOf(id), JSON.stringify(clean) + '\n');
}

// Arguments that follow a flag such as --api-key must not end up in the title, which the office displays.
function titleFrom(args) {
  const out = [];
  for (let i = 0; i < args.length; i++) {
    const a = String(args[i]);
    if (/^--?[\w-]*(key|token|secret|pass|auth)/i.test(a)) { if (!a.includes('=')) i++; continue; }
    out.push(a);
  }
  const t = out.join(' ').replace(/\s+/g, ' ').trim();
  return t.length > 90 ? t.slice(0, 89) + '…' : t;
}

// A follow-up report from another folder (a hook, a script) must not move the run to a different project.
function common(o, isNew) {
  const tokens = o.tokens ? o.tokens.split(',').map(Number) : null;
  return {
    tool: o.tool, title: o.title, cwd: o.cwd ? path.resolve(o.cwd) : isNew ? process.cwd() : undefined, model: o.model, effort: o.effort,
    team: o.team, role: o.lead ? 'lead' : undefined, note: o.note, error: o.error, resume: o.resume,
    tokens: tokens && tokens.every(n => Number.isFinite(n)) ? { input: tokens[0] || 0, output: tokens[1] || 0 } : undefined,
  };
}

function prune() {
  const cutoff = Date.now() - KEEP_DAYS * 86400e3;
  let names = []; try { names = fs.readdirSync(RUNS); } catch { return; }
  for (const n of names) {
    const f = path.join(RUNS, n);
    try { if (n.endsWith('.jsonl') && fs.statSync(f).mtimeMs < cutoff) fs.unlinkSync(f); } catch { /* in use or gone */ }
  }
}

// On Windows most CLIs are .cmd shims, which Node can only start through cmd.exe; quote each argument for it.
function resolveWin(cmd) {
  if (/[\\/]/.test(cmd) && fs.existsSync(cmd)) return cmd;
  const exts = path.extname(cmd) ? [''] : (process.env.PATHEXT || '.COM;.EXE;.BAT;.CMD').split(';');
  for (const dir of (process.env.PATH || '').split(path.delimiter)) {
    for (const ext of exts) { const f = path.join(dir, cmd + ext); if (dir && fs.existsSync(f)) return f; }
  }
  return cmd;
}
const quoteWin = a => /^[\w\-./\\:=@,+]+$/.test(a) ? a : '"' + String(a).replace(/(\\*)"/g, '$1$1\\"').replace(/(\\+)$/, '$1$1') + '"';

function run(o) {
  if (!o.command.length) fail('ใส่คำสั่งหลัง -- เช่น  ao run -- opencode run "แก้บั๊ก login"');
  const [cmd, ...args] = o.command;
  const tool = niceTool(o.tool) || toolName(cmd);
  const id = o.id || `${slug(tool)}-${Date.now().toString(36)}-${process.pid}`;
  prune();
  write(id, { ...common({ ...o, tool }, true), title: o.title || titleFrom([baseName(cmd), ...args]), state: 'start', pid: process.pid });

  let child;
  const env = { ...process.env, AO_RUN_ID: id };
  if (process.platform === 'win32') {
    const exe = resolveWin(cmd);
    child = /\.(exe|com)$/i.test(exe)
      ? spawn(exe, args, { stdio: 'inherit', env })
      : spawn([quoteWin(exe), ...args.map(quoteWin)].join(' '), { stdio: 'inherit', env, shell: true });
  } else child = spawn(cmd, args, { stdio: 'inherit', env });

  // The office treats a run whose file has not changed for a while as stuck, so keep touching it.
  const beat = setInterval(() => { const t = new Date(); try { fs.utimesSync(fileOf(id), t, t); } catch { /* removed */ } }, 30e3);
  // Ctrl+C reaches the child too; wait for it to exit so the end state gets written.
  process.on('SIGINT', () => {});
  process.on('SIGTERM', () => child.kill('SIGTERM'));
  let ended = false;
  const end = (state, exit, error) => {
    if (ended) return;
    ended = true;
    clearInterval(beat);
    write(id, { state, exit, error });
  };
  child.on('error', err => { end('failed', 127, String(err.message || err)); process.exit(127); });
  child.on('exit', (code, signal) => {
    if (signal) { end('stopped', null, 'signal ' + signal); process.exit(1); }
    end(code === 0 ? 'done' : 'failed', code);
    process.exit(code == null ? 1 : code);
  });
}

function report(o) {
  const state = o._[1] === 'running' ? 'working' : o._[1];
  if (!STATES.includes(state)) fail(`state ต้องเป็น ${STATES.join(' | ')}`);
  const tool = o.tool || (o.id ? '' : 'tool');
  const teamPrefix = o.team ? createHash('sha256').update(o.team).digest('hex').slice(0, 16) + '-' : '';
  const id = o.id || process.env.AO_RUN_ID || teamPrefix + slug(tool);
  const first = !fs.existsSync(fileOf(id));
  if (first && !o.tool) fail('run ใหม่ต้องมี --tool <ชื่อเครื่องมือ>');
  const exit = o.exit != null ? Number(o.exit) : undefined;
  write(id, { ...common({ ...o, tool: niceTool(o.tool) }, first), state, exit, pid: o.pid ? Number(o.pid) : undefined });
}

function list() {
  let names = []; try { names = fs.readdirSync(RUNS).filter(n => n.endsWith('.jsonl')); } catch { /* none yet */ }
  const rows = names.map(n => {
    const f = path.join(RUNS, n), r = { id: n.replace(/\.jsonl$/, ''), mtime: fs.statSync(f).mtimeMs };
    for (const line of fs.readFileSync(f, 'utf8').split('\n')) { try { Object.assign(r, JSON.parse(line)); } catch { /* partial */ } }
    return r;
  }).sort((a, b) => b.mtime - a.mtime).slice(0, 20);
  if (!rows.length) return console.log(`ยังไม่มีรายงานใน ${RUNS}`);
  const ago = ms => { const m = Math.round((Date.now() - ms) / 60e3); return m < 60 ? m + 'm' : Math.round(m / 60) + 'h'; };
  for (const r of rows) console.log(`${ago(r.mtime).padStart(4)}  ${String(r.state).padEnd(8)} ${String(r.tool).padEnd(12)} ${r.role === 'lead' ? '[lead] ' : ''}${r.title || ''}  (${r.cwd})`);
}

const o = parseArgs(process.argv.slice(2));
if (o.team) o.team = Array.from(o.team.trim()).slice(0, 60).join('');
const cmd = o._[0];
if (o.help || !cmd || cmd === 'help') usage();
else if (cmd === 'run') run(o);
else if (cmd === 'report') report(o);
else if (cmd === 'list') list();
else fail(`ไม่รู้จักคำสั่ง "${cmd}" (ใช้ run, report, list)`);
