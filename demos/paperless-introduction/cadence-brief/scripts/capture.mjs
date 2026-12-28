import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { execFileSync, spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { connectDesktopBrowser } from './desktop-browser.mjs';
import { waitForSavedSource } from './wait-for-saved-source.mjs';

const run = process.env.CADENCE_RUN_DIR;
const workspace = process.env.CADENCE_WORKSPACE;
const state = JSON.parse(fs.readFileSync(path.join(run, 'paperless-state.json'), 'utf8'));
const storyboard = JSON.parse(fs.readFileSync(
  path.join(workspace, 'storyboards', `${process.env.CADENCE_STORYBOARD_ID}.json`), 'utf8',
));
const scene = storyboard.scenes.find((item) => item.id === process.env.CADENCE_SCENE_ID);
if (!scene || scene.template !== 'sw-capture') throw new Error('Software capture scene not found');
const workspaceConfig = JSON.parse(fs.readFileSync(path.join(workspace, 'workspace.json'), 'utf8'));
const frameRate = workspaceConfig.profiles[storyboard.profile]?.frameRate;
if (!Number.isInteger(frameRate) || frameRate < 1) throw new Error('Storyboard profile has no valid frame rate');
const output = path.join(workspace, scene.footage.file);
fs.mkdirSync(path.dirname(output), { recursive: true });
const compose = ['compose', '-p', state.project, '-f', path.join(process.env.CADENCE_BRIEF_DIR, 'compose.yml')];
// compose.yml requires both variables, but the containers are already running with their values.
const env = { ...process.env, CADENCE_DEMO_PASSWORD: 'unused', CADENCE_DEMO_SECRET: 'unused', COMPOSE_PROFILES: 'desktop' };
const adminPassword = () => execFileSync('docker', [
  ...compose, 'exec', '-T', 'paperless', 'printenv', 'PAPERLESS_ADMIN_PASSWORD',
], { env, encoding: 'utf8' }).trim();
const desktop = (...args) => execFileSync('docker', [...compose, 'exec', '-T', 'desktop', ...args], { env });
const writeEditorSource = (source) => execFileSync('docker', [
  ...compose, 'exec', '-T', 'desktop', 'sh', '-c', 'cat > /home/demo/letter.tex',
], { env, input: source });
const project = path.join(run, 'paperless-project');
const pause = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));
const sceneSeconds = scene.durationFrames / frameRate;
const sourceLineY = (line) => 112 + line * 48;
const sourceColumnX = (column) => 64 + column * 24;
const waitUntil = async (startedAt, seconds) => {
  const remaining = startedAt + seconds * 1000 - Date.now();
  if (remaining > 0) await pause(remaining);
};

async function movePointer(from, to) {
  const commands = [];
  for (let i = 1; i <= 30; i++) {
    const t = i / 30;
    const progress = t * t * (3 - 2 * t);
    commands.push('mousemove',
      String(Math.round(from.x + (to.x - from.x) * progress)),
      String(Math.round(from.y + (to.y - from.y) * progress)), 'sleep', '0.02');
  }
  desktop('xdotool', ...commands);
}

function browserRuntime() {
  const require = createRequire(path.join(process.env.CADENCE_RUNTIME_DIR, 'package.json'));
  return require('playwright').chromium;
}

function browserLaunchOptions() {
  const executablePath = [
    process.env.CHROMIUM_PATH,
    '/usr/bin/chromium-browser',
    '/snap/bin/chromium',
  ].find((candidate) => candidate && fs.existsSync(candidate));
  return {
    headless: true,
    ...(executablePath ? { executablePath } : {}),
    args: ['--no-sandbox'],
  };
}

function workspaceFile(file) {
  if (typeof file !== 'string' || !file.trim()) throw new Error('Capture asset path is required');
  const root = path.resolve(workspace);
  const resolved = path.resolve(root, file);
  if (!resolved.startsWith(`${root}${path.sep}`) || !fs.existsSync(resolved) || !fs.statSync(resolved).isFile()) {
    throw new Error(`Capture asset must be a workspace file: ${file}`);
  }
  return resolved;
}

async function renderSvgCard(svgFile, output, durationSeconds) {
  const chromium = browserRuntime();
  const browser = await chromium.launch(browserLaunchOptions());
  const png = path.join(run, `${path.basename(output, '.webm')}.png`);
  try {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
    const svg = fs.readFileSync(svgFile, 'utf8').replace(
      /(<image\b[^>]*\bhref=")([^"]+)(")/g,
      (_match, prefix, file, suffix) => {
        const imageFile = workspaceFile(path.relative(
          workspace, path.resolve(path.dirname(svgFile), file),
        ));
        return `${prefix}data:image/svg+xml;base64,${fs.readFileSync(imageFile).toString('base64')}${suffix}`;
      },
    );
    await page.setContent(`<html><body style="margin:0">${svg}</body></html>`, { waitUntil: 'load' });
    await page.screenshot({ path: png });
    execFileSync('ffmpeg', [
      '-y', '-hide_banner', '-loglevel', 'error', '-loop', '1', '-framerate', String(frameRate),
      '-i', png, '-t', String(durationSeconds), '-vf', 'format=yuv420p',
      '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-r', String(frameRate), output,
    ], { stdio: 'inherit' });
  } finally {
    fs.rmSync(png, { force: true });
    await browser.close();
  }
}

async function renderOverlayPng(chromium, svg, file) {
  const browser = await chromium.launch(browserLaunchOptions());
  try {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
    await page.setContent(`<html><body style="margin:0">${svg}</body></html>`);
    await page.screenshot({ path: file, omitBackground: true });
  } finally {
    await browser.close();
  }
}

