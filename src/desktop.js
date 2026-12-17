import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { generate } from './provider.js';
import { parseProposal } from './note.js';
import { writeInNotepad } from './notepad.js';

const programs = new Map([['calculator', 'calc.exe'], ['notepad', 'notepad.exe']]);
const instructions = [
  'Given a JSON object with task and running app IDs, return exactly one JSON object.',
  'For a request to create and save a new text document in Notepad, return {"action":"create_note","text":"full requested content"}.',
  'The app chooses a new filename in notes/ and verifies the saved content.',
  'For launch-only requests return {"apps":["calculator","notepad"]} with only the requested IDs in request order.',
  'Return {"apps":[]} for unsupported tasks, including edits to an existing file, a specific destination, or mixed workflows.'
].join(' ');
const runFile = promisify(execFile);

function systemFile(name) {
  return join(process.env.SystemRoot, 'System32', name);
}

export async function observeWindows() {
  if (process.platform !== 'win32') throw new Error('Desktop actions require Windows.');
  const script = "Get-Process -Name CalculatorApp,Calculator,Win32Calc,Notepad -ErrorAction SilentlyContinue | Where-Object { $_.SessionId -eq (Get-Process -Id $PID).SessionId } | ForEach-Object { $_.ProcessName }; exit 0";
  const { stdout } = await runFile(systemFile('WindowsPowerShell/v1.0/powershell.exe'),
    ['-NoProfile', '-NonInteractive', '-Command', script], { windowsHide: true, timeout: 10000 });
  const names = stdout.toLowerCase().split(/\s+/);
  return [...programs.keys()].filter(id => id === 'calculator'
    ? names.some(name => ['calculatorapp', 'calculator', 'win32calc'].includes(name))
    : names.includes(id));
}

async function launchWindows(id) {
  // PowerShell exits after starting the desktop app, even when the app stays open.
  const executable = programs.get(id);
  if (!executable) throw new Error('Unsupported desktop action.');
  await runFile(systemFile('WindowsPowerShell/v1.0/powershell.exe'), ['-NoProfile', '-NonInteractive',
    '-Command', "Start-Process -ErrorAction Stop -FilePath (Join-Path $env:SystemRoot 'System32/" + executable + "')"],
  { windowsHide: true, timeout: 10000 });
}

export async function runDesktop(task, {
  observe = observeWindows, launch = launchWindows, plan = generate, pause = delay, report = console.log,
  writeNote = writeInNotepad
} = {}) {
  let running = await observe();
  const result = await plan(JSON.stringify({ task, running }), process.env, fetch, instructions);
  let proposal;
  try { proposal = JSON.parse(result.raw); } catch { throw new Error('Invalid desktop plan JSON.'); }
  if (proposal?.action === 'create_note') {
    const text = parseProposal(result.raw);
    report('Plan (' + result.provider + '): create a new document in Notepad and verify its contents.');
    const path = await writeNote(text);
    report('Verified saved note: ' + path);
    return;
  }
  const apps = proposal?.apps;
  if (!Array.isArray(apps) || Object.keys(proposal).length !== 1 ||
      apps.length > programs.size || new Set(apps).size !== apps.length ||
      apps.some(id => !programs.has(id))) throw new Error('Invalid desktop plan.');
  if (!apps.length) throw new Error('Desktop mode supports opening Calculator and Notepad or creating a new Notepad document.');
  report('Plan (' + result.provider + '): ensure running: ' + apps.join(', '));
  for (const id of apps) {
    running = await observe();
    if (running.includes(id)) continue;
    await launch(id);
    for (let poll = 0; poll < 10; poll++) {
      await pause(300);
      running = await observe();
      if (running.includes(id)) break;
    }
    if (!running.includes(id)) throw new Error('Could not verify ' + id + ' started. Stopped.');
    report('Observed ' + id + ' running.');
  }
  running = await observe();
  if (!apps.every(id => running.includes(id))) throw new Error('Requested apps are no longer all running.');
  report('Verified running: ' + apps.join(', '));
}
