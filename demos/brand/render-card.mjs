// Render a title card (SVG using the classes in cards.css) as a video.
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';

const BROWSERS = 4; // taking the pictures is the slow part
const brandDir = path.dirname(fileURLToPath(import.meta.url));
const TYPES = { '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2' };
const embed = (file) => {
  const type = TYPES[path.extname(file)];
  if (!type) throw new Error(`Cannot embed ${file} in a card`);
  return `data:${type};base64,${fs.readFileSync(file).toString('base64')}`;
};

function colorVariables(brandFile) {
  const { tokens } = JSON.parse(fs.readFileSync(brandFile, 'utf8'));
  return Object.entries(tokens.color).filter(([, token]) => token.$value).map(([name, { $value }]) => {
    const rgb = $value.components.map((part) => Math.round(part * 255)).join(' ');
    return `--color-${name}: rgb(${rgb} / ${$value.alpha ?? 1});`;
  }).join(' ');
}

/** The shared background as SVG elements. */
export const background = () => fs.readFileSync(path.join(brandDir, 'background.svg'), 'utf8').replace(/^[^]*?<svg[^>]*>|<\/svg>\s*$/g, '');

/** `cues` are the start times of the narration cues in seconds from the start of the scene.
 * `brand/<file>` in an href is a file of this directory; other paths are relative to the card. */
export async function renderCard({ chromium, card, brandFile, output, seconds, frameRate, cues = [] }) {
  const css = fs.readFileSync(path.join(brandDir, 'cards.css'), 'utf8')
    .replace(/url\("([^"]+)"\)/g, (_all, file) => `url("${embed(path.join(brandDir, file))}")`);
  const svg = fs.readFileSync(card, 'utf8').replace(/<rect class="background"[^>]*\/>/, background).replace(/(<image\b[^>]*\bhref=")([^"]+)(")/g, (_all, before, file, after) => (
    before + embed(file.startsWith('brand/') ? path.join(brandDir, path.basename(file)) : path.join(path.dirname(card), path.basename(file))) + after));
  const executablePath = [process.env.CHROMIUM_PATH, '/usr/bin/chromium-browser', '/snap/bin/chromium'].find((file) => file && fs.existsSync(file));
  const browsers = [];
  let encoder;
  const openCard = async () => {
    const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'], ...(executablePath ? { executablePath } : {}) });
    browsers.push(browser);
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
    await page.setContent(`<html><style>:root { ${colorVariables(brandFile)} } ${css}</style><body style="margin:0">${svg}</body></html>`, { waitUntil: 'load' });
    await page.evaluate(async (cueTimes) => {
      await Promise.all([...document.fonts].map((font) => font.load()));
      // Put every element that slides up behind its own clip area.
      const ns = 'http://www.w3.org/2000/svg';
      let line = 0;
      document.querySelectorAll('.reveal, .item').forEach((element, index) => {
        const { x, y, width, height } = element.getBBox();
        const clip = document.createElementNS(ns, 'clipPath');
        const area = document.createElementNS(ns, 'rect');
        const group = document.createElementNS(ns, 'g');
        for (const [name, value] of Object.entries({ x: x - 10, y, width: width + 20, height })) area.setAttribute(name, value);
        clip.id = `reveal-${index}`;
        clip.append(area);
        group.setAttribute('clip-path', `url(#${clip.id})`);
        element.replaceWith(clip, group);
        group.append(element);
        element.style.setProperty('--height', `${height}px`);
        if (!element.classList.contains('item')) {
          element.style.setProperty('--line', line);
          line += 1;
        }
      });
      for (const element of document.querySelectorAll('[data-cue]')) {
        const time = cueTimes[Number(element.dataset.cue)];
        if (time === undefined) throw new Error(`No narration cue ${element.dataset.cue} for a card element`);
        element.style.setProperty('--at', `${time + Number(element.dataset.delay ?? 0)}s`);
      }
      document.getAnimations().forEach((animation) => animation.pause());
    }, cues);
    return page;
  };
  const takePicture = async (page, frame) => {
    await page.evaluate((time) => document.getAnimations().forEach((animation) => { animation.currentTime = time; }), frame * 1000 / frameRate);
    return page.screenshot({ type: 'png' });
  };
  try {
    const pages = await Promise.all(Array.from({ length: BROWSERS }, openCard));
    encoder = spawn('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'png', '-framerate', String(frameRate), '-i', '-',
      '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-b:v', '6M', '-pix_fmt', 'yuv420p', output], { stdio: ['pipe', 'inherit', 'inherit'] });
    const closed = once(encoder, 'close');
    closed.catch(() => {});
    let broken;
    encoder.stdin.on('error', (error) => { broken = error; });
    // Each browser draws every BROWSERS-th frame; the frames are written in order.
    const frames = Math.round(seconds * frameRate);
    for (let first = 0; first < frames; first += BROWSERS) {
      const images = await Promise.all(pages.slice(0, frames - first).map((page, index) => takePicture(page, first + index)));
      for (const image of images) {
        if (broken) throw broken;
        if (!encoder.stdin.write(image)) await Promise.race([once(encoder.stdin, 'drain'), closed]);
      }
    }
    encoder.stdin.end();
    const [code] = await closed;
    if (code !== 0) throw new Error(`Card encoder failed (exit ${code})`);
  } finally {
    encoder?.stdin.destroy();
    await Promise.all(browsers.map((browser) => browser.close()));
  }
}
