#!/bin/sh
# Agent Office installer for macOS and Linux. No root needed.
#
#   curl -fsSL https://raw.githubusercontent.com/Sathaporn24/agent-office/main/install.sh | sh
#
# Run it again to update. To remove:
#   curl -fsSL https://raw.githubusercontent.com/Sathaporn24/agent-office/main/install.sh | sh -s -- --uninstall
#
# What it does: checks Node.js 18+, puts the app in ~/.agent-office/app, adds the `ao` command to ~/.local/bin,
# starts the server at login (launchd on macOS, systemd --user or XDG autostart on Linux), starts it now and opens
# http://localhost:4317. Your data stays on this machine: the server listens on 127.0.0.1 only and only reads local logs.
#
# Options: --source <folder|.tar.gz>  install from a local copy     --no-autostart  --no-open  --uninstall
# Env:     AO_REPO, AO_BRANCH, AGENT_OFFICE_HOME (default ~/.agent-office), AO_BIN_DIR (default ~/.local/bin)
set -eu

REPO=${AO_REPO:-Sathaporn24/agent-office}
BRANCH=${AO_BRANCH:-main}
AO_HOME=${AGENT_OFFICE_HOME:-$HOME/.agent-office}
APP=$AO_HOME/app
BIN_DIR=${AO_BIN_DIR:-$HOME/.local/bin}
LABEL=com.agent-office.server
PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
UNIT=$HOME/.config/systemd/user/agent-office.service
DESKTOP=$HOME/.config/autostart/agent-office.desktop
SOURCE=''
AUTOSTART=1
OPEN=1
UNINSTALL=0

while [ $# -gt 0 ]; do
  case "$1" in
    --source) SOURCE=$2; shift ;;
    --no-autostart) AUTOSTART=0 ;;
    --no-open) OPEN=0 ;;
    --uninstall) UNINSTALL=1 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

say() { printf '  %s\n' "$*"; }
step() { printf '> %s\n' "$*"; }
OS=$(uname -s)

port() {
  p=$(node -e "try{const c=require(process.argv[1]);process.stdout.write(String(c.port||4317))}catch{process.stdout.write('4317')}" "$AO_HOME/config.json" 2>/dev/null || true)
  echo "${p:-4317}"
}
answering() { curl -fs -o /dev/null --max-time 1 "http://127.0.0.1:$1/api/projects" 2>/dev/null; }

