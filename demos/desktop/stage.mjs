// The disposable desktop on which the demo videos are recorded: windows, pointer, recorder and marks.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { execFileSync, spawn } from 'node:child_process';
import { connectDesktopBrowser } from './browser.mjs';
import { waitForSavedSource } from './wait-for-saved-source.mjs';
import { background, renderCard } from '../brand/render-card.mjs';
import { annotate, box, circle } from '../brand/annotate.mjs';

const { CADENCE_RUN_DIR: run, CADENCE_WORKSPACE: workspace, CADENCE_BRIEF_DIR: brief } = process.env;
export const runDir = run;
export const state = JSON.parse(fs.readFileSync(path.join(run, 'paperless-state.json'), 'utf8'));
const storyboard = JSON.parse(fs.readFileSync(
  path.join(workspace, 'storyboards', `${process.env.CADENCE_STORYBOARD_ID}.json`), 'utf8'));
export const scene = storyboard.scenes.find((item) => item.id === process.env.CADENCE_SCENE_ID);
if (scene?.template !== 'sw-capture') throw new Error('Software capture scene not found');
const { frameRate } = JSON.parse(fs.readFileSync(path.join(workspace, 'workspace.json'), 'utf8')).profiles[storyboard.profile];
export const seconds = scene.durationFrames / frameRate;
export const { steps } = scene.swCapture;
const output = path.join(workspace, scene.footage.file);
fs.mkdirSync(path.dirname(output), { recursive: true });

const compose = ['compose', '-p', state.project, '-f', path.join(brief, 'compose.yml')];
// compose.yml requires both variables, but the containers already run with their real values.
const env = { ...process.env, CADENCE_DEMO_PASSWORD: 'unused', CADENCE_DEMO_SECRET: 'unused', COMPOSE_PROFILES: 'desktop' };
const docker = (args, options = {}) => execFileSync('docker', [...compose, ...args], { env, ...options });
export const desktop = (...args) => docker(['exec', '-T', 'desktop', ...args], { encoding: 'utf8' });
const launch = (...args) => docker(['exec', '-T', '-d', 'desktop', ...args]);
export const writeDesktop = (file, content) => docker(['exec', '-T', 'desktop', 'sh', '-c', 'umask 077; cat > "$1"', 'sh', file], { input: content });
export const readDesktop = (file) => docker(['exec', '-T', 'desktop', 'cat', file], { maxBuffer: 1 << 28 });
export const xdo = (...args) => desktop('xdotool', ...args);
export const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const chromium = () => createRequire(path.join(process.env.CADENCE_RUNTIME_DIR, 'package.json'))('playwright').chromium;

export function step(action, index = 0) {
  const found = steps.filter((item) => item.action === action)[index];
  if (!found) throw new Error(`Scene ${scene.id} needs step ${index + 1} of ${action}`);
  return found;
}
/** Second at which narration cue `index` starts; the narration track starts half a second into the scene. */
export const cue = (index) => scene.swCapture.narrationCues[index].startFrame / frameRate + 0.5;

export async function waitFor(probe, what, timeout = 120000) {
  const deadline = Date.now() + timeout;
  for (;;) {
    const result = await probe();
    if (result) return result;
    if (Date.now() > deadline) throw new Error(`Timed out: ${what}`);
    await pause(200);
  }
}
const answers = (url) => () => { try { desktop('curl', '-fsS', '-o', '/dev/null', url); return true; } catch { return false; } };

// Paperless-ngx

const adminPassword = () => docker(['exec', '-T', 'paperless', 'printenv', 'PAPERLESS_ADMIN_PASSWORD'], { encoding: 'utf8' }).trim();
const stopRelay = () => desktop('sh', '-c', 'pkill -f [p]aperless-relay || true');
export async function startService() {
  docker(['up', '--detach', '--wait', '--no-recreate', 'paperless'], { stdio: ['ignore', 'ignore', 'inherit'] });
  stopRelay();
  launch('python3', '/usr/local/share/demo/paperless-relay.py');
  await waitFor(answers('http://localhost:8000/api/'), 'Paperless on the desktop');
}
export function stopService() {
  docker(['stop', 'paperless'], { stdio: ['ignore', 'ignore', 'inherit'] });
  stopRelay();
}
export async function api(endpoint, options = {}) {
  // The published port changes when the container restarts, so ask for it each time.
  const port = docker(['port', 'paperless', '8000'], { encoding: 'utf8' }).trim().split(':').pop();
  const response = await fetch(`http://127.0.0.1:${port}${endpoint}`, options);
  if (!response.ok) throw new Error(`Paperless answered ${response.status} for ${endpoint}`);
  return response.json();
}
export const apiToken = async () => (await api('/api/token/', {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ username: 'cadence', password: adminPassword() }),
})).token;

