// Record one scene of the storyboard on the disposable desktop.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { execFileSync, spawn } from 'node:child_process';
import { connectDesktopBrowser } from '../../../paperless-introduction/cadence-brief/scripts/desktop-browser.mjs';

const { CADENCE_RUN_DIR: run, CADENCE_WORKSPACE: workspace, CADENCE_BRIEF_DIR: brief } = process.env;
const state = JSON.parse(fs.readFileSync(path.join(run, 'paperless-state.json'), 'utf8'));
const storyboard = JSON.parse(fs.readFileSync(
  path.join(workspace, 'storyboards', `${process.env.CADENCE_STORYBOARD_ID}.json`), 'utf8'));
const scene = storyboard.scenes.find((item) => item.id === process.env.CADENCE_SCENE_ID);
if (scene?.template !== 'sw-capture') throw new Error('Software capture scene not found');
const { frameRate } = JSON.parse(fs.readFileSync(path.join(workspace, 'workspace.json'), 'utf8')).profiles[storyboard.profile];
const seconds = scene.durationFrames / frameRate;
const { workflow, steps } = scene.swCapture;
const output = path.join(workspace, scene.footage.file);
fs.mkdirSync(path.dirname(output), { recursive: true });

const compose = ['compose', '-p', state.project, '-f', path.join(brief, 'compose.yml')];
// compose.yml requires both variables, but the containers already run with their real values.
const env = { ...process.env, CADENCE_DEMO_PASSWORD: 'unused', CADENCE_DEMO_SECRET: 'unused', COMPOSE_PROFILES: 'desktop' };
const docker = (args, options = {}) => execFileSync('docker', args, { env, ...options });
const desktop = (...args) => docker([...compose, 'exec', '-T', 'desktop', ...args], { encoding: 'utf8' });
const launch = (...args) => docker([...compose, 'exec', '-T', '-d', 'desktop', ...args]);
const writeDesktop = (file, content) => docker([...compose, 'exec', '-T', 'desktop', 'sh', '-c', 'umask 077; cat > "$1"', 'sh', file], { input: content });
const xdo = (...args) => desktop('xdotool', ...args);
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const container = docker([...compose, 'ps', '-q', 'desktop'], { encoding: 'utf8' }).trim();
if (!container) throw new Error('Desktop container is not running');
const step = (action, index = 0) => {
  const found = steps.filter((item) => item.action === action)[index];
  if (!found) throw new Error(`Scene ${scene.id} needs step ${index + 1} of ${action}`);
  return found;
};

const HOME = '/home/demo/letter';
const GREEN = '0x237b45';
const letterSource = () => ['invoice', 'contract', 'delivery'].reduce(
  (text, name) => text.replaceAll(`@@${name.toUpperCase()}_ID@@`, String(state.documents[name])),
  fs.readFileSync(path.join(brief, 'templates', 'letter.tex'), 'utf8'));
const adminPassword = () => docker([...compose, 'exec', '-T', 'paperless', 'printenv', 'PAPERLESS_ADMIN_PASSWORD'], { encoding: 'utf8' }).trim();

async function waitFor(probe, what, timeout = 120000) {
  const deadline = Date.now() + timeout;
  for (;;) {
    const result = await probe();
    if (result) return result;
    if (Date.now() > deadline) throw new Error(`Timed out: ${what}`);
    await pause(300);
  }
}

// The desktop reaches Paperless as localhost, so the token does not cross a network in clear text.
const RELAY = [
  'import socket, threading',
  's = socket.socket(); s.setsockopt(1, 2, 1); s.bind(("127.0.0.1", 8000)); s.listen(16)',
  'def pump(a, b):',
  '    try:',
  '        while (d := a.recv(65536)): b.sendall(d)',
  '    except OSError: pass',
  '    for x in (a, b):',
  '        try: x.shutdown(2)',
  '        except OSError: pass',
  'while True:',
  '    c, _ = s.accept()',
  '    try: u = socket.create_connection(("paperless", 8000), 5)',
  '    except OSError: c.close(); continue',
  '    [threading.Thread(target=pump, args=p, daemon=True).start() for p in ((c, u), (u, c))]',
].join('\n');

