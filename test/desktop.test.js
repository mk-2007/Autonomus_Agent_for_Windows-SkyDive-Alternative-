import test from 'node:test';
import assert from 'node:assert/strict';
import { runDesktop } from '../src/desktop.js';

function fixture(apps) {
  const running = new Set();
  const launched = [];
  const options = {
    plan: async () => ({ provider: 'fixture', raw: JSON.stringify({ apps }) }),
    observe: async () => [...running],
    launch: async id => { launched.push(id); running.add(id); },
    pause: async () => {}, report: () => {}
  };
  return { running, launched, options };
}

test('launches missing apps and a repeated goal performs no more launches', async () => {
  const { options, launched } = fixture(['calculator', 'notepad']);
  await runDesktop('open both', options);
  await runDesktop('open both', options);
  assert.deepEqual(launched, ['calculator', 'notepad']);
});

test('waits for delayed startup and stops before later actions on verification failure', async () => {
  const { options, running, launched } = fixture(['notepad', 'calculator']);
  let polls = 0;
  options.launch = async id => launched.push(id);
  options.pause = async () => { if (++polls === 2) running.add('notepad'); };
  await assert.rejects(runDesktop('open both', options), /verify calculator/);
  assert.deepEqual(launched, ['notepad', 'calculator']);
  assert.equal(polls, 12);
  running.clear();
  launched.length = 0;
  await assert.rejects(runDesktop('open both', options), /verify notepad/);
  assert.deepEqual(launched, ['notepad']);
});

for (const apps of [[], ['notepad', 'notepad'], ['cmd.exe']]) {
  test('rejects unsupported plan ' + JSON.stringify(apps), async () => {
    const { options, launched } = fixture(apps);
    await assert.rejects(runDesktop('request', options));
    assert.equal(launched.length, 0);
  });
}