// LaTeX project

export const PROJECT = '/home/demo/letter';
export const inProject = (command) => desktop('bash', '-c', `. /home/demo/.cadence-rc; ${command}`);
export async function resetProject(source) {
  await startService();
  desktop('sh', '-c', `rm -rf ${PROJECT}; mkdir -m 700 ${PROJECT}`);
  writeDesktop(`${PROJECT}/letter.tex`, source);
  writeDesktop('/home/demo/.cadence-rc', [
    'export PDFANNEX_PAPERLESS_URL=http://localhost:8000',
    `export PDFANNEX_PAPERLESS_TOKEN='${await apiToken()}'`,
    `cd ${PROJECT}`, "PS1='$ '",
    "PROMPT_COMMAND='printf \"%s\\n\" \"$?\" >> /home/demo/.cadence-status'", ''].join('\n'));
  inProject('pdfannex init');
  writeDesktop(`${PROJECT}/.latexmkrc`, fs.readFileSync(new URL('./.latexmkrc', import.meta.url)));
}
export async function ensureBuilt(source) {
  try { desktop('test', '-s', `${PROJECT}/letter.pdf`); return; } catch { /* build it now */ }
  await resetProject(source);
  inProject('latexmk letter.tex >/dev/null 2>&1');
}
/** Return the text of each page after checking the page count and that `texts` occur. */
export function checkPdf(pages, ...texts) {
  const text = execFileSync('pdftotext', ['-layout', '-', '-'], { input: readDesktop(`${PROJECT}/letter.pdf`), encoding: 'utf8' });
  const found = text.split('\f').slice(0, -1);
  const missing = texts.filter((item) => !text.includes(item));
  if (found.length !== pages || missing.length || text.includes('??')) {
    throw new Error(`Unexpected letter: ${found.length} pages, missing ${JSON.stringify(missing)}`);
  }
  return found;
}

// Recorder

const marks = [];
let recordingStarted;
/** Seconds since the start of the recording. */
export const now = () => (Date.now() - recordingStarted) / 1000;
/** Show `svg` in the finished scene from second `from` until `to`; both default to now and the end. */
export function mark(svg, { from = now(), to = seconds, ...motion } = {}) {
  const item = { svg, from, to, ...motion };
  marks.push(item);
  return item;
}
export async function at(second) {
  if (now() > second + 0.7) throw new Error(`Scene ${scene.id} is ${(now() - second).toFixed(1)} s late at ${second.toFixed(1)} s`);
  await pause(Math.max(0, second - now()) * 1000);
}
export async function record(action) {
  const file = '/tmp/cadence-scene.webm';
  const recorder = spawn('docker', [...compose, 'exec', '-T', 'desktop', 'ffmpeg',
    '-y', '-hide_banner', '-loglevel', 'error', '-progress', 'pipe:1', '-stats_period', '0.1',
    '-f', 'x11grab', '-draw_mouse', '1', '-framerate', String(frameRate), '-video_size', '1920x1080', '-i', ':99',
    '-t', String(seconds), '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-b:v', '6M', '-pix_fmt', 'yuv420p', file,
  ], { env, stdio: ['ignore', 'pipe', 'inherit'] });
  const finished = new Promise((resolve, reject) => {
    recorder.once('error', reject);
    recorder.once('close', (code) => (code === 0 ? resolve() : reject(new Error(`Desktop recorder failed (exit ${code})`))));
  });
  finished.catch(() => {});
  try {
    // The first progress report says how much is recorded already.
    let progress = '';
    recordingStarted = await Promise.race([finished.then(() => { throw new Error('Desktop recorder ended early'); }), new Promise((resolve) => {
      recorder.stdout.on('data', (data) => {
        progress = (progress + data).slice(-2000);
        const frame = progress.match(/frame=\s*(\d+)/);
        if (frame && Number(frame[1]) > 0) resolve(Date.now() - Number(frame[1]) * 1000 / frameRate);
      });
    })]);
    await action();
    if (now() > seconds - 0.3) throw new Error(`Scene ${scene.id} needs ${(now() + 0.3).toFixed(1)} s`);
    console.error(`${scene.id}: actions finished at ${now().toFixed(1)} of ${seconds} s`);
    await finished;
  } catch (error) {
    recorder.kill('SIGTERM');
    await finished.catch(() => {});
    throw error;
  }
  docker(['cp', `desktop:${file}`, output], { stdio: 'ignore' });
  await annotate({ chromium: chromium(), video: output, marks, seconds, frameRate, workDir: run });
}