function sourceOverlaySvg(source, visibleGroups, includeLink, showSaved) {
  const green = '#237b45';
  const lines = source.split('\n');
  const highlights = [
    ['\\usepackage{pdfannex-paperless}'],
    ['\\listofannexes', '\\includepaperless[label=cv]'],
    ['See my CV in annex \\annexref{cv}.'],
  ];
  const rects = highlights.slice(0, visibleGroups).flatMap((needles) => needles.map((needle) => {
    const index = lines.findIndex((line) => line.includes(needle));
    if (index < 0) throw new Error(`Cannot locate added source line for highlight: ${needle}`);
    const line = lines[index];
    return `<rect x="62" y="${sourceLineY(index) - 21}" width="${line.length * 24 + 4}" height="44" rx="5" fill="${green}" fill-opacity=".25" stroke="${green}" stroke-width="2"/>`;
  })).join('');
  const referenceLine = lines.findIndex((line) => line.includes('\\annexref{cv}'));
  const includeLine = lines.findIndex((line) => line.includes('\\includepaperless[label=cv]'));
  if (includeLink && (referenceLine < 0 || includeLine < 0)) throw new Error('Cannot locate the two cv labels in the source');
  const referenceX = referenceLine < 0 ? 0 : sourceColumnX(lines[referenceLine].lastIndexOf('cv') + 1);
  const referenceY = sourceLineY(referenceLine);
  const includeX = includeLine < 0 ? 0 : sourceColumnX(lines[includeLine].indexOf('cv') + 1);
  const includeY = sourceLineY(includeLine);
  const labels = showSaved ? `<g font-family="DejaVu Sans, sans-serif">
    <rect x="1320" y="58" width="520" height="64" rx="12" fill="#182c35" fill-opacity=".96" stroke="${green}" stroke-width="3"/>
    <text x="1350" y="99" fill="#e6f2e6" font-size="26" font-weight="600">File saved as letter.tex</text>
  </g>` : '';
  const link = includeLink ? `<defs><marker id="arrow" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto"><path d="M0 0L12 6L0 12Z" fill="${green}"/></marker></defs>
    <path d="M${referenceX + 23} ${referenceY} C 1540 ${referenceY}, 1540 ${includeY}, ${includeX + 23} ${includeY}"
      fill="none" stroke="${green}" stroke-width="6" marker-end="url(#arrow)"/>
    <ellipse cx="${referenceX}" cy="${referenceY}" rx="38" ry="31" fill="none" stroke="${green}" stroke-width="6"/>
    <ellipse cx="${includeX}" cy="${includeY}" rx="38" ry="31" fill="none" stroke="${green}" stroke-width="6"/>` : '';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080">${rects}${labels}${link}</svg>`;
}

async function applySourceOverlays(video, edits, clicks, output, inset) {
  const chromium = browserRuntime();
  const overlays = [];
  const duration = scene.durationFrames / frameRate;
  try {
    for (let index = 0; index < edits.length; index++) {
      const start = edits[index].time;
      const end = index + 1 < edits.length
        ? edits[index + 1].time
        : duration;
      const file = path.join(run, `source-overlay-${index + 1}.png`);
      await renderOverlayPng(chromium, sourceOverlaySvg(edits[index].source,
        edits[index].groups ?? index + 1, index >= 2, !!edits[index].saved), file);
      overlays.push({ file, start, end });
    }
    if (inset) {
      overlays.push({ file: inset.file, start: 0.8, end: duration, x: 1100, y: 180, fade: 1.2 });
      const { badge, target, time } = inset;
      const file = path.join(run, 'source-id-link.png');
      const badgeX = 1100 + badge.x;
      const badgeY = 180 + badge.y;
      await renderOverlayPng(chromium, `<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080">
        <defs><marker id="arrow" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto"><path d="M0 0L12 6L0 12Z" fill="#237b45"/></marker></defs>
        <path d="M${badgeX} ${badgeY + 36} C ${badgeX} ${badgeY + 170}, ${target.x + 180} ${target.y - 100}, ${target.x + 42} ${target.y}" fill="none" stroke="#237b45" stroke-width="6" marker-end="url(#arrow)"/>
        <ellipse cx="${badgeX}" cy="${badgeY}" rx="${Math.max(48, badge.width / 2 + 14)}" ry="${Math.max(31, badge.height / 2 + 10)}" fill="none" stroke="#237b45" stroke-width="6"/>
        <ellipse cx="${target.x}" cy="${target.y}" rx="${Math.max(42, target.width / 2 + 20)}" ry="31" fill="none" stroke="#237b45" stroke-width="6"/>
      </svg>`, file);
      overlays.push({ file, start: time, end: duration, fade: 0.5 });
    }
    for (const [index, click] of clicks.entries()) {
      const file = path.join(run, `source-click-${index + 1}.png`);
      await renderOverlayPng(chromium, `<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080"><circle cx="${click.x}" cy="${click.y}" r="22" fill="none" stroke="#237b45" stroke-width="6"/></svg>`, file);
      overlays.push({ file, start: click.time, end: click.time + 0.9 });
    }
    const outputTemp = `${output}.annotated.webm`;
    const args = ['-y', '-hide_banner', '-loglevel', 'error', '-i', video];
    for (const overlay of overlays) args.push('-loop', '1', '-framerate', String(frameRate), '-i', overlay.file);
    const filters = [];
    let previous = '0:v';
    overlays.forEach((overlay, index) => {
      const next = `v${index + 1}`;
      const input = overlay.fade ? `fade${index}` : `${index + 1}:v`;
      if (overlay.fade) filters.push(`[${index + 1}:v]format=rgba,fade=t=in:st=${overlay.start.toFixed(2)}:d=${overlay.fade}:alpha=1[${input}]`);
      filters.push(`[${previous}][${input}]overlay=${overlay.x ?? 0}:${overlay.y ?? 0}:enable='between(t\\,${overlay.start.toFixed(2)}\\,${overlay.end.toFixed(2)})'[${next}]`);
      previous = next;
    });
    args.push(
      '-filter_complex', filters.join(';'), '-map', `[${previous}]`, '-an', '-t', String(duration),
      '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-pix_fmt', 'yuv420p', outputTemp,
    );
    execFileSync('ffmpeg', args, { stdio: 'inherit' });
    fs.renameSync(outputTemp, output);
  } finally {
    for (const overlay of overlays) if (overlay.file !== inset?.file) fs.rmSync(overlay.file, { force: true });
    fs.rmSync(`${output}.annotated.webm`, { force: true });
  }
}

