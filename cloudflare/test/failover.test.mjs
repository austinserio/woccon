import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { replay, userMessageSenders } from "../failover-worker.js";

function memKV() {
  const m = new Map();
  return {
    m,
    async get(k, type) {
      const e = m.get(k);
      if (!e) return null;
      return type === "arrayBuffer" ? e.v : typeof e.v === "string" ? e.v : new TextDecoder().decode(e.v);
    },
    async put(k, v, opts = {}) { m.set(k, { v, metadata: opts.metadata }); },
    async delete(k) { m.delete(k); },
    async list({ prefix, limit }) {
      const keys = [...m.keys()].filter((k) => k.startsWith(prefix)).sort();
      const page = keys.slice(0, limit).map((name) => ({ name, metadata: m.get(name).metadata }));
      return { keys: page, list_complete: keys.length <= limit };
    },
  };
}

const msgEvent = (id, extra = {}) => ({
  object: "page",
  entry: [{ id: "page1", messaging: [{ sender: { id }, message: { text: "hi", ...extra } }] }],
});

function ctx() {
  const waits = [];
  return { waits, waitUntil: (p) => waits.push(p) };
}

test("userMessageSenders skips echoes and receipts", () => {
  assert.deepEqual(userMessageSenders(msgEvent("u1")), ["u1"]);
  assert.deepEqual(userMessageSenders(msgEvent("u1", { is_echo: true })), []);
  assert.deepEqual(
    userMessageSenders({ object: "page", entry: [{ messaging: [{ sender: { id: "u2" }, delivery: {} }] }] }),
    [],
  );
});

test("passes through when the origin is up", async () => {
  const env = { QUEUE: memKV() };
  globalThis.fetch = async () => new Response("live", { status: 200 });
  const res = await worker.fetch(new Request("https://woccon.example/panel/"), env, ctx());
  assert.equal(await res.text(), "live");
});

test("queues a Messenger message when the origin is down, then replays it", async () => {
  const env = { QUEUE: memKV(), ORIGIN_URL: "https://woccon.example" };
  globalThis.fetch = async () => new Response("", { status: 530 });
  const req = new Request("https://woccon.example/webhook", {
    method: "POST",
    headers: { "content-type": "application/json", "x-hub-signature-256": "sha256=abc" },
    body: JSON.stringify(msgEvent("u1")),
  });
  const res = await worker.fetch(req, env, ctx());
  assert.equal(res.status, 200);
  assert.equal((await res.json()).queued, true);
  assert.equal(await env.QUEUE.get("pending"), "1");

  // Origin still down: replay does nothing.
  let r = await replay(env, Date.now(), async () => new Response("", { status: 530 }));
  assert.match(r.skipped, /530/);

  // Origin back: event goes to /webhook with the original signature, queue empties.
  const calls = [];
  r = await replay(env, Date.now(), async (url, init = {}) => {
    calls.push({ url, init });
    return new Response("{}", { status: 200 });
  });
  assert.equal(r.sent, 1);
  const post = calls.find((c) => c.url.endsWith("/webhook"));
  assert.equal(post.init.headers["x-hub-signature-256"], "sha256=abc");
  assert.equal(JSON.parse(new TextDecoder().decode(post.init.body)).entry[0].messaging[0].sender.id, "u1");
  assert.equal(await env.QUEUE.get("pending"), null);
  assert.equal([...env.QUEUE.m.keys()].filter((k) => k.startsWith("q:")).length, 0);
});

test("receipts are acknowledged but not stored", async () => {
  const env = { QUEUE: memKV() };
  globalThis.fetch = async () => new Response("", { status: 530 });
  const req = new Request("https://woccon.example/webhook", {
    method: "POST",
    body: JSON.stringify(msgEvent("u1", { is_echo: true })),
  });
  const res = await worker.fetch(req, env, ctx());
  assert.equal(res.status, 200);
  assert.equal(env.QUEUE.m.size, 0);
});

test("old events are dropped, not replayed", async () => {
  const env = { QUEUE: memKV(), ORIGIN_URL: "https://woccon.example" };
  const old = Date.now() - 25 * 3600 * 1000;
  await env.QUEUE.put(`q:${String(old).padStart(15, "0")}:x`, new TextEncoder().encode("{}"));
  await env.QUEUE.put("pending", "1");
  let posted = 0;
  const r = await replay(env, Date.now(), async (url) => {
    if (url.endsWith("/webhook")) posted++;
    return new Response("{}", { status: 200 });
  });
  assert.equal(r.dropped, 1);
  assert.equal(posted, 0);
});

test("a replay that finds the origin down is not queued again", async () => {
  const env = { QUEUE: memKV() };
  globalThis.fetch = async () => new Response("", { status: 530 });
  const req = new Request("https://woccon.example/webhook", {
    method: "POST",
    headers: { "x-woccon-replay": "1" },
    body: JSON.stringify(msgEvent("u1")),
  });
  const res = await worker.fetch(req, env, ctx());
  assert.equal(res.status, 503);
  assert.equal(env.QUEUE.m.size, 0);
});

test("offline page and health when the origin is down", async () => {
  const env = { QUEUE: memKV() };
  globalThis.fetch = async () => new Response("", { status: 530 });
  let res = await worker.fetch(new Request("https://woccon.example/panel/"), env, ctx());
  assert.equal(res.status, 503);
  assert.equal(res.headers.get("x-failover"), "offline");
  res = await worker.fetch(new Request("https://woccon.example/health"), env, ctx());
  assert.equal(res.status, 503);
});

test("verify handshake only with VERIFY_TOKEN", async () => {
  globalThis.fetch = async () => new Response("", { status: 530 });
  const u = "https://woccon.example/webhook?hub.mode=subscribe&hub.verify_token=t&hub.challenge=42";
  let res = await worker.fetch(new Request(u), { QUEUE: memKV() }, ctx());
  assert.equal(res.status, 403);
  res = await worker.fetch(new Request(u), { QUEUE: memKV(), VERIFY_TOKEN: "t" }, ctx());
  assert.equal(await res.text(), "42");
});

test("a passing /health check replays the queue", async () => {
  const env = { QUEUE: memKV(), ORIGIN_URL: "https://woccon.example" };
  await env.QUEUE.put(`q:${String(Date.now()).padStart(15, "0")}:a`, new TextEncoder().encode(JSON.stringify(msgEvent("u1"))));
  await env.QUEUE.put("pending", "1");
  const posted = [];
  globalThis.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    if (url.endsWith("/webhook")) posted.push(init);
    return new Response("{}", { status: 200 });
  };
  const c = ctx();
  const res = await worker.fetch(new Request("https://woccon.example/health"), env, c);
  assert.equal(res.status, 200);
  await Promise.all(c.waits);
  assert.equal(posted.length, 1);
  assert.equal(await env.QUEUE.get("pending"), null);
  assert.equal(await env.QUEUE.get("replaying"), null);
});
