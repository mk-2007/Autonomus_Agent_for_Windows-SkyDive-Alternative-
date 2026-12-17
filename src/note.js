import { mkdir, writeFile } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import { resolve, join } from 'node:path';

export function parseProposal(raw) {
  let plan;
  try {
    plan = JSON.parse(raw);
  } catch {
    throw new Error('The model returned invalid JSON.');
  }
  if (plan?.action === 'unsupported' && Object.keys(plan).length === 1) {
    throw new Error('This version supports writing a plain-text note.');
  }
  if (plan?.action !== 'create_note' || Object.keys(plan).length !== 2 ||
      typeof plan.text !== 'string' || !plan.text.trim() || plan.text.length > 16000 ||
      /[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/u.test(plan.text.replaceAll('\r\n', '\n'))) {
    throw new Error('The model returned an invalid note proposal.');
  }
  return plan.text;
}

export async function saveNote(text) {
  const directory = resolve('notes');
  await mkdir(directory, { recursive: true });
  const path = join(directory, randomUUID() + '.txt');
  await writeFile(path, text, { flag: 'wx', mode: 0o600 });
  return path;
}