if (scene.swCapture.workflow === 'svg-card') {
  const steps = scene.swCapture.steps;
  if (steps.length !== 1 || steps[0].action !== 'render-svg') {
    throw new Error('SVG card capture requires one render-svg step');
  }
  const svgFile = workspaceFile(steps[0].file);
  const seconds = scene.durationFrames / frameRate;
  await renderSvgCard(svgFile, output, seconds);
} else if (scene.swCapture.workflow === 'latex-source') {
  const steps = scene.swCapture.steps;
  if (steps.length !== 3 || steps.some((step) => !['replace-line', 'insert-before'].includes(step.action)
      || typeof step.before !== 'string' || !step.before || /[\r\n]/.test(step.before)
      || typeof step.after !== 'string' || !step.after || step.after.includes('\r')
      || (step.action === 'insert-before' && !step.after.endsWith(`\n${step.before}`)))) {
    throw new Error('LaTeX source capture requires three valid line edit steps');
  }
  const report = fs.readFileSync(path.join(project, 'letter.tex'), 'utf8');
  const idArgument = `{${state.documentId}}{Curriculum Vitae}`;
  if (report.split(idArgument).length !== 2) throw new Error('Expected exactly one document ID in the source');
  const complete = report.replace(idArgument, '{}{Curriculum Vitae}');
  let source = complete;
  for (const step of [...steps].reverse()) {
    if (source.split(step.after).length !== 2) throw new Error('LaTeX source does not match the storyboard edits');
    source = source.replace(step.after, step.before);
  }
  const container = execFileSync('docker', [...compose, 'ps', '-q', 'desktop'], { env, encoding: 'utf8' }).trim();
  if (!container) throw new Error('Desktop container is not running');
  writeEditorSource(source);
  execFileSync('docker', [...compose, 'exec', '-T', '-d', 'desktop', 'mousepad', '--disable-server', '/home/demo/letter.tex'], { env });
  desktop('sh', '-c', 'wid=$(xdotool search --sync --onlyvisible --name letter.tex | head -1); '
    + 'xdotool windowactivate --sync "$wid"; xdotool windowsize "$wid" 1800 1000 windowmove "$wid" 60 40; '
    + 'xdotool key ctrl+0; xdotool key --repeat 20 --delay 100 ctrl+plus; xdotool mousemove --sync 600 500');
  let pointer = { x: 600, y: 500 };
  const recorded = '/tmp/cadence-source.webm';
  const recorder = spawn('docker', [...compose, 'exec', '-T', 'desktop', 'ffmpeg',
    '-y', '-hide_banner', '-loglevel', 'error', '-f', 'x11grab', '-draw_mouse', '1', '-framerate', '30',
    '-video_size', '1920x1080', '-i', ':99', '-t', String(scene.durationFrames / frameRate),
    '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-pix_fmt', 'yuv420p', recorded,
  ], { env, stdio: ['ignore', 'ignore', 'inherit'] });
  const recordingStartedAt = Date.now();
  const edits = [];
  const clicks = [];
  const finished = new Promise((resolve, reject) => {
    recorder.once('error', reject);
    recorder.once('close', (code) => code === 0 ? resolve() : reject(new Error(`Desktop recorder failed (exit ${code})`)));
  });
  finished.catch(() => {});
  try {
    await pause(1000);
    for (const [stepIndex, step] of steps.entries()) {
      await waitUntil(recordingStartedAt, [1.5, 8, 19][stepIndex]);
      const lines = source.split('\n');
      const line = lines.indexOf(step.before);
      if (line < 0 || lines.lastIndexOf(step.before) !== line) {
        throw new Error(`Expected exactly one line to replace: ${step.before}`);
      }
      const target = { x: 85, y: sourceLineY(line) };
      if (target.y > 1035) throw new Error('Editing target is outside the visible source viewport');
      await movePointer(pointer, target);
      pointer = target;
      clicks.push({ ...target, time: (Date.now() - recordingStartedAt) / 1000 });
      desktop('xdotool', 'click', '1');
      await pause(450);
      desktop('xdotool', 'key', '--clearmodifiers', 'Home');
      if (step.action === 'replace-line') {
        desktop('xdotool', 'key', '--clearmodifiers', 'shift+End');
        await pause(700);
      }
      const replacement = (step.action === 'insert-before'
        ? step.after.slice(0, -step.before.length) : step.after).split('\n');
      for (let i = 0; i < replacement.length; i++) {
        if (i) desktop('xdotool', 'key', '--clearmodifiers', 'Return');
        if (replacement[i]) desktop('xdotool', 'type', '--clearmodifiers', '--delay', '60', '--', replacement[i]);
      }
      desktop('xdotool', 'key', '--clearmodifiers', 'ctrl+s');
      source = lines.slice(0, line).concat(step.after.split('\n'), lines.slice(line + 1)).join('\n');
      await waitForSavedSource(
        () => desktop('cat', '/home/demo/letter.tex').toString('utf8'),
        source,
        step.before,
      );
      edits.push({ source, time: (Date.now() - recordingStartedAt) / 1000 });
      await pause(step === steps.at(-1) ? 800 : 1300);
    }
    edits.push({ source, groups: 3, saved: true, time: (Date.now() - recordingStartedAt) / 1000 });
    if (source !== complete) throw new Error('LaTeX scene did not reach the expected source');
    if (recorder.exitCode !== null || recorder.signalCode !== null) throw new Error('Desktop recording finished before the edits');
    await finished;
  } catch (error) {
    recorder.kill('SIGTERM');
    await finished.catch(() => {});
    throw error;
  }
  execFileSync('docker', ['cp', `${container}:${recorded}`, output]);
  await applySourceOverlays(output, edits, clicks, output);
  desktop('sh', '-c', 'wid=$(xdotool search --sync --onlyvisible --name letter.tex | head -1); '
    + 'xdotool windowactivate --sync "$wid"; xdotool key ctrl+q');
} else if (scene.swCapture.workflow === 'latex-insert-id') {
  const steps = scene.swCapture.steps;
  if (steps.length !== 2 || steps[0].action !== 'insert-document-id' || steps[1].action !== 'save') {
    throw new Error('LaTeX insertion requires insert-document-id and save steps');
  }
  if (!Number.isSafeInteger(state.documentId) || state.documentId < 1) {
    throw new Error('Paperless document ID must be a positive integer');
  }
  const inset = path.join(run, 'paperless-id-inset.png');
  const insetMetadata = path.join(run, 'paperless-id-inset.json');
  if (!fs.existsSync(inset) || !fs.existsSync(insetMetadata)) {
    const temporaryWorkspace = fs.mkdtempSync(path.join(run, 'paperless-inset-'));
    try {
      fs.mkdirSync(path.join(temporaryWorkspace, 'storyboards'));
      fs.copyFileSync(path.join(workspace, 'workspace.json'), path.join(temporaryWorkspace, 'workspace.json'));
      fs.copyFileSync(path.join(workspace, 'storyboards', `${process.env.CADENCE_STORYBOARD_ID}.json`),
        path.join(temporaryWorkspace, 'storyboards', `${process.env.CADENCE_STORYBOARD_ID}.json`));
      execFileSync(process.execPath, [fileURLToPath(import.meta.url)], {
        stdio: 'inherit',
        env: { ...process.env, CADENCE_WORKSPACE: temporaryWorkspace, CADENCE_SCENE_ID: 'paperless-document' },
      });
    } finally {
      fs.rmSync(temporaryWorkspace, { recursive: true, force: true });
    }
  }
  const report = fs.readFileSync(path.join(project, 'letter.tex'), 'utf8');
  const idArgument = `{${state.documentId}}{Curriculum Vitae}`;
  if (report.split(idArgument).length !== 2) throw new Error('Expected exactly one document ID in the source');
  const source = report.replace(idArgument, '{}{Curriculum Vitae}');
  const lines = source.split('\n');
  const line = lines.findIndex((value) => value.includes('{}{Curriculum Vitae}'));
  const column = lines[line].indexOf('{}{Curriculum Vitae}') + 1;
  const container = execFileSync('docker', [...compose, 'ps', '-q', 'desktop'], { env, encoding: 'utf8' }).trim();
  if (!container) throw new Error('Desktop container is not running');
  const editorFile = '/home/demo/letter.tex';
  writeEditorSource(source);
  execFileSync('docker', [...compose, 'exec', '-T', '-d', 'desktop',
    'mousepad', '--disable-server', editorFile], { env });
  desktop('sh', '-c', 'wid=$(xdotool search --sync --onlyvisible --name letter.tex | head -1); '
    + 'xdotool windowactivate --sync "$wid"; xdotool windowsize "$wid" 1800 1000 windowmove "$wid" 60 40; '
    + 'xdotool key ctrl+0; xdotool key --repeat 20 --delay 100 ctrl+plus; '
    + 'xdotool mousemove --sync 600 500');
  const recorded = '/tmp/cadence-insert-id.webm';
  const recorder = spawn('docker', [...compose, 'exec', '-T', 'desktop', 'ffmpeg',
    '-y', '-hide_banner', '-loglevel', 'error', '-f', 'x11grab', '-draw_mouse', '1',
    '-framerate', '30', '-video_size', '1920x1080', '-i', ':99', '-t', String(sceneSeconds),
    '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-pix_fmt', 'yuv420p', recorded,
  ], { env, stdio: ['ignore', 'ignore', 'inherit'] });
  const recordingStartedAt = Date.now();
  const clicks = [];
  const finished = new Promise((resolve, reject) => {
    recorder.once('error', reject);
    recorder.once('close', (code) => code === 0 ? resolve() : reject(new Error(`Desktop recorder failed (exit ${code})`)));
  });
  finished.catch(() => {});
  try {
    await pause(6000);
    const target = { x: sourceColumnX(column), y: sourceLineY(line) };
    if (line < 0 || target.y > 1035) throw new Error('Document ID target is outside the visible source viewport');
    await movePointer({ x: 600, y: 500 }, target);
    clicks.push({ ...target, time: (Date.now() - recordingStartedAt) / 1000 });
    desktop('xdotool', 'click', '1');
    await pause(600);
    desktop('xdotool', 'type', '--clearmodifiers', '--delay', '250', '--', String(state.documentId));
    const linkTime = (Date.now() - recordingStartedAt) / 1000;
    await pause(1200);
    desktop('xdotool', 'key', '--clearmodifiers', 'ctrl+s');
    await pause(500);
    const saved = desktop('cat', editorFile).toString('utf8');
    if (saved !== report) throw new Error('Saved editor document does not contain the expected source');
    if (recorder.exitCode !== null || recorder.signalCode !== null) {
      throw new Error('Desktop recording finished before the document was saved');
    }
    await finished;
    execFileSync('docker', ['cp', `${container}:${recorded}`, output]);
    if (!fs.existsSync(inset)) throw new Error('Paperless ID inset is missing; capture the Paperless scene first');
    await applySourceOverlays(output, [], clicks, output, {
      file: inset, badge: JSON.parse(fs.readFileSync(insetMetadata, 'utf8')),
      target: { x: target.x + (String(state.documentId).length - 1) * 12,
        y: target.y, width: String(state.documentId).length * 24 }, time: linkTime,
    });
    desktop('sh', '-c', 'wid=$(xdotool search --sync --onlyvisible --name letter.tex | head -1); '
      + 'xdotool windowactivate --sync "$wid"; xdotool key ctrl+q');
  } catch (error) {
    recorder.kill('SIGTERM');
    await finished.catch(() => {});
    throw error;
  }
} else if (scene.swCapture.workflow === 'latex-compile') {
  const steps = scene.swCapture.steps;
  if (!Array.isArray(steps) || steps.length === 0 || steps.some((step) => step.action !== 'run'
      || typeof step.command !== 'string' || !step.command.trim() || /[\r\n]/.test(step.command)
      || (step.createsRequests !== undefined && typeof step.createsRequests !== 'boolean'))) {
    throw new Error('LaTeX compilation requires single-line run steps');
  }
  const container = execFileSync('docker', [...compose, 'ps', '-q', 'desktop'], { env, encoding: 'utf8' }).trim();
  if (!container) throw new Error('Desktop container is not running');
  const response = await fetch(`${state.url}/api/token/`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'cadence', password: adminPassword() }),
  });
  if (!response.ok) throw new Error(`Paperless token request failed (${response.status})`);
  const { token } = await response.json();
  if (typeof token !== 'string' || !token) throw new Error('Paperless did not return a token');
  const buildDir = '/home/demo/cadence-build';
  const statusFile = `${buildDir}/command-status`;
  desktop('mkdir', '-m', '700', buildDir);
  execFileSync('docker', ['cp', path.join(project, 'letter.tex'), `${container}:${buildDir}/letter.tex`]);
  execFileSync('docker', ['cp', path.join(project, '.latexmkrc'), `${container}:${buildDir}/.latexmkrc`]);
  execFileSync('docker', ['cp', path.join(run, 'pdfannex-initial.lock'), `${container}:${buildDir}/pdfannex.lock`]);
  const configure = [
    'import json, os, pathlib, shlex, sys',
    'data = json.load(sys.stdin)',
    'root = pathlib.Path("/home/demo/cadence-build")',
    'os.umask(0o077)',
    '(root / "command-status").write_text("")',
    'exports = {"PNGX_URL": "http://paperless:8000", "PNGX_TOKEN": data["token"], "XDG_CONFIG_HOME": str(root / "config")}',
    'rc = "".join("export " + key + "=" + shlex.quote(value) + "\\n" for key, value in exports.items())',
    'rc += "cd /home/demo/cadence-build\\nPS1=\'$ \'\\nPROMPT_COMMAND=\'printf \\"%s\\\\n\\" \\"$?\\" >> /home/demo/cadence-build/command-status\'\\n"',
    '(root / "bashrc").write_text(rc)',
  ].join('\n');
  execFileSync('docker', [...compose, 'exec', '-T', 'desktop', 'python3', '-c', configure], {
    env, input: JSON.stringify({ token }),
  });
  execFileSync('docker', [...compose, 'exec', '-T', '-d', 'desktop', 'xterm',
    '-title', 'Cadence compilation', '-fa', 'DejaVu Sans Mono', '-fs', '24',
    '-geometry', '100x30+60+40', '-e', 'bash', '--noprofile', '--rcfile', `${buildDir}/bashrc`, '-i'], { env });
  desktop('sh', '-c', 'wid=$(xdotool search --sync --onlyvisible --name "Cadence compilation" | head -1); '
    + 'xdotool windowactivate --sync "$wid"; xdotool windowsize "$wid" 1800 1000 windowmove "$wid" 60 40; '
    + 'xdotool mousemove --sync 1750 950');
  const waitForPrompt = async (count) => {
    const deadline = Date.now() + 90000;
    while (Date.now() < deadline) {
      const entries = desktop('cat', statusFile).toString('utf8').trim().split('\n').filter(Boolean);
      if (entries.length >= count) {
        if (!/^\d+$/.test(entries[count - 1])) throw new Error('Invalid terminal command status');
        return Number(entries[count - 1]);
      }
      await pause(250);
    }
    throw new Error('Timed out waiting for the terminal command to finish');
  };
  await waitForPrompt(1);
  const recorded = '/tmp/cadence-compile.webm';
  const recorder = spawn('docker', [...compose, 'exec', '-T', 'desktop', 'ffmpeg',
    '-y', '-hide_banner', '-loglevel', 'error', '-f', 'x11grab', '-draw_mouse', '1',
    '-framerate', '30', '-video_size', '1920x1080', '-i', ':99', '-t', String(sceneSeconds),
    '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-pix_fmt', 'yuv420p', recorded,
  ], { env, stdio: ['ignore', 'ignore', 'inherit'] });
  const finished = new Promise((resolve, reject) => {
    recorder.once('error', reject);
    recorder.once('close', (code) => code === 0 ? resolve() : reject(new Error(`Desktop recorder failed (exit ${code})`)));
  });
  finished.catch(() => {});
  try {
    await pause(1500);
    for (let i = 0; i < steps.length; i++) {
      const step = steps[i];
      desktop('xdotool', 'type', '--clearmodifiers', '--delay', '20', '--', step.command);
      await pause(4500);
      desktop('xdotool', 'key', '--clearmodifiers', 'Return');
      const status = await waitForPrompt(i + 2);
      if (step.createsRequests) {
        desktop('test', '-s', `${buildDir}/letter.pdfannex-requests`);
        if (status !== 0) {
          const log = desktop('cat', `${buildDir}/letter.log`).toString('utf8');
          const errors = log.split('\n').filter((line) => line.startsWith('! '));
          if (errors.length !== 1 || errors[0] !== `! Package pdfannex Error: Source 'pdfannex://paperless/${state.documentId}' is not resolved.`) {
            throw new Error(`Terminal request pass failed unexpectedly (exit ${status}): ${step.command}`);
          }
        }
      } else if (status !== 0) {
        throw new Error(`Terminal command failed (exit ${status}): ${step.command}`);
      }
      if (recorder.exitCode !== null || recorder.signalCode !== null) {
        throw new Error('Desktop recording finished before compilation completed');
      }
      await pause(600);
    }
    const compiled = path.join(run, 'terminal-letter.pdf');
    execFileSync('docker', ['cp', `${container}:${buildDir}/letter.pdf`, compiled]);
    const text = execFileSync('pdftotext', [compiled, '-'], { encoding: 'utf8' });
    const pages = Number(execFileSync('pdfinfo', [compiled], { encoding: 'utf8' }).match(/^Pages:\s+(\d+)/m)?.[1]);
    if (!text.includes('Starfall Observatory') || !text.includes('Selected Work')
        || pages !== 3) {
      throw new Error('Terminal build did not produce the expected letter and CV');
    }
    for (const page of [2, 3]) {
      const pageText = execFileSync('pdftotext', ['-layout', '-f', String(page), '-l', String(page), compiled, '-'],
        { encoding: 'utf8' });
      const pageNumbers = [...pageText.matchAll(/^\s*(\d+)\s*$/gm)].map((match) => match[1]);
      if (pageNumbers.length !== 1 || pageNumbers[0] !== String(page)) {
        throw new Error(`Expected only overall page number ${page} on PDF page ${page}; got ${pageNumbers.join(', ')}`);
      }
    }
    await finished;
    execFileSync('docker', ['cp', `${container}:${recorded}`, output]);
  } catch (error) {
    recorder.kill('SIGTERM');
    await finished.catch(() => {});
    throw error;
  }
} else if (scene.swCapture.workflow === 'paperless-document') {
  const steps = scene.swCapture.steps;
  if (steps.length !== 2 || steps[0].action !== 'open-document'
      || typeof steps[0].title !== 'string' || !steps[0].title.trim()
      || steps[1].action !== 'copy-document-id' || !Number.isInteger(steps[1].zoomSteps)
      || steps[1].zoomSteps < 0 || steps[1].zoomSteps > 5) {
    throw new Error('Paperless capture requires open-document and copy-document-id steps with 0 to 5 zoom steps');
  }
  const chromium = browserRuntime();
  const container = execFileSync('docker', [...compose, 'ps', '-q', 'desktop'], { env, encoding: 'utf8' }).trim();
  if (!container) throw new Error('Desktop container is not running');
  const origin = 'http://paperless:8000';
  desktop('python3', '-c', 'import json, pathlib; '
    + 'p = pathlib.Path("/tmp/cadence-paperless-browser/Default"); p.mkdir(parents=True, exist_ok=True); '
    + '(p / "Preferences").write_text(json.dumps({"credentials_enable_service": False, '
    + '"profile": {"password_manager_enabled": False}}))');
  execFileSync('docker', [...compose, 'exec', '-T', '-d', 'desktop', 'chromium',
    '--no-sandbox', '--kiosk', '--no-first-run', '--no-default-browser-check',
    '--user-data-dir=/tmp/cadence-paperless-browser', '--remote-debugging-port=9222',
    `--unsafely-treat-insecure-origin-as-secure=${origin}`, 'about:blank'], { env });
  let connection;
  let recorder;
  let finished;
  try {
    desktop('sh', '-c', 'for i in $(seq 1 50); do '
      + 'curl -fsS http://127.0.0.1:9222/json/version >/dev/null 2>&1 && exit 0; sleep 0.2; done; '
      + 'echo "Desktop Chromium did not start" >&2; exit 1');
    connection = await connectDesktopBrowser({ compose, env, chromium });
    const context = connection.browser.contexts()[0];
    if (!context) throw new Error('Desktop Chromium has no browser context');
    await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin });
    const page = context.pages()[0] || await context.newPage();
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    await page.locator('#inputUsername').fill('cadence');
    await page.locator('#inputPassword').fill(adminPassword());
    await page.getByRole('button', { name: /sign in/i }).click();
    await page.waitForURL(/dashboard|documents/);
    await page.goto(`${origin}/documents/`, { waitUntil: 'domcontentloaded' });
    const documentCard = page.locator('pngx-document-card-small').filter({ hasText: steps[0].title });
    const documentLink = documentCard.getByTitle('Open', { exact: true });
    await documentLink.waitFor({ state: 'visible', timeout: 30000 });
    if (await documentCard.count() !== 1) throw new Error('Expected exactly one matching Paperless document card');
    await page.evaluate(() => navigator.clipboard.writeText(''));
    await pause(1000);
    desktop('xdotool', 'mousemove', '--sync', '950', '800');
    const recorded = '/tmp/cadence-paperless.webm';
    recorder = spawn('docker', [...compose, 'exec', '-T', 'desktop', 'ffmpeg',
      '-y', '-hide_banner', '-loglevel', 'error', '-f', 'x11grab', '-draw_mouse', '1',
      '-framerate', '30', '-video_size', '1920x1080', '-i', ':99', '-t', String(sceneSeconds),
      '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-pix_fmt', 'yuv420p', recorded,
    ], { env, stdio: ['ignore', 'ignore', 'inherit'] });
    const recordingStartedAt = Date.now();
    const clicks = [];
    finished = new Promise((resolve, reject) => {
      recorder.once('error', reject);
      recorder.once('close', (code) => code === 0 ? resolve() : reject(new Error(`Desktop recorder failed (exit ${code})`)));
    });
    finished.catch(() => {});
    await pause(1000);
    const documentBox = await documentLink.boundingBox();
    if (!documentBox) throw new Error('Paperless CV is not visible in the document list');
    const documentTarget = { x: Math.round(documentBox.x + documentBox.width / 2),
      y: Math.round(documentBox.y + documentBox.height / 2) };
    await movePointer({ x: 950, y: 800 }, documentTarget);
    clicks.push({ ...documentTarget, time: (Date.now() - recordingStartedAt) / 1000 });
    desktop('xdotool', 'click', '1');
    try {
      await page.waitForURL(new RegExp(`/documents/${state.documentId}/details`), { timeout: 10000 });
    } catch (error) {
      await page.screenshot({ path: path.join(run, 'paperless-open-failed.png') });
      throw error;
    }
    const badge = page.locator('.badge').filter({ hasText: new RegExp(`^\\s*ID:\\s*${state.documentId}\\s*$`) });
    await badge.waitFor({ state: 'visible', timeout: 30000 });
    if (await badge.count() !== 1) throw new Error('Expected exactly one Paperless document ID badge');
    await page.locator('select').filter({ has: page.locator('option[value="page-fit"]') }).selectOption('page-fit');
    await pause(250);
    desktop('xdotool', 'mousemove', '--sync', '950', '800');
    await pause(200);
    const zoom = [1, 1.1, 1.25, 1.5, 1.75, 2][steps[1].zoomSteps];
    if (zoom > 1) {
      const session = await context.newCDPSession(page);
      for (let i = 1; i <= 30; i++) {
        const progress = i / 30;
        const eased = progress * progress * (3 - 2 * progress);
        await session.send('Emulation.setPageScaleFactor', { pageScaleFactor: 1 + (zoom - 1) * eased });
        await pause(40);
      }
      await session.detach();
    }
    await pause(1000);
    const box = await badge.boundingBox();
    const viewport = await page.evaluate(() => ({
      dpr: devicePixelRatio, width: innerWidth, height: innerHeight, x: screenX, y: screenY,
      visualScale: visualViewport.scale, offsetX: visualViewport.offsetLeft, offsetY: visualViewport.offsetTop,
      visualWidth: visualViewport.width, visualHeight: visualViewport.height,
    }));
    if (!box || viewport.x !== 0 || viewport.y !== 0
        || Math.abs(viewport.width * viewport.dpr - 1920) > 2
        || Math.abs(viewport.height * viewport.dpr - 1080) > 2
        || box.x < viewport.offsetX || box.y < viewport.offsetY
        || box.x + box.width > viewport.offsetX + viewport.visualWidth
        || box.y + box.height > viewport.offsetY + viewport.visualHeight) {
      throw new Error('Paperless document ID is outside the visible viewport');
    }
    const scale = viewport.dpr * viewport.visualScale;
    const target = { x: Math.round((box.x + box.width / 2 - viewport.offsetX) * scale),
      y: Math.round((box.y + box.height / 2 - viewport.offsetY) * scale) };
    const cropX = Math.min(1200, Math.max(0, target.x - 650));
    const cropY = Math.min(990, Math.max(0, target.y - 45));
    desktop('ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-f', 'x11grab',
      '-video_size', '1920x1080', '-i', ':99', '-frames:v', '1',
      '-vf', `crop=720:90:${cropX}:${cropY},pad=iw+12:ih+12:6:6:color=0x237b45`,
      '/tmp/paperless-id-inset.png');
    execFileSync('docker', ['cp', `${container}:/tmp/paperless-id-inset.png`,
      path.join(run, 'paperless-id-inset.png')]);
    fs.writeFileSync(path.join(run, 'paperless-id-inset.json'), JSON.stringify({
      x: target.x - cropX + 6, y: target.y - cropY + 6,
      width: box.width * scale, height: box.height * scale,
    }));
    await waitUntil(recordingStartedAt, 6);
    await movePointer({ x: 950, y: 800 }, target);
    clicks.push({ ...target, time: (Date.now() - recordingStartedAt) / 1000 });
    desktop('xdotool', 'click', '1');
    let copied;
    for (let i = 0; i < 10; i++) {
      copied = await page.evaluate(() => navigator.clipboard.readText());
      if (copied === String(state.documentId)) break;
      await pause(100);
    }
    if (copied !== String(state.documentId)) throw new Error('Paperless did not copy the expected document ID');
    if (recorder.exitCode !== null || recorder.signalCode !== null) {
      throw new Error('Desktop recording finished before the document ID was copied');
    }
    await finished;
    execFileSync('docker', ['cp', `${container}:${recorded}`, output]);
    await applySourceOverlays(output, [], clicks, output);
  } catch (error) {
    if (recorder && finished) {
      recorder.kill('SIGTERM');
      await finished.catch(() => {});
    }
    throw error;
  } finally {
    if (connection) {
      try {
        const session = await connection.browser.newBrowserCDPSession();
        await session.send('Browser.close');
      } finally {
        await connection.stop();
      }
    }
  }
} else if (scene.swCapture.workflow === 'pdf-preview') {
  if (scene.swCapture.steps.length !== 1 || scene.swCapture.steps[0].action !== 'show-report') {
    throw new Error('PDF preview capture requires one show-report step');
  }
  const container = execFileSync('docker', [...compose, 'ps', '-q', 'desktop'], { env, encoding: 'utf8' }).trim();
  if (!container) throw new Error('Desktop container is not running');
  const terminalPdf = path.join(run, 'terminal-letter.pdf');
  const pdf = fs.existsSync(terminalPdf) ? terminalPdf : path.join(project, 'letter.pdf');
  const pages = Number(execFileSync('pdfinfo', [pdf], { encoding: 'utf8' }).match(/^Pages:\s+(\d+)/m)?.[1]);
  if (pages !== 3) throw new Error(`PDF preview requires a three-page letter with its two-page CV; got ${pages}`);
  const buildDir = '/home/demo/cadence-build';
  desktop('mkdir', '-p', buildDir);
  execFileSync('docker', ['cp', pdf, `${container}:${buildDir}/letter.pdf`]);
  execFileSync('docker', [...compose, 'exec', '-T', '-d', 'desktop', 'xpdf',
    '-cont', '-z', 'width', '-geometry', '1900x1040+10+20',
    `${buildDir}/letter.pdf`], { env });
  desktop('sh', '-c', 'wid=$(xdotool search --sync --onlyvisible --name letter.pdf | head -1); '
    + 'xdotool windowactivate --sync "$wid"; xdotool windowsize "$wid" 1900 1040 windowmove "$wid" 10 20; '
    + 'xdotool mousemove --sync 1850 1010');
  const recorded = '/tmp/cadence-pdf-preview.webm';
  const recorder = spawn('docker', [...compose, 'exec', '-T', 'desktop', 'ffmpeg',
    '-y', '-hide_banner', '-loglevel', 'error', '-f', 'x11grab', '-draw_mouse', '1',
    '-framerate', '30', '-video_size', '1920x1080', '-i', ':99', '-t', String(sceneSeconds),
    '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-pix_fmt', 'yuv420p', recorded,
  ], { env, stdio: ['ignore', 'ignore', 'inherit'] });
  const recordingStartedAt = Date.now();
  const clicks = [];
  const finished = new Promise((resolve, reject) => {
    recorder.once('error', reject);
    recorder.once('close', (code) => code === 0 ? resolve() : reject(new Error(`Desktop recorder failed (exit ${code})`)));
  });
  finished.catch(() => {});
  try {
    await waitUntil(recordingStartedAt, 2);
    await movePointer({ x: 1850, y: 1010 }, { x: 1250, y: 750 });
    desktop('xdotool', 'click', '--repeat', '400', '--delay', '12', '5');
    await waitUntil(recordingStartedAt, 8);
    await movePointer({ x: 1250, y: 750 }, { x: 24, y: 57 });
    clicks.push({ x: 24, y: 57, time: (Date.now() - recordingStartedAt) / 1000 });
    desktop('xdotool', 'click', '1');
    await waitUntil(recordingStartedAt, 12);
    await movePointer({ x: 24, y: 57 }, { x: 95, y: 57 });
    clicks.push({ x: 95, y: 57, time: (Date.now() - recordingStartedAt) / 1000 });
    desktop('xdotool', 'click', '1');
    await pause(1200);
    await movePointer({ x: 95, y: 57 }, { x: 1250, y: 500 });
    desktop('xdotool', 'click', '--repeat', '70', '--delay', '12', '4');
    await waitUntil(recordingStartedAt, 17);
    await movePointer({ x: 1250, y: 500 }, { x: 750, y: 815 });
    clicks.push({ x: 750, y: 815, time: (Date.now() - recordingStartedAt) / 1000 });
    desktop('xdotool', 'click', '1');
    await pause(700);
    if (recorder.exitCode !== null || recorder.signalCode !== null) {
      throw new Error(`Desktop recording finished before PDF navigation completed (${((Date.now() - recordingStartedAt) / 1000).toFixed(1)} seconds)`);
    }
    await finished;
    execFileSync('docker', ['cp', `${container}:${recorded}`, output]);
    await applySourceOverlays(output, [], clicks, output);
  } catch (error) {
    recorder.kill('SIGTERM');
    await finished.catch(() => {});
    throw error;
  }
} else {
  throw new Error(`Unknown software capture workflow: ${scene.swCapture.workflow}`);
}