async function startService() {
  docker([...compose, 'up', '--detach', '--wait', '--no-recreate', 'paperless'], { stdio: ['ignore', 'ignore', 'inherit'] });
  desktop('sh', '-c', 'pkill -f [c]adence-relay || true');
  writeDesktop('/tmp/cadence-relay.py', RELAY);
  launch('python3', '/tmp/cadence-relay.py');
  await waitFor(() => { try { desktop('curl', '-fsS', '-o', '/dev/null', 'http://localhost:8000/api/'); return true; } catch { return false; } }, 'Paperless on the desktop');
}
function stopService() {
  docker([...compose, 'stop', 'paperless'], { stdio: ['ignore', 'ignore', 'inherit'] });
  desktop('sh', '-c', 'pkill -f [c]adence-relay || true');
}
// The published port changes when the container restarts, so ask for it each time.
async function api(endpoint, options = {}) {
  const port = docker([...compose, 'port', 'paperless', '8000'], { encoding: 'utf8' }).trim().split(':').pop();
  const response = await fetch(`http://127.0.0.1:${port}${endpoint}`, options);
  if (!response.ok) throw new Error(`Paperless answered ${response.status} for ${endpoint}`);
  return response.json();
}
const apiToken = async () => (await api('/api/token/', {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ username: 'cadence', password: adminPassword() }),
})).token;

async function resetProject() {
  await startService();
  desktop('sh', '-c', `rm -rf ${HOME}; mkdir -p -m 700 ${HOME}`);
  writeDesktop(`${HOME}/letter.tex`, letterSource());
  writeDesktop('/home/demo/.cadence-rc', [
    'export PDFANNEX_PAPERLESS_URL=http://localhost:8000',
    `export PDFANNEX_PAPERLESS_TOKEN='${await apiToken()}'`,
    `cd ${HOME}`, "PS1='$ '",
    "PROMPT_COMMAND='printf \"%s\\n\" \"$?\" >> /home/demo/.cadence-status'", ''].join('\n'));
  inProject('pdfannex init');
  writeDesktop(`${HOME}/.latexmkrc`, fs.readFileSync(path.join(brief, 'templates', '.latexmkrc')));
}
const inProject = (command) => desktop('bash', '-c', `. /home/demo/.cadence-rc; ${command}`);
async function ensureBuilt() {
  try { desktop('test', '-s', `${HOME}/letter.pdf`); return; } catch { /* build it now */ }
  await resetProject();
  inProject('latexmk letter.tex >/dev/null 2>&1');
}
function checkPdf(pages, ...texts) {
  const file = path.join(run, 'letter-check.pdf');
  docker(['cp', `${container}:${HOME}/letter.pdf`, file], { stdio: 'ignore' });
  const text = execFileSync('pdftotext', ['-layout', file, '-'], { encoding: 'utf8' });
  const count = Number(execFileSync('pdfinfo', [file], { encoding: 'utf8' }).match(/^Pages:\s+(\d+)/m)?.[1]);
  const missing = texts.filter((item) => !text.includes(item));
  if (count !== pages || missing.length || text.includes('??')) {
    throw new Error(`Unexpected letter: ${count} pages, missing ${JSON.stringify(missing)}`);
  }
}

const closeWindows = () => desktop('sh', '-c', 'pkill xterm; pkill mousepad; pkill xpdf; pkill chromium; sleep 0.5; true');
const place = (name, x, y, width, height) => desktop('sh', '-c',
  `wid=$(xdotool search --sync --onlyvisible --name "${name}" | head -1); xdotool windowactivate --sync $wid; `
  + `xdotool windowsize $wid ${width} ${height} windowmove $wid ${x} ${y}`);

