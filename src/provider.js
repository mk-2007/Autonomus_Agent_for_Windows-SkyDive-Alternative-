const noteInstruction = 'For a request to write a note, return only JSON with exactly two fields: {"action":"create_note","text":"note content"}. For anything else return {"action":"unsupported"}.';

async function request(url, headers, payload, send, provider) {
  let response;
  try {
    response = await send(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...headers },
      body: JSON.stringify(payload),
      redirect: 'error',
      signal: AbortSignal.timeout(60000)
    });
  } catch {
    throw new Error(provider + ' connection failed or timed out.');
  }
  if (!response.ok) {
    const error = new Error(provider + ' returned HTTP ' + response.status);
    error.status = response.status;
    throw error;
  }
  try {
    return await response.json();
  } catch {
    throw new Error(provider + ' returned an unreadable response.');
  }
}

export async function generate(task, env = process.env, send = fetch, instruction = noteInstruction) {
  const provider = env.PROVIDER ?? 'gemini';
  const fallback = env.LOCAL_FALLBACK ?? 'false';
  if (!['true', 'false'].includes(fallback)) throw new Error('LOCAL_FALLBACK must be true or false.');
  if (!['gemini', 'ollama'].includes(provider)) throw new Error('PROVIDER must be gemini or ollama.');

  if (provider === 'gemini') {
    if (!env.GEMINI_API_KEY?.trim()) throw new Error('Set GEMINI_API_KEY or choose PROVIDER=ollama.');
    const model = env.GEMINI_MODEL ?? 'gemini-3.5-flash-lite';
    if (!/^[a-zA-Z0-9._-]+$/.test(model)) throw new Error('Invalid GEMINI_MODEL.');
    try {
      const data = await request(
        'https://generativelanguage.googleapis.com/v1beta/models/' + model + ':generateContent',
        { 'x-goog-api-key': env.GEMINI_API_KEY },
        {
          systemInstruction: { parts: [{ text: instruction }] },
          contents: [{ role: 'user', parts: [{ text: task }] }],
          generationConfig: { responseMimeType: 'application/json' }
        }, send, 'Gemini'
      );
      const candidate = data?.candidates?.[0];
      if (candidate?.finishReason !== 'STOP') throw new Error('Gemini did not return a complete proposal.');
      return { provider, raw: candidate.content?.parts?.filter(p => !p.thought).map(p => p.text).join('') };
    } catch (error) {
      if (error.status !== 429 || fallback !== 'true') throw error;
    }
  }

  const port = env.OLLAMA_PORT ?? '11434';
  if (!/^\d{1,5}$/.test(port) || +port < 1 || +port > 65535) throw new Error('Invalid OLLAMA_PORT.');
  const data = await request('http://127.0.0.1:' + port + '/api/generate', {}, {
    model: env.OLLAMA_MODEL ?? 'qwen2.5:3b',
    prompt: task, system: instruction, stream: false, format: 'json'
  }, send, 'Ollama');
  if (data?.done !== true) throw new Error('Ollama did not return a complete proposal.');
  return { provider: 'ollama', raw: data.response };
}
