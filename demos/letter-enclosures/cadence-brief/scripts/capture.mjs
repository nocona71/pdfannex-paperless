// Record one scene of the letter with four enclosures.
import fs from 'node:fs';
import path from 'node:path';
import * as stage from '../../../desktop/stage.mjs';
import { box, ring } from '../../../brand/annotate.mjs';

const { BOTTOM, Editor, PAPERLESS, PROJECT, PdfViewer, TOP, at, checkPdf, click, cue, ensureBuilt, inProject, mark, pause, record, runCommand, step } = stage;
const template = fs.readFileSync(path.join(process.env.CADENCE_BRIEF_DIR, 'templates', 'letter.tex'), 'utf8');
const letterSource = () => ['invoice', 'contract', 'delivery'].reduce(
  (text, name) => text.replaceAll(`@@${name.toUpperCase()}_ID@@`, String(stage.state.documents[name])), template);

async function openInPaperless(page, id) {
  await page.goto(`${PAPERLESS}/documents/${id}/details`, { waitUntil: 'domcontentloaded' });
  await idBadge(page).waitFor({ state: 'visible', timeout: 30000 });
  await stage.showWholePage(page);
}
const idBadge = (page) => page.locator('.badge').filter({ hasText: /^\s*ID:\s*\d+\s*$/ });