async function openTerminal(x, y, width, height) {
  desktop('sh', '-c', ': > /home/demo/.cadence-status');
  launch('xterm', '-title', 'Terminal', '-fa', 'DejaVu Sans Mono', '-fs', '24', '-bg', '#182c35', '-fg', '#ffffff',
    '-xrm', 'XTerm*allowTitleOps: false', '-e', 'bash', '--noprofile', '--rcfile', '/home/demo/.cadence-rc', '-i');
  place('Terminal', x, y, width, height);
  await waitFor(() => statuses().length >= 1, 'terminal prompt');
}
const statuses = () => desktop('cat', '/home/demo/.cadence-status').trim().split('\n').filter(Boolean);
async function runCommand(command, enterAt) {
  const before = statuses().length;
  xdo('type', '--clearmodifiers', '--delay', '45', '--', command);
  await enterAt?.();
  xdo('key', '--clearmodifiers', 'Return');
  await waitFor(() => statuses().length > before, command, 60000);
  if (statuses()[before] !== '0') throw new Error(`${command} failed (exit ${statuses()[before]})`);
}

// Run `action` while recording; `at(s)` waits until second s and fails when the scene is late.
async function record(action, { filters = () => [] } = {}) {
  const file = '/tmp/cadence-scene.webm';
  const recorder = spawn('docker', [...compose, 'exec', '-T', 'desktop', 'ffmpeg',
    '-y', '-hide_banner', '-loglevel', 'error', '-f', 'x11grab', '-draw_mouse', '1', '-framerate', String(frameRate),
    '-video_size', '1920x1080', '-i', ':99', '-t', String(seconds), '-c:v', 'libvpx-vp9', '-deadline', 'realtime',
    '-cpu-used', '8', '-b:v', '6M', '-pix_fmt', 'yuv420p', file], { env, stdio: ['ignore', 'ignore', 'inherit'] });
  const started = Date.now();
  const now = () => (Date.now() - started) / 1000;
  const finished = new Promise((resolve, reject) => {
    recorder.once('error', reject);
    recorder.once('close', (code) => (code === 0 ? resolve() : reject(new Error(`Desktop recorder failed (exit ${code})`))));
  });
  finished.catch(() => {});
  try {
    await action({ at: async (second) => {
      if (now() > second + 0.7) throw new Error(`Scene ${scene.id} is ${(now() - second).toFixed(1)} s late at ${second} s`);
      await pause(Math.max(0, second - now()) * 1000);
    }, now });
    if (now() > seconds - 0.5) throw new Error(`Scene ${scene.id} needs ${(now() + 0.5).toFixed(1)} s`);
    console.error(`${scene.id}: actions finished at ${now().toFixed(1)} of ${seconds} s`);
    await finished;
  } catch (error) {
    recorder.kill('SIGTERM');
    await finished.catch(() => {});
    throw error;
  }
  docker(['cp', `${container}:${file}`, output], { stdio: 'ignore' });
  const marks = filters();
  if (!marks.length) return;
  const marked = `${output}.marked.webm`;
  execFileSync('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', output, '-vf', marks.join(','), '-an',
    '-t', String(seconds), '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-b:v', '6M', '-pix_fmt', 'yuv420p', marked]);
  fs.renameSync(marked, output);
}
const box = ({ x, y, width, height }, from, to) => `drawbox=x=${Math.round(x)}:y=${Math.round(y)}:w=${Math.round(width)}:h=${Math.round(height)}:color=${GREEN}:t=6:enable='between(t,${from},${to})'`;

const chromium = () => createRequire(path.join(process.env.CADENCE_RUNTIME_DIR, 'package.json'))('playwright').chromium;

