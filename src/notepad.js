import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { readFile } from 'node:fs/promises';
import { setTimeout as delay } from 'node:timers/promises';
import { saveNote } from './note.js';

const run = promisify(execFile);
const script = fileURLToPath(new URL('./windows/edit-notepad.ps1', import.meta.url));

async function edit(path, text) {
  const shell = join(process.env.SystemRoot, 'System32/WindowsPowerShell/v1.0/powershell.exe');
  const pending = run(shell, ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', script],
    { timeout: 30000, windowsHide: true });
  pending.child.stdin.on('error', () => {}); // Process exit is reported by the promise.
  pending.child.stdin.end(JSON.stringify({ path, text }), 'utf8');
  await pending;
}

export async function writeInNotepad(text, editDocument = edit) {
  if (editDocument === edit && process.platform !== 'win32') throw new Error('Notepad requires Windows.');
  const path = await saveNote('');
  const normalize = value => value.replaceAll('\r\n', '\n');
  try {
    await editDocument(path, text);
    for (let attempt = 0; attempt < 20; attempt++) {
      const saved = await readFile(path, 'utf8');
      if (normalize(saved) === normalize(text)) return path;
      await delay(100);
    }
    throw new Error('The saved file did not match the proposed text.');
  } catch (error) {
    throw new Error('Notepad workflow stopped. Inspect ' + path + '\n' + error.message);
  }
}