# Only the server started from this install is stopped; a copy running from a git clone is left alone.
stop_server() {
  if [ "$OS" = Darwin ] && [ -f "$PLIST" ]; then launchctl unload "$PLIST" 2>/dev/null || true; fi
  if [ "$OS" = Linux ] && command -v systemctl >/dev/null 2>&1; then systemctl --user stop agent-office.service 2>/dev/null || true; fi
  if command -v pkill >/dev/null 2>&1; then pkill -f "$APP/server.js" 2>/dev/null || true; fi
  # Give the old process a moment to release the port before restarting.
  sleep 0.3
}
# GitHub codeload tarballs embed "comment=<40-char-sha>" in the leading pax_global_header.
tar_commit() {
  node -e '
    const fs = require("fs"), zlib = require("zlib");
    const chunks = []; let len = 0;
    const r = fs.createReadStream(process.argv[1]), z = zlib.createGunzip();
    const finish = () => {
      const m = Buffer.concat(chunks).toString("latin1").match(/\bcomment=([0-9a-f]{40})\b/i);
      if (m) process.stdout.write(m[1].toLowerCase());
      process.exit(0);
    };
    r.on("error", () => process.exit(0));
    z.on("error", () => process.exit(0));
    z.on("data", c => { chunks.push(c); len += c.length; if (len >= 2048) finish(); });
    z.on("end", finish);
    r.pipe(z);
  ' "$1" 2>/dev/null || true
}
git_commit() {
  node -e '
    const fs = require("fs"), path = require("path");
    const read = f => { try { return fs.readFileSync(f, "utf8").trim(); } catch { return ""; } };
    try {
      const dir = process.argv[1], dg = path.join(dir, ".git"), st = fs.statSync(dg);
      let gd = st.isDirectory() ? dg : "";
      if (!gd && st.isFile()) { const m = read(dg).match(/^gitdir:\s*(.+)$/m); if (m) gd = path.resolve(dir, m[1].trim()); }
      let sha = read(path.join(gd, "HEAD"));
      if (sha.startsWith("ref:")) {
        const ref = sha.slice(4).trim(), ct = read(path.join(gd, "commondir"));
        const cd = ct ? path.resolve(gd, ct) : gd;
        sha = read(path.join(gd, ref)) || read(path.join(cd, ref));
        if (!sha) {
          const l = read(path.join(cd, "packed-refs")).split(/\r?\n/).find(x => x && !x.startsWith("#") && !x.startsWith("^") && x.split(/\s+/)[1] === ref);
          if (l) sha = l.split(/\s+/)[0];
        }
      }
      if (/^[0-9a-f]{40}$/i.test(sha)) process.stdout.write(sha.toLowerCase());
    } catch {}
  ' "$1" 2>/dev/null || true
}
remote_commit() {
  sha=$(curl -fsSL --max-time 5 -H 'User-Agent: agent-office' -H 'Accept: application/vnd.github.sha' "https://api.github.com/repos/$REPO/commits/$BRANCH" 2>/dev/null | tr -d '[:space:]' || true)
  if printf '%s' "$sha" | grep -Eq '^[0-9a-fA-F]{40}$'; then printf '%s' "$sha" | tr 'A-F' 'a-f'; fi
}

if [ "$UNINSTALL" = 1 ]; then
  step 'Removing Agent Office'
  stop_server
  if [ "$OS" = Linux ] && [ -f "$UNIT" ]; then
    systemctl --user disable agent-office.service 2>/dev/null || true
    rm -f "$UNIT"; systemctl --user daemon-reload 2>/dev/null || true
  fi
  rm -f "$PLIST" "$DESKTOP"
  if [ -f "$BIN_DIR/ao" ] && grep -qF "$APP/bin/ao.js" "$BIN_DIR/ao" 2>/dev/null; then rm -f "$BIN_DIR/ao"; fi
  rm -rf "$APP"
  say "removed $APP; kept $AO_HOME (runs, config.json), delete it yourself if you no longer need it"
  exit 0
fi

echo
echo 'Agent Office installer'

# 1. Node.js 18+
step 'Checking Node.js'
NODE=$(command -v node || true)
major=0
if [ -n "$NODE" ]; then major=$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0); fi
if [ "$major" -lt 18 ]; then
  say 'Node.js 18 or newer is required.'
  if [ "$OS" = Darwin ]; then say 'Install it with:  brew install node   (or the LTS installer from https://nodejs.org)'
  else say 'Install it with your package manager, nvm, or from https://nodejs.org (LTS).'; fi
  say 'Then run this installer again.'
  exit 1
fi
say "node $(node --version)"

# 2. Get the app
TMP=$(mktemp -d 2>/dev/null || mktemp -d -t agent-office)
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/src"
VERSION=''
if [ -n "$SOURCE" ] && [ -d "$SOURCE" ]; then
  step "Copying from $SOURCE"
  (cd "$SOURCE" && tar --exclude=.git --exclude=.tmp --exclude=node_modules --exclude=__pycache__ --exclude=_preview --exclude=diagnose.json -cf - .) | (cd "$TMP/src" && tar -xf -)
  SRC=$TMP/src
  VERSION=$(git_commit "$SOURCE")