async function withBrowser(action) {
  const origin = 'http://paperless:8000';
  desktop('python3', '-c', 'import json, pathlib; p = pathlib.Path("/tmp/cadence-browser/Default"); p.mkdir(parents=True, exist_ok=True); '
    + '(p / "Preferences").write_text(json.dumps({"credentials_enable_service": False, "profile": {"password_manager_enabled": False}}))');
  launch('chromium', '--no-sandbox', '--kiosk', '--no-first-run', '--no-default-browser-check',
    '--user-data-dir=/tmp/cadence-browser', '--remote-debugging-port=9222', 'about:blank');
  await waitFor(() => { try { desktop('curl', '-fsS', '-o', '/dev/null', 'http://127.0.0.1:9222/json/version'); return true; } catch { return false; } }, 'desktop browser', 20000);
  const connection = await connectDesktopBrowser({ compose, env, chromium: chromium() });
  let open = true;
  const close = async () => {
    if (!open) return;
    open = false;
    try { await (await connection.browser.newBrowserCDPSession()).send('Browser.close'); } finally { await connection.stop(); }
  };
  try {
    const context = connection.browser.contexts()[0];
    const page = context.pages()[0] || await context.newPage();
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    await waitFor(async () => await page.locator('#inputUsername').count() || /dashboard|documents/.test(page.url()), 'Paperless page');
    if (await page.locator('#inputUsername').count()) {
      await page.locator('#inputUsername').fill('cadence');
      await page.locator('#inputPassword').fill(adminPassword());
      await page.getByRole('button', { name: /sign in/i }).click();
      await page.waitForURL(/dashboard|documents/);
    }
    await action({ page, origin, close });
  } finally {
    await close();
  }
}
const showWholePage = async (page) => {
  await page.locator('select').filter({ has: page.locator('option[value="page-fit"]') }).selectOption('page-fit');
  await pause(1200);
};

function openPdf(page) {
  launch('xpdf', '-z', 'width', '-geometry', '1900x1040+10+20', `${HOME}/letter.pdf`, String(page));
  place('letter.pdf', 10, 20, 1900, 1040);
}

