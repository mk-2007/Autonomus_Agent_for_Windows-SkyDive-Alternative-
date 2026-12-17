import { createInterface } from 'node:readline/promises';
import { generate } from './provider.js';
import { runDesktop } from './desktop.js';
import { parseProposal, saveNote } from './note.js';

async function main(args) {
  const usage = 'Usage: npm start -- --desktop "Open Calculator and Notepad"\n       npm start -- [--save] "Write a note about ..."';
  if (args.length === 1 && args[0] === '--help') return console.log(usage);
  const save = args[0] === '--save';
  const desktop = args[0] === '--desktop';
  const parts = save || desktop ? args.slice(1) : args;
  const task = parts.join(' ').trim();
  if (!task || task.startsWith('--') || task.length > 8000) throw new Error(usage);
  if (desktop) return runDesktop(task);
  const result = await generate(task);
  const text = parseProposal(result.raw);
  console.log('Preview (' + result.provider + ')\n\n' + text + '\n');
  if (!save) return;
  const terminal = createInterface({ input: process.stdin, output: process.stdout });
  try {
    const answer = await terminal.question('Save this note? [y/N] ');
    if (answer.trim().toLowerCase() === 'y') console.log('Saved ' + await saveNote(text));
  } finally {
    terminal.close();
  }
}

main(process.argv.slice(2)).catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
