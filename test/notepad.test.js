import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { basename, join } from 'node:path';
import { createServer } from 'node:http';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { fileURLToPath } from 'node:url';
import { runDesktop } from '../src/desktop.js';
import { writeInNotepad } from '../src/notepad.js';

const text = 'Packing list\nCafé ☕\nTrain ticket';
const plan = async () => ({ provider: 'fixture', raw: JSON.stringify({ action: 'create_note', text }) });

test('desktop validates a note before editing and reports verification only after success', async () => {
  const messages = [];
  const settings = {
    observe: async () => [], plan, report: message => messages.push(message),
    writeNote: async content => { assert.equal(content, text); return 'note.txt'; }
  };
  await runDesktop('Write and save a packing list', settings);
  assert.equal(messages.at(-1), 'Verified saved note: note.txt');
  messages.length = 0;
  settings.writeNote = async () => { throw new Error('Editor unavailable'); };
  await assert.rejects(runDesktop('Write a note', settings), /Editor unavailable/);
  assert.ok(messages.every(message => !message.startsWith('Verified')));
  settings.plan = async () => ({ raw: JSON.stringify({ action: 'create_note', text, path: 'other.txt' }) });
  await assert.rejects(runDesktop('Write a note', settings), /invalid note proposal/);
});

test('independently checks the on-disk text, including newlines and trailing whitespace', async t => {
  const original = process.cwd();
  const directory = await mkdtemp(join(tmpdir(), 'verify-notepad-'));
  process.chdir(directory);
  t.after(async () => { process.chdir(original); await rm(directory, { recursive: true, force: true }); });
  const path = await writeInNotepad(text, async (target, content) => {
    assert.equal(await readFile(target, 'utf8'), '');
    await writeFile(target, content.replaceAll('\n', '\r\n'));
  });
  assert.equal(await readFile(path, 'utf8'), text.replaceAll('\n', '\r\n'));
  await assert.rejects(writeInNotepad(text, target => writeFile(target, text + ' ')), /did not match/);
});

test('live Windows CLI writes and verifies a real Notepad document', {
  skip: process.platform !== 'win32' || process.env.TEST_LIVE_NOTEPAD !== '1', timeout: 60000
}, async t => {
  const server = createServer((req, res) => {
    req.resume();
    res.end(JSON.stringify({ done: true, response: JSON.stringify({ action: 'create_note', text }) }));
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  const cli = fileURLToPath(new URL('../src/cli.js', import.meta.url));
  const { stdout } = await promisify(execFile)(process.execPath, [cli, '--desktop',
    'Open Notepad, type a packing list, save it, and verify the file.'], {
    env: { ...process.env, PROVIDER: 'ollama', LOCAL_FALLBACK: 'false', OLLAMA_PORT: String(server.address().port) }
  });
  const path = stdout.match(/^Verified saved note: (.+)$/m)?.[1].trim();
  assert.ok(path);
  assert.match(basename(path), /^[a-f0-9-]{36}\.txt$/);
  assert.equal((await readFile(path, 'utf8')).replaceAll('\r\n', '\n'), text);
});