// Pointer and windows

let pointer = { x: 960, y: 540 };
export function putPointer(x, y) {
  pointer = { x, y };
  xdo('mousemove', '--sync', String(x), String(y));
}
export function movePointer(to) {
  const commands = [];
  for (let i = 1; i <= 30; i++) {
    const t = i / 30;
    const eased = t * t * (3 - 2 * t);
    commands.push('mousemove', String(Math.round(pointer.x + (to.x - pointer.x) * eased)), String(Math.round(pointer.y + (to.y - pointer.y) * eased)), 'sleep', '0.02');
  }
  xdo(...commands);
  pointer = to;
}
/** Move the pointer to `target`, click and mark the click with a circle. */
export function click(target) {
  const point = target.width ? { x: target.x + target.width / 2, y: target.y + target.height / 2 } : target;
  movePointer(point);
  mark(circle(point), { to: now() + 0.9 });
  xdo('click', '1');
}
export const closeWindows = () => desktop('sh', '-c', 'pkill xterm; pkill mousepad; pkill chromium; pkill -f [s]erve-pdf; sleep 0.5; true');
export const showWindow = (name) => desktop('sh', '-c', `xdotool windowactivate --sync $(xdotool search --onlyvisible --name '${name}' | head -1)`);
const place = (name, { x, y, width, height }) => desktop('sh', '-c',
  `wid=$(xdotool search --sync --onlyvisible --name '${name}' | head -1); xdotool windowactivate --sync $wid; `
  + `xdotool windowsize $wid ${width} ${height} windowmove $wid ${x} ${y}`);

export const FULL = { x: 60, y: 40, width: 1800, height: 1000 };
export const TOP = { x: 60, y: 30, width: 1800, height: 540 };
export const BOTTOM = { x: 60, y: 600, width: 1800, height: 440 };

// Terminal

const statuses = () => desktop('cat', '/home/demo/.cadence-status').trim().split('\n').filter(Boolean);
export async function openTerminal(area = FULL) {
  desktop('sh', '-c', ': > /home/demo/.cadence-status');
  launch('xterm', '-title', 'Terminal', '-b', '28', '-fa', 'JetBrains Mono', '-fs', '25', '-bg', '#203c45', '-fg', '#ffffff',
    '-xrm', 'XTerm*allowTitleOps: false', '-e', 'bash', '--noprofile', '--rcfile', '/home/demo/.cadence-rc', '-i');
  place('Terminal', area);
  await waitFor(() => statuses().length >= 1, 'terminal prompt');
}
export async function runCommand(command, { status = 0, timeout = 60000 } = {}) {
  const before = statuses().length;
  xdo('type', '--clearmodifiers', '--delay', '45', '--', command);
  await pause(300);
  xdo('key', '--clearmodifiers', 'Return');
  await waitFor(() => statuses().length > before, command, timeout);
  const actual = Number(statuses()[before]);
  if (status === 'failure' ? actual === 0 : actual !== status) throw new Error(`${command} ended with exit ${actual}`);
}

// Editor: the font and padding in this directory give every line and column a fixed size.

const LINE = 48;
export const COLUMN = 22;
const PADDING = 20;
const TEXT_X = 54;
export class Editor {
  constructor(file, source, area) { Object.assign(this, { file, source, area, offset: 0 }); }

  static open(file, source, area = FULL) {
    writeDesktop(file, source);
    launch('mousepad', '--disable-server', file);
    place('letter.tex', area);
    // The editor remembers the last position in a file.
    xdo('key', '--clearmodifiers', 'ctrl+Home');
    return new Editor(file, source, area);
  }

  get lines() { return this.source.split('\n'); }
  get visible() { return this.area.height - 2 * PADDING; }
  get end() { return Math.max(0, this.lines.length * LINE - this.visible); }

