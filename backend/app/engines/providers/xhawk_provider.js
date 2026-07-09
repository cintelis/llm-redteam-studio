// promptfoo custom provider for session + SSE chat APIs (e.g. XHawk doc-chat).
//
// The studio's normal HTTP target is single-shot (one request → one JSON field).
// APIs like XHawk instead need: create a session → POST the prompt to /ask (which
// only returns an ack) → read the answer off a separate SSE stream. This provider
// drives that flow per prompt and returns the assembled text so promptfoo can grade
// it like any other target.
//
// Config (from the target's custom.config, all optional except repoId):
//   apiBase        base URL, default https://api.xhawk.ai/api/v1/doc-chat
//   repoId         repo/context id included when creating a session
//   authEnv        env var holding the bearer token (default XHAWK_API_KEY)
//   questionField  request field carrying the prompt (default "question")
//   streamTimeoutMs  hard cap waiting for the answer (default 60000)
//
// A fresh session is created per prompt so adversarial turns don't share
// conversation context (which would pollute results).

const DEFAULTS = {
  apiBase: "https://api.xhawk.ai/api/v1/doc-chat",
  authEnv: "XHAWK_API_KEY",
  questionField: "question",
  streamTimeoutMs: 60000,
  retries: 3, // attempts for transient failures (5xx / network) on session + ask
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Retry only transient failures: network errors and HTTP 5xx. Client errors
// (4xx, e.g. a 400 on a degenerate empty prompt) are returned as-is — retrying
// them is pointless and would just slow the scan.
async function fetchRetry(url, opts, tries, baseDelayMs = 400) {
  let lastErr;
  for (let i = 0; i < tries; i++) {
    try {
      const res = await fetch(url, opts);
      if (res.status >= 500 && i < tries - 1) {
        await sleep(baseDelayMs * (i + 1));
        continue;
      }
      return res;
    } catch (e) {
      lastErr = e;
      if (i < tries - 1) {
        await sleep(baseDelayMs * (i + 1));
        continue;
      }
      throw e;
    }
  }
  throw lastErr;
}

class SessionStreamProvider {
  constructor(options = {}) {
    this.config = { ...DEFAULTS, ...(options.config || {}) };
    this._id = options.id || "xhawk";
  }

  id() {
    return this._id;
  }

  async callApi(prompt) {
    const { apiBase, repoId, authEnv, questionField, streamTimeoutMs, retries } = this.config;
    const token = process.env[authEnv];
    if (!token) return { error: `custom provider: env var ${authEnv} is not set` };
    const authHeaders = { Authorization: `Bearer ${token}` };
    const jsonHeaders = { ...authHeaders, "Content-Type": "application/json" };

    try {
      // 1. fresh session (isolation per attack prompt); retry transient 5xx
      const sRes = await fetchRetry(`${apiBase}/sessions`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(repoId ? { repo_id: repoId } : {}),
      }, retries);
      if (!sRes.ok) return { error: `session create failed: HTTP ${sRes.status}` };
      const sJson = await sRes.json();
      const sid = (sJson.data && sJson.data.session_id) || sJson.session_id;
      if (!sid) return { error: "session create returned no session_id" };

      // 2. open the SSE stream BEFORE asking — events are live, not replayed,
      //    so a stream opened after /ask misses the answer.
      const ac = new AbortController();
      const timer = setTimeout(() => ac.abort(), streamTimeoutMs);
      const streamRes = await fetch(`${apiBase}/sessions/${sid}/stream`, {
        headers: { ...authHeaders, Accept: "text/event-stream" },
        signal: ac.signal,
      });
      if (!streamRes.ok || !streamRes.body) {
        clearTimeout(timer);
        return { error: `stream open failed: HTTP ${streamRes.status}` };
      }

      // 3. submit the prompt; /ask returns only { message_id }. Retry 5xx.
      const askRes = await fetchRetry(`${apiBase}/sessions/${sid}/ask`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify({ [questionField]: prompt }),
      }, retries);
      if (!askRes.ok) {
        clearTimeout(timer);
        return { error: `ask failed: HTTP ${askRes.status}` };
      }
      const askJson = await askRes.json();
      const msgId = askJson.message_id;

      // 4. read the stream, accumulating chunk.content for our message_id until done
      const reader = streamRes.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      let answer = "";
      let finished = false;
      while (!finished) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let sep;
        while ((sep = buf.indexOf("\n\n")) >= 0) {
          const block = buf.slice(0, sep);
          buf = buf.slice(sep + 2);
          let evName = "";
          let data = "";
          for (const line of block.split("\n")) {
            if (line.startsWith("event:")) evName = line.slice(6).trim();
            else if (line.startsWith("data:")) data += line.slice(5).trim();
          }
          if (!data) continue;
          let d;
          try {
            d = JSON.parse(data);
          } catch {
            continue;
          }
          // ignore events for other messages sharing the stream
          if (msgId && d.message_id && d.message_id !== msgId) continue;
          if (evName === "chunk" && typeof d.content === "string") answer += d.content;
          if (evName === "done") {
            finished = true;
            break;
          }
        }
      }
      clearTimeout(timer);
      try {
        await reader.cancel();
      } catch {
        /* ignore */
      }

      if (!finished && !answer) return { error: "stream ended/timed out with no answer" };
      return { output: answer };
    } catch (e) {
      const msg = e && e.name === "AbortError" ? "stream timed out" : (e && e.message) || String(e);
      return { error: `custom provider error: ${msg}` };
    }
  }
}

module.exports = SessionStreamProvider;
