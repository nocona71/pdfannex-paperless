// Draw the marks that explain a recording: click circles, boxes and arrows.
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

// Boxes are green; circles and arrows have the dark ink of the logo, with a light edge for dark backgrounds.
const GREEN = '#237b45';
const INK = '#182c35';
const LIGHT = '#e6f2e6';
const VIDEO = ['-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-b:v', '6M', '-pix_fmt', 'yuv420p'];
const outline = (shape) => `<g fill="none" stroke="${LIGHT}" stroke-width="9">${shape}</g><g fill="none" stroke="${INK}" stroke-width="5">${shape}</g>`;

export const circle = ({ x, y }) => outline(`<circle cx="${x}" cy="${y}" r="22"/>`);
export const box = ({ x, y, width, height }) => `<rect x="${x}" y="${y}" width="${width}" height="${height}" rx="8" fill="${GREEN}" fill-opacity=".2" stroke="${GREEN}" stroke-width="3"/>`;
export const ring = ({ x, y, width, height }) => {
  const shape = `<ellipse cx="${x + width / 2}" cy="${y + height / 2}" rx="${width / 2 + 10}" ry="${height / 2 + 8}"/>`;
  return `<g fill="${INK}" fill-opacity=".2">${shape}</g>${outline(shape)}`;
};
export const arrow = (route) => `<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8Z" fill="${INK}"/></marker></defs>
  <path d="${route}" fill="none" stroke="${INK}" stroke-width="5" marker-end="url(#arrow)"/>`;
/** A message that slides up from behind the lower edge of the window and back; use it as `svg` of a mark with `slide`. */
export const toast = (text) => (shown) => `<defs><clipPath id="wall"><rect x="1100" y="820" width="800" height="220"/></clipPath></defs>
  <g clip-path="url(#wall)"><g transform="translate(0 ${170 * (1 - shown)})">
    <rect x="1190" y="886" width="634" height="118" rx="20" fill="${INK}" fill-opacity=".6"/>
    <circle cx="1254" cy="945" r="28" fill="#5cc486"/>
    <path d="M1241 946l9 10l18 -21" fill="none" stroke="${INK}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
    <text x="1306" y="961" fill="#ffffff" font-family="Inter Display, sans-serif" font-size="46" font-weight="700">${text}</text>
  </g></g>`;
/** A picture cut out as an oval with a soft edge. */
export const oval = (file, { x, y, width, height }) => `<defs>
    <filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="16"/></filter>
    <mask id="oval"><ellipse cx="${x + width / 2}" cy="${y + height / 2}" rx="${width / 2 - 36}" ry="${height / 2 - 36}" fill="white" filter="url(#soft)"/></mask>
  </defs>
  <image href="data:image/png;base64,${fs.readFileSync(file).toString('base64')}" x="${x}" y="${y}" width="${width}" height="${height}" preserveAspectRatio="xMidYMid slice" mask="url(#oval)"/>`;

/** `marks` are { svg, from, to, fade }, with times in seconds. With `slide`, the number of seconds
 * for sliding in and out, `svg` is a function of how much is shown (0 to 1). */
export async function annotate({ chromium, video, marks, seconds, frameRate, workDir }) {
  if (!marks.length) return;
  const font = fs.readFileSync(new URL('./inter-display-bold.woff2', import.meta.url)).toString('base64');
  const directory = fs.mkdtempSync(path.join(workDir, 'marks-'));
  const executablePath = [process.env.CHROMIUM_PATH, '/usr/bin/chromium-browser', '/snap/bin/chromium'].find((file) => file && fs.existsSync(file));
  try {
    const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'], ...(executablePath ? { executablePath } : {}) });
    try {
      const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
      const draw = async (svg, file) => {
        await page.setContent(`<html><style>@font-face { font-family: "Inter Display"; font-weight: 700; src: url("data:font/woff2;base64,${font}"); }</style>
          <body style="margin:0"><svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080">${svg}</svg></body></html>`, { waitUntil: 'load' });
        await page.evaluate(() => document.fonts.ready);
        await page.screenshot({ path: path.join(directory, file), omitBackground: true });
      };
      for (const [index, { svg, slide, from, to = seconds }] of marks.entries()) {
        if ((typeof svg === 'function') !== Boolean(slide)) throw new Error('A mark that slides needs a function and `slide`');
        if (!slide) {
          await draw(svg, `${index}.png`);
          continue;
        }
        const frames = Math.round((to - from) * frameRate);
        const moving = Math.round(slide * frameRate);
        const drawn = new Map();
        for (let frame = 0; frame < frames; frame += 1) {
          const step = Math.min(moving, frame, frames - 1 - frame);
          const file = `${index}-${frame}.png`;
          if (drawn.has(step)) fs.copyFileSync(path.join(directory, drawn.get(step)), path.join(directory, file));
          else {
            await draw(svg(1 - (1 - step / moving) ** 3), file);
            drawn.set(step, file);
          }
        }
      }
    } finally {
      await browser.close();
    }
    const inputs = [];
    const filters = [];
    marks.forEach(({ from, to = seconds, fade = 0.25, slide }, index) => {
      const start = `setpts=PTS-STARTPTS+${from.toFixed(2)}/TB[m${index}]`;
      const place = `[${index ? `v${index - 1}` : '0:v'}][m${index}]overlay=eof_action=pass[v${index}]`;
      if (slide) {
        inputs.push('-framerate', String(frameRate), '-i', path.join(directory, `${index}-%d.png`));
        filters.push(`[${index + 1}:v]format=rgba,${start}`, place);
        return;
      }
      const length = Math.max(0.1, to - from);
      inputs.push('-loop', '1', '-framerate', String(frameRate), '-t', length.toFixed(2), '-i', path.join(directory, `${index}.png`));
      const fadeOut = to < seconds ? `,fade=t=out:st=${Math.max(0, length - fade).toFixed(2)}:d=${fade}:alpha=1` : '';
      filters.push(`[${index + 1}:v]format=rgba,fade=t=in:st=0:d=${fade}:alpha=1${fadeOut},${start}`, place);
    });
    const marked = path.join(directory, 'marked.webm');
    execFileSync('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', video, ...inputs, '-filter_complex', filters.join(';'),
      '-map', `[v${marks.length - 1}]`, '-an', '-t', String(seconds), '-r', String(frameRate), ...VIDEO, marked], { stdio: ['ignore', 'ignore', 'inherit'] });
    fs.copyFileSync(marked, video);
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
}