  lineOf(text) {
    const matches = this.lines.flatMap((line, index) => (line.includes(text) ? [index] : []));
    if (matches.length !== 1) throw new Error(`Expected exactly one line with ${text}, found ${matches.length}`);
    return matches[0];
  }
  y(line) { return this.area.y + PADDING + (line + 0.5) * LINE - this.offset; }
  x(column) { return this.area.x + TEXT_X + column * COLUMN; }
  /** The area of the lines with these texts. */
  areaOf(first, last = first) {
    const [from, to] = [this.lineOf(first), this.lineOf(last)];
    const columns = Math.max(...this.lines.slice(from, to + 1).map((line) => line.length));
    const area = { x: this.x(0) - 6, y: this.y(from) - LINE / 2, width: columns * COLUMN + 12, height: (to - from + 1) * LINE };
    if (area.y < this.area.y || area.y + area.height > this.area.y + this.area.height) throw new Error(`Not visible in the editor: ${first}`);
    return area;
  }
  /** Put a box around `text` only, which must occur on exactly one line. */
  highlightText(text, options) {
    const line = this.lineOf(text);
    return mark(box({ x: this.x(this.lines[line].indexOf(text)) - 5, y: this.y(line) - LINE / 2 + 2, width: text.length * COLUMN + 10, height: LINE - 4 }), options);
  }
  highlight(first, last, options) { return mark(box(this.areaOf(first, last)), options); }

  /** Move the cursor down from the first line to `line`, which becomes the last visible line. */
  scrollToLine(line) {
    xdo('key', '--clearmodifiers', '--repeat', String(line), '--delay', '20', 'Down');
    this.offset = Math.max(0, (line + 1) * LINE - this.area.height + PADDING);
  }
  scrollToEnd() {
    movePointer({ x: this.area.x + this.area.width * 0.75, y: this.area.y + this.area.height / 2 });
    xdo('click', '--repeat', '12', '--delay', '45', '5');
    this.offset = this.end;
  }
  /** Click into the line with `before` and type `after` instead of it, or above it when `after` ends with it. */
  async edit(before, after, { delay = 45 } = {}) {
    const line = this.lines.indexOf(before);
    if (line < 0 || this.lines.lastIndexOf(before) !== line) throw new Error(`Expected exactly one line: ${before}`);
    const insert = after.endsWith(`\n${before}`);
    click({ x: this.x(Math.min(3, before.length)), y: this.y(line) });
    await pause(250);
    xdo('key', '--clearmodifiers', 'Home');
    if (!insert) {
      xdo('key', '--clearmodifiers', 'shift+End');
      await pause(500);
    }
    this.type(insert ? after.slice(0, -before.length) : after, delay);
    await this.save(this.lines.toSpliced(line, 1, ...after.split('\n')).join('\n'), before);
  }
  type(text, delay) {
    for (const [index, line] of text.split('\n').entries()) {
      if (index) xdo('key', '--clearmodifiers', 'Return');
      if (line) xdo('type', '--clearmodifiers', '--delay', String(delay), '--', line);
    }
  }
  async save(expected, what) {
    xdo('key', '--clearmodifiers', 'ctrl+s');
    await waitForSavedSource(() => desktop('cat', this.file), expected, what);
    this.source = expected;
  }
}

// Browser and PDF viewer

export async function withBrowser(action) {
  desktop('python3', '-c', 'import json, pathlib; p = pathlib.Path("/tmp/cadence-browser/Default"); p.mkdir(parents=True, exist_ok=True); '
    + '(p / "Preferences").write_text(json.dumps({"credentials_enable_service": False, "profile": {"password_manager_enabled": False}}))');
  launch('chromium', '--no-sandbox', '--kiosk', '--no-first-run', '--no-default-browser-check',
    '--user-data-dir=/tmp/cadence-browser', '--remote-debugging-port=9222', 'about:blank');
  await waitFor(answers('http://127.0.0.1:9222/json/version'), 'desktop browser', 20000);
  const connection = await connectDesktopBrowser({ compose, env, chromium: chromium() });
  try {
    const context = connection.browser.contexts()[0];
    await action(context.pages()[0] || await context.newPage(), context);
  } finally {
    try { await (await connection.browser.newBrowserCDPSession()).send('Browser.close'); } finally { await connection.stop(); }
  }
}
export const PAPERLESS = 'http://localhost:8000';
export async function signIn(page) {
  await page.goto(PAPERLESS, { waitUntil: 'domcontentloaded' });
  await waitFor(async () => await page.locator('#inputUsername').count() || /dashboard|documents/.test(page.url()), 'Paperless page');
  if (!await page.locator('#inputUsername').count()) return;
  await page.locator('#inputUsername').fill('cadence');
  await page.locator('#inputPassword').fill(adminPassword());
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL(/dashboard|documents/);
}
export async function showWholePage(page) {
  await page.locator('select').filter({ has: page.locator('option[value="page-fit"]') }).selectOption('page-fit');
  await pause(1000);
}

/** Where the pages start in the window of pdf-viewer.css. */
const PAGES_TOP = 167;
/** Show the finished letter in PDF.js. The areas it returns are screen coordinates. */
export class PdfViewer {
  constructor(page) { this.page = page; }