await stage.playScene({
  async 'paperless-documents'() {
    await stage.startService();
    await stage.withBrowser(async (page) => {
      await stage.signIn(page);
      await page.goto(`${PAPERLESS}/documents/`, { waitUntil: 'domcontentloaded' });
      const link = page.locator('pngx-document-card-small').filter({ hasText: step('open-document').title }).getByTitle('Open', { exact: true });
      await link.waitFor({ state: 'visible', timeout: 30000 });
      await pause(1500);
      stage.putPointer(950, 900);
      await record(async () => {
        await at(cue(1) - 0.7);
        click(await link.boundingBox());
        await idBadge(page).waitFor({ state: 'visible', timeout: 10000 });
        await stage.showWholePage(page);
        const area = await idBadge(page).boundingBox();
        mark(ring({ x: area.x + 2, y: area.y - 8, width: area.width - 4, height: area.height + 16 }));
      });
    });
  },

  async 'write-source'() {
    // The storyboard adds these lines, so start without them.
    const complete = letterSource();
    const edits = stage.steps.filter((item) => item.action === 'insert-lines').map(({ first, last, before }) => {
      const lines = complete.split('\n');
      const [from, to, next] = [first, last ?? first, before].map((text) => lines.findIndex((line) => line.startsWith(text)));
      if (from < 0 || to < from || next !== to + 1) throw new Error(`Cannot find the lines to insert: ${first}`);
      return { before: lines[next], text: lines.slice(from, to + 1) };
    });
    const start = edits.reduce((text, { text: lines }) => text.replace(`${lines.join('\n')}\n`, ''), complete);
    const editor = Editor.open('/home/demo/letter.tex', start);
    stage.putPointer(1500, 700);
    await record(async () => {
      const [first, setup, documents] = edits;
      const insert = (edit, delay) => editor.edit(edit.before, [...edit.text, edit.before].join('\n'), { delay });
      const highlight = (texts, to) => editor.highlight(texts[0], texts.at(-1), { to });
      await at(0.8);
      await insert(first, 30);
      highlight(first.text, cue(1));
      await at(cue(1) + 0.1);
      await insert(setup, 22);
      highlight(setup.text, cue(2) - 0.3);
      await at(cue(2) - 0.2);
      editor.scrollToEnd();
      await insert(documents, 12);
      editor.scrollToEnd();
      if (editor.source !== complete) throw new Error('The scene did not reach the expected source');
      await at(cue(3) + 0.3);
      highlight(documents.text.slice(0, 2), cue(4));
      await at(cue(4) + 0.2);
      highlight(documents.text.slice(2), cue(5));
      await at(cue(5) + 0.5);
      for (const label of ['invoice', 'terms', 'contract', 'delivery']) editor.highlightText(`\\annexref{${label}}`);
    });
  },

  async 'latex-compile'() {
    await stage.resetProject(letterSource());
    await stage.openTerminal();
    await record(async () => {
      await at(0.8);
      await runCommand(step('run').command);
      await pause(1000);
    });
    checkPdf(5, 'Invoice No. 1042', 'Terms and conditions', 'Service contract', 'Enclosure 4: Delivery note');
  },

  async 'pdf-tour'() {
    await ensureBuilt(letterSource());
    await stage.withBrowser(async (page) => {
      const viewer = await PdfViewer.open(page);
      stage.putPointer(1760, 900);
      await record(async () => {
        await at(0.6);
        await viewer.scroll({ locator: viewer.link(1, 0), to: 480 });
        await at(2.4);
        for (const index of [0, 1, 2, 3]) {
          const { x, y, width, height } = await viewer.area(viewer.link(1, index));
          mark(box({ x: x - 6, y: y - 1, width: width + 12, height: height + 2 }), { to: cue(1) });
        }
        await at(cue(1) + 1.6);
        click(await viewer.area(viewer.link(1, 0)));
      });
    });
  },

  async 'pdf-list'() {
    await ensureBuilt(letterSource());
    await stage.withBrowser(async (page) => {
      const viewer = await PdfViewer.open(page);
      stage.putPointer(1760, 900);
      await viewer.scroll({ locator: viewer.link(1, 0), to: 400, duration: 1 });
      await record(async () => {
        await at(0.8);
        await viewer.scroll({ locator: viewer.link(1, 4), to: 560 });
        await at(cue(1) + 0.3);
        // The first four links are in the text, the next ones in the list.
        mark(box(await viewer.lineOf(viewer.link(1, 4))));
        mark(box(await viewer.lineOf(viewer.link(1, 5))));
      });
    });
  },

  async 'offline-rebuild'() {
    const source = letterSource();
    await ensureBuilt(source);
    const { before, after } = step('replace-line');
    stage.writeDesktop(`${PROJECT}/letter.tex`, source);
    inProject('latexmk letter.tex >/dev/null 2>&1');
    stage.stopService();
    const editor = Editor.open(`${PROJECT}/letter.tex`, source, TOP);
    editor.scrollToLine(editor.lineOf(before) + 4);
    await stage.openTerminal(BOTTOM);
    stage.putPointer(1500, 420);
    await record(async () => {
      await at(0.6);
      await runCommand('curl http://localhost:8000', { status: 'failure', timeout: 8000 });
      await at(cue(1) - 0.2);
      stage.showWindow('letter.tex');
      await editor.edit(before, after);
      editor.highlight(after);
      await at(cue(2) - 0.8);
      stage.showWindow('Terminal');
      await runCommand(step('run').command);
      await pause(1000);
    });
    checkPdf(5, 'Dear tax team,', 'Enclosure 4: Delivery note');
  },

  async 'accept-update'() {
    await ensureBuilt(letterSource());
    await stage.startService();
    const id = stage.state.documents.delivery;
    const headers = { Authorization: `Token ${await stage.apiToken()}`, Accept: 'application/json' };
    const versions = async () => (await stage.api(`/api/documents/${id}/`, { headers })).versions.length;
    if (await versions() < 2) {
      const form = new FormData();
      form.append('document', new Blob([fs.readFileSync(path.join(stage.runDir, 'documents', 'delivery-corrected.pdf'))], { type: 'application/pdf' }), 'delivery-corrected.pdf');
      await stage.api(`/api/documents/${id}/update_version/`, { method: 'POST', headers, body: form });
      await stage.waitFor(async () => await versions() >= 2, 'new version of the delivery note', 180000);
    }
    const [status, update, build] = [0, 1, 2].map((index) => step('run', index));
    await stage.openTerminal();
    await stage.withBrowser(async (page) => {
      await stage.signIn(page);
      await openInPaperless(page, id);
      stage.showWindow('Chromium');
      stage.putPointer(1900, 1070);
      await record(async () => {
        await at(cue(1) - 0.6);
        await page.goto(stage.EMPTY_PAGE);
        stage.showWindow('Terminal');
        await runCommand(status.command);
        await at(cue(2));
        await runCommand(update.command);
        await at(cue(3) - 0.5);
        await runCommand(build.command);
        const viewer = await PdfViewer.open(page, 5);
        stage.showWindow('PDF.js|letter|Chromium');
        await pause(600);
        const note = await viewer.lineOf(page.locator('.page[data-page-number="5"] .textLayer span').filter({ hasText: 'Corrected version' }).first());
        mark(box(note));
      });
    });
    if (!inProject('pdfannex status letter.tex').split('\n').filter(Boolean).every((line) => line.startsWith('up-to-date'))) throw new Error('The update was not accepted');
    checkPdf(5, 'Corrected version');
  },
});
