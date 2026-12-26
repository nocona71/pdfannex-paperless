export async function waitForSavedSource(readSaved, expected, edit, timeout = 5000) {
  const deadline = Date.now() + timeout;
  let saved;
  do {
    saved = readSaved();
    if (saved === expected) return;
    if (Date.now() >= deadline) break;
    await new Promise((resolve) => setTimeout(resolve, 100));
  } while (true);

  const mismatch = [...expected].findIndex((character, i) => character !== saved[i]);
  const index = mismatch < 0 ? Math.min(expected.length, saved.length) : mismatch;
  throw new Error(`Editor did not apply storyboard edit: ${edit} (first difference at ${index}; expected ${expected.length} characters, saved ${saved.length})`);
}
