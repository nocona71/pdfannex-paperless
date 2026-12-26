import test from 'node:test';
import assert from 'node:assert/strict';
import { waitForSavedSource } from '../scripts/wait-for-saved-source.mjs';

test('waits for the editor to persist the expected source', async () => {
  let reads = 0;
  await waitForSavedSource(() => ++reads === 1 ? 'before' : 'after', 'after', 'edit', 1000);
  assert.equal(reads, 2);
});

test('fails explicitly when the expected edit is never saved', async () => {
  await assert.rejects(
    waitForSavedSource(() => 'before', 'after', 'example edit', 0),
    /example edit \(first difference at 0; expected 5 characters, saved 6\)/,
  );
});