else
  ARCHIVE=$TMP/app.tar.gz
  if [ -n "$SOURCE" ]; then
    step "Using $SOURCE"
    ARCHIVE=$SOURCE
  else
    step "Downloading $REPO ($BRANCH)"
    curl -fsSL "https://codeload.github.com/$REPO/tar.gz/refs/heads/$BRANCH" -o "$ARCHIVE"
  fi
  VERSION=$(tar_commit "$ARCHIVE")
  if [ -z "$VERSION" ] && [ -z "$SOURCE" ]; then VERSION=$(remote_commit); fi
  tar -xzf "$ARCHIVE" -C "$TMP/src"
  SRC=$(find "$TMP/src" -mindepth 1 -maxdepth 1 -type d | head -n 1)
fi
[ -f "$SRC/server.js" ] || { echo 'the download does not contain server.js' >&2; exit 1; }
if [ -n "$VERSION" ]; then printf '%s\n' "$VERSION" > "$SRC/VERSION"; fi

# 3. Replace the old copy; runs/ and config.json live outside app/ and are kept
step "Installing to $APP"
stop_server
mkdir -p "$AO_HOME"
rm -rf "$APP"
mv "$SRC" "$APP"

# 4. The ao command
mkdir -p "$BIN_DIR"
printf '#!/bin/sh\nexec node "%s/bin/ao.js" "$@"\n' "$APP" > "$BIN_DIR/ao"
chmod +x "$BIN_DIR/ao"
case ":$PATH:" in
  *":$BIN_DIR:"*) say "added 'ao' to $BIN_DIR" ;;
  *) say "added 'ao' to $BIN_DIR, which is not on your PATH yet; add this line to your shell profile:"
     say "  export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac

# 5. Start at login, and start now
PORT=$(port)
LOG=$AO_HOME/server.log
started=0
if [ "$AUTOSTART" = 1 ] && [ "$OS" = Darwin ]; then
  mkdir -p "$(dirname "$PLIST")"
  cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$NODE</string><string>$APP/server.js</string></array>
  <key>WorkingDirectory</key><string>$APP</string>
  <key>RunAtLoad</key><true/>
  <key>AbandonProcessGroup</key><true/>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict></plist>
EOF
  launchctl load -w "$PLIST" && started=1
  say 'the server will start by itself when you log in (launchd)'
elif [ "$AUTOSTART" = 1 ] && [ "$OS" = Linux ] && command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  mkdir -p "$(dirname "$UNIT")"
  cat > "$UNIT" <<EOF
[Unit]
Description=Agent Office local server

[Service]
ExecStart="$NODE" "$APP/server.js"
WorkingDirectory=$APP
Restart=on-failure
KillMode=process

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now agent-office.service && started=1
  say 'the server will start by itself when you log in (systemd --user)'
elif [ "$AUTOSTART" = 1 ] && [ "$OS" = Linux ]; then
  mkdir -p "$(dirname "$DESKTOP")"
  cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Agent Office server
Exec=sh -c 'cd "$APP" && exec "$NODE" "$APP/server.js" >>"$LOG" 2>&1'
X-GNOME-Autostart-enabled=true
NoDisplay=true
EOF
  say 'the server will start by itself when you log in (XDG autostart)'
fi
if [ "$started" = 0 ] && ! answering "$PORT"; then
  (cd "$APP" && nohup "$NODE" "$APP/server.js" >>"$LOG" 2>&1 &)
fi
i=0
while ! answering "$PORT" && [ $i -lt 30 ]; do sleep 0.3; i=$((i + 1)); done

URL=http://localhost:$PORT
if answering "$PORT"; then step "Agent Office is running: $URL"; else say "the server did not answer on $URL; see $LOG"; fi
if [ "$OPEN" = 1 ]; then
  if [ "$OS" = Darwin ]; then open "$URL" 2>/dev/null || true
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 || true; fi
fi
echo
say 'Tips'
say ' - Install it as an app: in Chrome or Edge click the install icon in the address bar.'
say ' - Claude Code and Codex show up by themselves. Any other agent tool:  ao run -- <command>'
say ' - Update: use the update button in the dashboard, or run the same install command again.'
