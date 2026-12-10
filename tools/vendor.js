#!/usr/bin/env node
/*
 * Copy every file dashboard.html loads from cdn.jsdelivr.net into assets/vendor/npm/<same path>,
 * so the dashboard works offline. server.js swaps the CDN prefix for the local copy when it serves the page,
 * while dashboard.html itself keeps the CDN links (file:// and artifact previews have no local server).
 *
 *   node tools/vendor.js            download what is missing
 *   node tools/vendor.js --force    download everything again (after bumping a version in dashboard.html)
 *   node tools/vendor.js --check    only report missing files, exit 1 if any
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const HTML = path.join(ROOT, 'dashboard.html');
const SCRIPTS = path.join(ROOT, 'assets', 'js');
const CDN = 'https://cdn.jsdelivr.net/npm/';
const OUT = path.join(ROOT, 'assets', 'vendor', 'npm');
const force = process.argv.includes('--force');
const checkOnly = process.argv.includes('--check');

const html = fs.readFileSync(HTML, 'utf8');
const importMap = JSON.parse((html.match(/<script type="importmap">([\s\S]*?)<\/script>/) || [])[1] || '{"imports":{}}').imports;
const resolveBare = spec => {
  if (importMap[spec]) return importMap[spec];
  const prefix = Object.keys(importMap).filter(k => k.endsWith('/') && spec.startsWith(k)).sort((a, b) => b.length - a.length)[0];
  return prefix ? importMap[prefix] + spec.slice(prefix.length) : null;
};

const queue = new Set();
for (const m of html.matchAll(/https:\/\/cdn\.jsdelivr\.net\/npm\/[^"'\s)]+/g)) if (!m[0].endsWith('/')) queue.add(m[0]);
function* moduleSpecs(text) {
  for (const m of text.matchAll(/(?:import|export)\s[^'"]*?from\s*['"]([^'"]+)['"]/g)) yield m[1];
  for (const m of text.matchAll(/import\s*\(\s*['"]([^'"]+)['"]\s*\)/g)) yield m[1];
  for (const m of text.matchAll(/^\s*import\s*['"]([^'"]+)['"]/gm)) yield m[1];
}
function* scriptSources(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const file = path.join(dir, entry.name);
    if (entry.isDirectory()) yield* scriptSources(file);
    else if (entry.isFile() && entry.name.endsWith('.js')) yield fs.readFileSync(file, 'utf8');
  }
}
for (const source of [html, ...scriptSources(SCRIPTS)]) {
  for (const spec of moduleSpecs(source)) {
    const url = resolveBare(spec);
    if (url && url.startsWith(CDN)) queue.add(url);
  }
}

const localOf = url => path.join(OUT, ...decodeURIComponent(url.slice(CDN.length).split('?')[0]).split('/'));
const depsOf = (url, text) => {
  const out = [];
  const add = spec => {
    if (!spec || spec.startsWith('data:')) return;
    const abs = /^\.{0,2}\//.test(spec) ? new URL(spec, url).href : resolveBare(spec);
    if (abs && abs.startsWith(CDN)) out.push(abs);
  };
  if (/\.m?js$/i.test(url)) {
    for (const spec of moduleSpecs(text)) add(spec);
  }
  if (/\.css$/i.test(url)) for (const m of text.matchAll(/url\(\s*['"]?([^'")]+)['"]?\s*\)/g)) add(m[1]);
  return out;
};

(async () => {
  const done = new Set(), missing = [];
  let fetched = 0, bytes = 0;
  const todo = [...queue];
  while (todo.length) {
    const url = todo.shift();
    if (done.has(url)) continue;
    done.add(url);
    const file = localOf(url);
    let buf;
    if (!force && fs.existsSync(file)) buf = fs.readFileSync(file);
    else if (checkOnly) { missing.push(url); continue; }
    else {
      const res = await fetch(url);
      // A dependency found by regex may come from a code comment, so only the page's own links must exist.
      if (!res.ok && !queue.has(url)) { console.warn(`skip ${res.status} ${url}`); continue; }
      if (!res.ok) throw new Error(`${res.status} ${url}`);
      buf = Buffer.from(await res.arrayBuffer());
      fs.mkdirSync(path.dirname(file), { recursive: true });
      fs.writeFileSync(file, buf);
      fetched++;
    }
    bytes += buf.length;
    if (/\.(m?js|css)$/i.test(url)) todo.push(...depsOf(url, buf.toString('utf8')));
  }
  if (checkOnly) {
    console.log(missing.length ? `missing ${missing.length}:\n  ${missing.join('\n  ')}` : `ok · ${done.size} files`);
    process.exit(missing.length ? 1 : 0);
  }
  console.log(`${done.size} files (${fetched} downloaded) · ${(bytes / 1048576).toFixed(2)} MB in ${path.relative(ROOT, OUT)}`);
})().catch(err => { console.error(String(err && err.message || err)); process.exit(1); });