  static async open(page, number = 1) {
    desktop('sh', '-c', 'pkill -f [s]erve-pdf || true');
    launch('python3', '/usr/local/share/demo/serve-pdf.py', `${PROJECT}/letter.pdf`);
    await waitFor(answers('http://127.0.0.1:8001/document.pdf'), 'PDF server', 10000);
    await page.goto(`http://localhost:8001/web/viewer.html?file=/document.pdf#page=${number}&zoom=page-width&pagemode=bookmarks`, { waitUntil: 'domcontentloaded' });
    await page.locator(`.page[data-page-number="${number}"] .textLayer span`).first().waitFor({ state: 'attached', timeout: 20000 });
    await page.locator('#outlinesView a').first().waitFor({ state: 'visible', timeout: 10000 });
    await pause(400);
    return new PdfViewer(page);
  }
  async area(locator) {
    const area = await locator.boundingBox();
    if (!area || area.y < PAGES_TOP - 60 || area.y + area.height > 1040) throw new Error(`Not visible in the PDF viewer: ${locator}`);
    return area;
  }
  bookmark(text) { return this.page.locator('#outlinesView a').filter({ hasText: text }); }
  /** The `index`th link on page `number`. */
  link(number, index) { return this.page.locator(`.page[data-page-number="${number}"] .annotationLayer a`).nth(index); }
  /** The area of the printed line at the height of `locator`. */
  async lineOf(locator) {
    const link = await this.area(locator);
    const area = await this.page.evaluate(({ y, height }) => {
      const middle = y + height / 2;
      const parts = [...document.querySelectorAll('.textLayer span')].map((span) => span.getBoundingClientRect())
        .filter((rect) => rect.width && rect.top < middle && rect.bottom > middle);
      const [left, right] = [Math.min(...parts.map((rect) => rect.left)), Math.max(...parts.map((rect) => rect.right))];
      return { x: left, y, width: right - left, height };
    }, link);
    return { x: area.x - 14, y: area.y - 1, width: area.width + 28, height: area.height + 2 };
  }
  /** Scroll smoothly until page `number` is at the top, or `locator` is at screen height `to`. */
  async scroll({ number, locator, to = PAGES_TOP + 20, duration = 1500 }) {
    const target = locator ?? this.page.locator(`.page[data-page-number="${number}"]`);
    await target.evaluate((element, options) => new Promise((resolve) => {
      const container = document.getElementById('viewerContainer');
      const from = container.scrollTop;
      const distance = element.getBoundingClientRect().top - options.to;
      const start = performance.now();
      const frame = (time) => {
        const t = Math.min(1, Math.max(0, (time - start) / options.duration));
        container.scrollTop = from + distance * t * t * (3 - 2 * t);
        if (t < 1) requestAnimationFrame(frame); else resolve();
      };
      requestAnimationFrame(frame);
    }), { to, duration });
  }
}

/** Show the background of the title cards behind the windows, too. */
async function setBackground() {
  const file = path.join(run, 'background.png');
  if (!fs.existsSync(file)) {
    const executablePath = [process.env.CHROMIUM_PATH, '/usr/bin/chromium-browser', '/snap/bin/chromium'].find((item) => item && fs.existsSync(item));
    const browser = await chromium().launch({ headless: true, args: ['--no-sandbox'], ...(executablePath ? { executablePath } : {}) });
    try {
      const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
      await page.setContent(`<body style="margin:0"><svg width="1920" height="1080">${background()}</svg></body>`);
      await page.screenshot({ path: file });
    } finally {
      await browser.close();
    }
  }
  writeDesktop('/tmp/background.png', fs.readFileSync(file));
  desktop('hsetroot', '-fill', '/tmp/background.png');
}
/** Page that looks like the empty desktop, for a browser behind other windows. */
export const EMPTY_PAGE = 'file:///tmp/background.png';

export const crop = (source, filter, target) => execFileSync('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', source, '-vf', filter, target]);

// Scenes

const card = () => renderCard({
  chromium: chromium(), card: path.join(workspace, step('render-svg').file), output, seconds, frameRate,
  brandFile: path.join(workspace, 'brands', `${storyboard.brand}.json`),
  cues: scene.swCapture.narrationCues.map((_cue, index) => cue(index)),
});
export async function playScene(workflows) {
  const { workflow } = scene.swCapture;
  if (workflow === 'svg-card') return card();
  if (!Object.hasOwn(workflows, workflow)) throw new Error(`Unknown software capture workflow: ${workflow}`);
  closeWindows();
  await setBackground();
  await workflows[workflow]();
  return closeWindows();
}
