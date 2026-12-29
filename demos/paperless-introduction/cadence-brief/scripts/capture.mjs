// Record one scene of the application letter with a CV from Paperless-ngx.
import fs from 'node:fs';
import path from 'node:path';
import * as stage from '../../../desktop/stage.mjs';
import { arrow, box, oval, ring, toast } from '../../../brand/annotate.mjs';

const { Editor, PAPERLESS, PdfViewer, at, checkPdf, click, cue, ensureBuilt, mark, pause, record, step } = stage;
const documentId = String(stage.state.documents.cv);
const template = fs.readFileSync(path.join(process.env.CADENCE_BRIEF_DIR, 'templates', 'application-letter.tex'), 'utf8');
const letterSource = (id = documentId) => template.replace('@@PAPERLESS_DOCUMENT_ID@@', id);
const EDITOR_FILE = '/home/demo/letter.tex';
const INCLUDE = '\\includepaperless[label=cv]';

const idBadge = (page) => page.locator('.badge').filter({ hasText: new RegExp(`^\\s*ID:\\s*${documentId}\\s*$`) });
/** Zoom in on the open document and return the screen area of its ID. */
async function zoomToId(page, context, zoom, duration) {
  await idBadge(page).waitFor({ state: 'visible', timeout: 30000 });
  await stage.showWholePage(page);
  const session = await context.newCDPSession(page);
  const frames = Math.max(1, Math.round(duration / 40));
  for (let i = 1; i <= frames; i++) {
    const t = i / frames;
    await session.send('Emulation.setPageScaleFactor', { pageScaleFactor: 1 + (zoom - 1) * t * t * (3 - 2 * t) });
    await pause(40);
  }
  await session.detach();
  await pause(300);
  const area = await idBadge(page).boundingBox();
  const view = await page.evaluate(() => ({ x: visualViewport.offsetLeft, y: visualViewport.offsetTop, scale: visualViewport.scale }));
  const found = { x: (area.x - view.x) * view.scale, y: (area.y - view.y) * view.scale, width: area.width * view.scale, height: area.height * view.scale };
  if (found.x < 0 || found.y < 0 || found.x + found.width > 1920 || found.y + found.height > 1080) throw new Error('The document ID is outside the screen');
  return found;
}