const workflows = {
  async 'svg-card'() {
    const dir = path.join(workspace, path.dirname(step('render-svg').file));
    const svg = fs.readFileSync(path.join(workspace, step('render-svg').file), 'utf8').replace(/(<image\b[^>]*\bhref=")([^"]+)(")/g,
      (_all, before, file, after) => `${before}data:image/svg+xml;base64,${fs.readFileSync(path.join(dir, path.basename(file))).toString('base64')}${after}`);
    const executablePath = [process.env.CHROMIUM_PATH, '/usr/bin/chromium-browser', '/snap/bin/chromium'].find((file) => file && fs.existsSync(file));
    const browser = await chromium().launch({ headless: true, args: ['--no-sandbox'], ...(executablePath ? { executablePath } : {}) });
    const png = path.join(run, `${scene.id}.png`);
    try {
      const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
      await page.setContent(`<html><body style="margin:0">${svg}</body></html>`, { waitUntil: 'load' });
      await page.screenshot({ path: png });
    } finally { await browser.close(); }
    execFileSync('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-loop', '1', '-framerate', String(frameRate), '-i', png,
      '-t', String(seconds), '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-pix_fmt', 'yuv420p', output]);
    fs.rmSync(png);
  },

  async 'paperless-documents'() {
    await startService();
    const { title } = step('open-document');
    const marks = [];
    await withBrowser(async ({ page, origin }) => {
      await page.goto(`${origin}/documents/`, { waitUntil: 'domcontentloaded' });
      const card = page.locator('pngx-document-card-small').filter({ hasText: title });
      const link = card.getByTitle('Open', { exact: true });
      await link.waitFor({ state: 'visible', timeout: 30000 });
      await pause(1500);
      xdo('mousemove', '--sync', '950', '900');
      await record(async ({ at, now }) => {
        await at(4);
        const target = await link.boundingBox();
        await movePointer({ x: 950, y: 900 }, { x: target.x + target.width / 2, y: target.y + target.height / 2 });
        xdo('click', '1');
        const badge = page.locator('.badge').filter({ hasText: /^\s*ID:\s*\d+\s*$/ });
        await badge.waitFor({ state: 'visible', timeout: 10000 });
        await showWholePage(page);
        const area = await badge.boundingBox();
        marks.push(box({ x: area.x - 12, y: area.y - 10, width: area.width + 24, height: area.height + 20 }, now().toFixed(2), seconds));
      }, { filters: () => marks });
    });
  },

  async 'source-tour'() {
    const lines = letterSource().split('\n');
    writeDesktop('/home/demo/letter.tex', letterSource());
    launch('mousepad', '--disable-server', '/home/demo/letter.tex');
    place('letter.tex', 60, 20, 1800, 1040);
    xdo('key', 'ctrl+0');
    xdo('key', '--repeat', '11', '--delay', '100', 'ctrl+plus');
    xdo('mousemove', '--sync', '1800', '900');
    const cues = scene.swCapture.narrationCues;
    await record(async ({ at }) => {
      for (const [index, item] of steps.entries()) {
        const first = lines.findIndex((line) => line.startsWith(item.first));
        const last = lines.findIndex((line) => line.startsWith(item.last));
        if (item.action !== 'highlight-lines' || first < 0 || last < first) throw new Error('Cannot find the lines to highlight');
        await at(cues[index].startFrame / frameRate + 1.2);
        xdo('key', '--clearmodifiers', 'ctrl+Home');
        if (first) xdo('key', '--clearmodifiers', '--repeat', String(first), '--delay', '5', 'Down');
        xdo('key', '--clearmodifiers', '--repeat', String(last - first + 1), '--delay', '40', 'shift+Down');
      }
    });
  },

  async 'latex-compile'() {
    await resetProject();
    await openTerminal(60, 40, 1800, 1000);
    await record(async ({ at }) => {
      await at(0.8);
      await runCommand(step('run').command);
      await pause(1000);
    });
    checkPdf(5, 'INV-2026-0815', 'Terms and conditions', 'Service contract', 'Enclosure 4: Delivery note');
  },

  async 'pdf-tour'() {
    await ensureBuilt();
    openPdf(step('show-page').page);
    xdo('mousemove', '--sync', '1500', '900');
    await pause(1500);
    const scroll = Number(step('show-page').scroll ?? 0);
    const click = steps.find((item) => item.action === 'click-link');
    const highlights = steps.filter((item) => item.action === 'highlight-text');
    let clicked;
    await record(async ({ at, now }) => {
      await at(1);
      if (scroll) xdo('click', '--repeat', String(scroll), '--delay', '45', '5');
      if (click) {
        await at(click.at);
        await movePointer({ x: 1500, y: 900 }, click.area.width ? { x: click.area.x + click.area.width / 2, y: click.area.y + click.area.height / 2 } : click.area);
        await pause(900);
        // The recording starts slightly after now() does, so end the box a little early.
        clicked = now() - 0.4;
        xdo('click', '1');
      }
    }, { filters: () => [
      ...(click ? [box(click.area, click.at - 0.8, clicked.toFixed(2))] : []),
      ...highlights.map((item) => box(item.area, item.from, item.to ?? seconds))] });
  },

  async 'offline-rebuild'() {
    await ensureBuilt();
    const { before, after } = step('replace-line');
    writeDesktop(`${HOME}/letter.tex`, letterSource());
    inProject('latexmk letter.tex >/dev/null 2>&1');
    stopService();
    const line = letterSource().split('\n').indexOf(before) + 1;
    if (!line) throw new Error(`Line not found: ${before}`);
    launch('mousepad', '--disable-server', `--line=${line}`, `${HOME}/letter.tex`);
    place('letter.tex', 60, 10, 1800, 520);
    xdo('key', 'ctrl+0');
    xdo('key', '--repeat', '15', '--delay', '100', 'ctrl+plus');
    await openTerminal(60, 560, 1800, 500);
    xdo('mousemove', '--sync', '1880', '545');
    await record(async ({ at }) => {
      await at(0.6);
      const down = statuses().length;
      xdo('type', '--delay', '35', '--', 'curl http://localhost:8000');
      xdo('key', 'Return');
      await waitFor(() => statuses().length > down, 'curl', 8000);
      if (statuses()[down] === '0') throw new Error('Paperless still answers');
      await at(4.4);
      place('letter.tex', 60, 10, 1800, 520);
      xdo('key', '--clearmodifiers', 'Home');
      xdo('key', '--clearmodifiers', 'shift+End');
      await pause(500);
      xdo('type', '--clearmodifiers', '--delay', '45', '--', after);
      xdo('key', '--clearmodifiers', 'ctrl+s');
      const expected = letterSource().replace(before, after);
      await waitFor(() => desktop('cat', `${HOME}/letter.tex`) === expected, 'saved greeting', 4000);
      await at(9);
      place('Terminal', 60, 560, 1800, 500);
      await runCommand(step('run').command);
      await pause(1000);
    });
    checkPdf(5, 'Dear tax team,', 'Enclosure 4: Delivery note');
  },

  async 'accept-update'() {
    await ensureBuilt();
    await startService();
    const id = state.documents.delivery;
    const token = await apiToken();
    const headers = { Authorization: `Token ${token}`, Accept: 'application/json' };
    const versions = async () => (await api(`/api/documents/${id}/`, { headers })).versions.length;
    if (await versions() < 2) {
      const form = new FormData();
      form.append('document', new Blob([fs.readFileSync(path.join(run, 'documents', 'delivery-corrected.pdf'))], { type: 'application/pdf' }), 'delivery-corrected.pdf');
      await api(`/api/documents/${id}/update_version/`, { method: 'POST', headers, body: form });
      await waitFor(async () => await versions() >= 2, 'new version of the delivery note', 180000);
    }
    const [status, update, build] = [0, 1, 2].map((index) => step('run', index));
    await openTerminal(60, 40, 1800, 1000);
    await withBrowser(async ({ page, origin, close }) => {
      await page.goto(`${origin}/documents/${id}/details`, { waitUntil: 'domcontentloaded' });
      await page.locator('.badge').filter({ hasText: /^\s*ID:/ }).waitFor({ state: 'visible', timeout: 30000 });
      await showWholePage(page);
      xdo('mousemove', '--sync', '1900', '1070');
      await record(async ({ at }) => {
        const cue = (index) => scene.swCapture.narrationCues[index].startFrame / frameRate;
        await at(cue(1) - 0.3);
        await close();
        place('Terminal', 60, 40, 1800, 1000);
        await runCommand(status.command);
        await at(cue(2));
        await runCommand(update.command);
        await at(cue(3));
        await runCommand(build.command);
        openPdf(5);
        await pause(1500);
      });
    });
    if (!inProject('pdfannex status letter.tex').split('\n').filter(Boolean).every((line) => line.startsWith('up-to-date'))) throw new Error('The update was not accepted');
    checkPdf(5, 'Corrected version');
  },
};

async function movePointer(from, to) {
  const commands = [];
  for (let i = 1; i <= 30; i++) {
    const t = i / 30;
    const eased = t * t * (3 - 2 * t);
    commands.push('mousemove', String(Math.round(from.x + (to.x - from.x) * eased)), String(Math.round(from.y + (to.y - from.y) * eased)), 'sleep', '0.02');
  }
  xdo(...commands);
}

if (!Object.hasOwn(workflows, workflow)) throw new Error(`Unknown software capture workflow: ${workflow}`);
if (workflow !== 'svg-card') closeWindows();
await workflows[workflow]();
if (workflow !== 'svg-card') closeWindows();
