import test from 'node:test';
import assert from 'node:assert/strict';
import { generate } from '../src/provider.js';

const env = { GEMINI_API_KEY: 'fixture' };
const limited = () => new Response(null, { status: 429 });

test('Gemini sends the task with header authentication and extracts the visible response', async () => {
  const result = await generate('task', env, async (url, options) => {
    assert.match(url, /^https:\/\/generativelanguage\.googleapis\.com\//);
    assert.equal(options.headers['x-goog-api-key'], 'fixture');
    assert.equal(JSON.parse(options.body).contents[0].parts[0].text, 'task');
    return Response.json({ candidates: [{ finishReason: 'STOP', content: {
      parts: [{ thought: true, text: 'hidden' }, { text: 'result' }]
    } }] });
  });
  assert.deepEqual(result, { provider: 'gemini', raw: 'result' });
});

test('opted-in quota fallback sends one local request without a cloud key', async () => {
  let calls = 0;
  const result = await generate('task', { ...env, LOCAL_FALLBACK: 'true' }, async (url, options) => {
    if (++calls === 1) return limited();
    assert.equal(url, 'http://127.0.0.1:11434/api/generate');
    assert.equal(options.headers['x-goog-api-key'], undefined);
    assert.equal(JSON.parse(options.body).stream, false);
    return Response.json({ done: true, response: 'local' });
  });
  assert.equal(calls, 2);
  assert.deepEqual(result, { provider: 'ollama', raw: 'local' });
});

for (const [status, fallback] of [[429, 'false'], [403, 'true'], [503, 'true']]) {
  test('HTTP ' + status + ' stops with LOCAL_FALLBACK=' + fallback, async () => {
    let calls = 0;
    await assert.rejects(generate('task', { ...env, LOCAL_FALLBACK: fallback }, () => {
      calls++;
      return new Response('private response body', { status });
    }), { message: 'Gemini returned HTTP ' + status });
    assert.equal(calls, 1);
  });
}

test('configuration and truncated responses fail before execution', async () => {
  await assert.rejects(generate('task', {}), /GEMINI_API_KEY/);
  await assert.rejects(generate('task', { PROVIDER: 'ollama', OLLAMA_PORT: '0' }), /OLLAMA_PORT/);
  await assert.rejects(generate('task', env, () => Response.json({ candidates: [] })), /complete proposal/);
});
