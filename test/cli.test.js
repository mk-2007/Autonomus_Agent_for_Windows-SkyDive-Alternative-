import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseProposal } from '../src/note.js';

test('rejects extra fields, empty notes, terminal escapes and unsupported actions', () => {
  for (const p of [{ action: 'create_note', text: 'ok', path: 'x' },
    { action: 'create_note', text: '  ' }, { action: 'create_note', text: '\x1b[2J' },
    { action: 'unsupported' }]) assert.throws(() => parseProposal(JSON.stringify(p)));
});

test('CLI previews, declines and saves using a loopback Ollama fixture', { timeout: 20000 }, async t => {
  const cwd = await mkdtemp(join(tmpdir(), 'desktop-note-'));
  t.after(() => rm(cwd, { recursive: true, force: true }));
  const server = createServer((req, res) => {
    req.resume();
    res.end(JSON.stringify({ done: true, response: JSON.stringify({ action: 'create_note', text: 'Café' }) }));
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  const script = fileURLToPath(new URL('../src/cli.js', import.meta.url));
  for (const answer of [null, 'n', 'y']) {
    const child = spawn(process.execPath, [script, ...(answer ? ['--save'] : []), 'write a note'], {
      cwd, env: { ...process.env, PROVIDER: 'ollama', LOCAL_FALLBACK: 'false', OLLAMA_PORT: String(server.address().port) }
    });
    let output = '';
    child.stdout.on('data', chunk => {
      output += chunk;
      if (output.includes('[y/N]') && !child.stdin.writableEnded) child.stdin.end(answer + '\n');
    });
    const exit = await new Promise((resolve, reject) => {
      child.on('error', reject);
      child.on('close', resolve);
    });
    assert.equal(exit, 0);
    assert.match(output, /Preview \(ollama\)/);
    if (answer !== 'y') assert.deepEqual(await readdir(cwd), []);
  }
  const files = await readdir(join(cwd, 'notes'));
  assert.equal(files.length, 1);
  assert.equal(await readFile(join(cwd, 'notes', files[0]), 'utf8'), 'Café');
});