await stage.playScene({
  async 'latex-source'() {
    const complete = letterSource('');
    const edits = stage.steps.filter((item) => item.after).map(({ before, after }) => ({ before, after }));
    const start = [...edits].reverse().reduce((text, { before, after }) => {
      if (text.split(after).length !== 2) throw new Error('The letter does not match the storyboard edits');
      return text.replace(after, before);
    }, complete);
    const editor = Editor.open(EDITOR_FILE, start);
    stage.putPointer(1500, 700);
    await record(async () => {
      const [load, list, include, reference] = edits;
      const edit = ({ before, after }) => editor.edit(before, after);
      // Later edits are further down, so these lines stay where they are.
      const highlight = (text) => editor.highlight(text);
      await at(1.5);
      await edit(load);
      highlight('\\usepackage{pdfannex-paperless}');
      await at(cue(1) + 0.3);
      await edit(list);
      highlight('\\listofannexes');
      await edit(include);
      highlight(INCLUDE);
      await at(cue(2) - 1);
      await edit(reference);
      highlight(reference.after);
      if (editor.source !== complete) throw new Error('The scene did not reach the expected source');
      const from = { x: editor.x(editor.lines[editor.lineOf(reference.after)].indexOf('{cv}') + 2), y: editor.y(editor.lineOf(reference.after)) };
      const to = { x: editor.x(editor.lines[editor.lineOf(INCLUDE)].indexOf('=cv]') + 2), y: editor.y(editor.lineOf(INCLUDE)) };
      for (const { x, y } of [from, to]) mark(ring({ x: x - 38, y: y - 30, width: 76, height: 60 }));
      mark(arrow(`M${from.x + 50} ${from.y} C 1500 ${from.y}, 1500 ${to.y - 120}, ${to.x + 34} ${to.y - 38}`));
      // Each edit is saved already; the message belongs to the last sentence.
      await at(cue(4) + 0.6);
      mark(toast('Saved as letter.tex'), { slide: 0.7 });
    });
  },

  async 'paperless-document'() {
    await stage.withBrowser(async (page, context) => {
      await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: PAPERLESS });
      await stage.startService();
      await stage.signIn(page);
      await page.goto(`${PAPERLESS}/documents/`, { waitUntil: 'domcontentloaded' });
      const link = page.locator('pngx-document-card-small').filter({ hasText: step('open-document').title }).getByTitle('Open', { exact: true });
      await link.waitFor({ state: 'visible', timeout: 30000 });
      await page.evaluate(() => navigator.clipboard.writeText(''));
      await pause(1000);
      stage.putPointer(950, 800);
      await record(async () => {
        await at(1);
        click(await link.boundingBox());
        const id = await zoomToId(page, context, step('copy-document-id').zoom, 1200);
        await at(cue(1) + 1.8);
        click(id);
        await stage.waitFor(() => page.evaluate((text) => navigator.clipboard.readText().then((copied) => copied === text), documentId), 'copied document ID', 1500);
      });
    });
  },

  async 'latex-insert-id'() {
    const picture = path.join(stage.runDir, 'paperless-origin.png');
    let id;
    await stage.startService();
    await stage.withBrowser(async (page, context) => {
      await stage.signIn(page);
      await page.goto(`${PAPERLESS}/documents/${documentId}/details`, { waitUntil: 'domcontentloaded' });
      id = await zoomToId(page, context, step('insert-document-id').zoom, 40);
      stage.putPointer(1900, 1070);
      stage.desktop('ffmpeg', '-y', '-loglevel', 'error', '-f', 'x11grab', '-draw_mouse', '0', '-video_size', '1920x1080', '-i', ':99', '-frames:v', '1', '/tmp/origin.png');
      fs.writeFileSync(picture, stage.readDesktop('/tmp/origin.png'));
    });
    const editor = Editor.open(EDITOR_FILE, letterSource(''));
    stage.putPointer(1100, 700);
    await record(async () => {
      const { crop, place } = step('insert-document-id');
      const cropped = path.join(stage.runDir, 'paperless-crop.png');
      // The logo is in the corner of the screen: continue the picture's edges so that it fits into the oval.
      const [left, top] = [-crop.x, -crop.y];
      stage.crop(picture, `crop=${crop.width - left}:${crop.height - top}:0:0,pad=${crop.width}:${crop.height}:${left}:${top},fillborders=left=${left}:top=${top}:mode=smear`, cropped);
      mark(oval(cropped, place), { from: 0.8, fade: 0.8 });
      const line = editor.lineOf(INCLUDE);
      const target = { x: editor.x(editor.lines[line].indexOf(']{}') + 2), y: editor.y(line) };
      await at(cue(1) - 0.3);
      click(target);
      await pause(500);
      editor.type(documentId, 250);
      const scale = place.width / crop.width;
      const origin = { x: place.x + (id.x - crop.x) * scale - 14, y: place.y + (id.y - crop.y) * scale - 12, width: id.width * scale + 28, height: id.height * scale + 24 };
      mark(ring(origin));
      mark(ring({ x: target.x - 28, y: target.y - 30, width: 56 + documentId.length * stage.COLUMN, height: 60 }));
      const from = { x: origin.x + origin.width / 2, y: origin.y + origin.height + 8 };
      mark(arrow(`M${from.x} ${from.y} C ${from.x} ${from.y + 190}, ${target.x + 230} ${target.y + 120}, ${target.x + 44} ${target.y + 34}`));
      await pause(600);
      await editor.save(letterSource(), 'document ID');
    });
  },

  async 'latex-compile'() {
    await stage.resetProject(letterSource());
    await stage.openTerminal();
    await record(async () => {
      await at(1.5);
      await stage.runCommand(step('run').command);
      await pause(600);
    });
    const pages = checkPdf(3, 'Example Company', 'Sample Consulting', 'Selected Projects');
    for (const number of [2, 3]) {
      const printed = [...pages[number - 1].matchAll(/^\s*Page (\d+)\s*$/gm)].map((match) => match[1]);
      if (printed.join() !== String(number)) throw new Error(`Expected page number ${number} on page ${number}, found ${printed}`);
    }
  },

  async 'pdf-preview'() {
    await ensureBuilt(letterSource());
    await stage.withBrowser(async (page) => {
      const viewer = await PdfViewer.open(page);
      stage.putPointer(1760, 900);
      await record(async () => {
        await at(1.5);
        await viewer.scroll({ number: 2, duration: 2200 });
        await at(4.6);
        await viewer.scroll({ number: 3, duration: 1800 });
        await at(cue(1) + 0.6);
        click(await viewer.area(viewer.bookmark('Curriculum Vitae')));
        await at(cue(2) + 0.6);
        click(await viewer.area(viewer.bookmark('Application Letter')));
        await at(cue(3) + 0.2);
        await viewer.scroll({ locator: viewer.link(1, 1), to: 620, duration: 1200 });
        mark(box(await viewer.lineOf(viewer.link(1, 1))), { to: cue(3) + 4 });
        await at(cue(3) + 3.4);
        click(await viewer.area(viewer.link(1, 1)));
        await pause(700);
      });
    });
  },
});
