// WocconWaker failover Worker (personal Cloudflare account, zone austinserio.com).
//
// Sits in front of woccon.austinserio.com. Every request goes to the origin (the UIC
// tunnel) first. Only when the origin can't be reached (tunnel down, 52x, 530, 502/504)
// does the Worker step in:
//
//   POST /webhook   Messenger events are saved in KV and Meta gets a 200, so Meta keeps
//                   the webhook subscribed and nothing is lost. A cron job replays the
//                   saved events to the origin, oldest first, once /health answers again
//                   (on the cron, if the account has one, and whenever a /health check
//                   passes through the Worker with a 200, e.g. the uic-monitor's 5-min probe).
//                   Events older than MAX_AGE_MS are dropped instead of answered late.
//                   With the offline bot configured (bot.js: PAGE_ACCESS_TOKEN, FOUNDRY_API_KEY,
//                   FOUNDRY_ENDPOINT), messages are answered right away the way the app would
//                   and are not replayed; if answering fails they stay queued. Without it, and
//                   with PAGE_ACCESS_TOKEN set, the sender gets one short "back soon" reply
//                   (at most once per NOTIFY_EVERY_S per person).
//   GET /webhook    Meta's verify handshake, answered only if VERIFY_TOKEN is set.
//   /health         503 JSON with x-failover: offline, so monitors see the outage.
//   /panel, /api    The public pages (Rules, Dictionary, Comparative, Listen audio) from the
//                   offline copy in copy.js: same panel build, data from D1. Signing in and
//                   editing answer 503.
//   anything else   A small offline page (503).
//
// GET /__failover/preview sets a cookie that shows the copy even while UIC is up (for checks);
// /__failover/preview?off clears it.
//
// GET /__failover/status reports how many events are waiting (never forwarded).

import { serveCopy } from "./copy.js";
import { answerWebhook, botEnabled } from "./bot.js";

const PREVIEW_COOKIE = "woccon_copy=1";
const ORIGIN_DOWN = new Set([502, 504, 520, 521, 522, 523, 524, 525, 526, 527, 530]);
const MAX_BODY = 64 * 1024;
const MAX_AGE_MS = 24 * 3600 * 1000;
const KEY_TTL_S = 2 * 24 * 3600;
const NOTIFY_EVERY_S = 6 * 3600;
const REPLAY_PER_RUN = 25;
const REPLAY_HEADER = "x-woccon-replay";

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === "/__failover/status") return status(env);
    if (url.pathname === "/__failover/preview") return preview(url);
    if (env.DB && (request.headers.get("cookie") || "").includes(PREVIEW_COOKIE) && url.pathname !== "/webhook") {
      const res = await serveCopy(request, env, url);
      if (res) return res;
    }

    const isWebhookPost = request.method === "POST" && url.pathname === "/webhook";
    let body = null;
    if (isWebhookPost) body = await request.arrayBuffer();

    try {
      const res = await fetch(isWebhookPost ? new Request(request, { body }) : request);
      if (!ORIGIN_DOWN.has(res.status)) {
        if (url.pathname === "/health" && res.status === 200 && !request.headers.get(REPLAY_HEADER)) {
          ctx.waitUntil(replay(env).catch((err) => console.log("replay failed", String(err))));
        }
        return res;
      }
    } catch (err) {
      console.log("origin fetch failed", String(err));
    }

    // A replay from our own cron that finds the origin down again must not be re-queued.
    if (request.headers.get(REPLAY_HEADER)) return json(503, { status: "origin down" });

    if (isWebhookPost) return queueWebhook(request, body, env, ctx);
    if (request.method === "GET" && url.pathname === "/webhook") return verify(url, env);
    if (url.pathname === "/health") return json(503, { status: "offline", failover: true });
    if (env.DB) {
      const res = await serveCopy(request, env, url);
      if (res) return res;
    }
    return offlinePage();
  },

  async scheduled(_event, env, ctx) {
    ctx.waitUntil(replay(env));
  },
};

// ---------------------------------------------------------------- webhook queue

async function queueWebhook(request, body, env, ctx) {
  if (body.byteLength > MAX_BODY) return json(413, { status: "too large" });
  let data;
  try {
    data = JSON.parse(new TextDecoder().decode(body));
  } catch {
    return json(400, { status: "bad json" });
  }
  if (data?.object !== "page" || !Array.isArray(data.entry)) {
    return json(200, { status: "ignored" });
  }

  const senders = userMessageSenders(data);
  // Delivery/read receipts and echoes carry nothing to answer: acknowledge, don't store.
  if (senders.length === 0) return json(200, { status: "ok", queued: false });

  const key = `q:${String(Date.now()).padStart(15, "0")}:${crypto.randomUUID()}`;
  try {
    await env.QUEUE.put(key, body, {
      expirationTtl: KEY_TTL_S,
      metadata: {
        sig: request.headers.get("x-hub-signature-256") || "",
        sig1: request.headers.get("x-hub-signature") || "",
      },
    });
    if (!(await env.QUEUE.get("pending"))) await env.QUEUE.put("pending", "1");
  } catch (err) {
    // KV full or failing: a 500 makes Meta retry later instead of losing the message.
    console.log("queue write failed", String(err));
    return json(500, { status: "queue unavailable" });
  }

  if (botEnabled(env) && env.ASSETS) {
    ctx.waitUntil(answerOffline(key, data, senders, request, env));
  } else if (env.PAGE_ACCESS_TOKEN) {
    ctx.waitUntil(notifySenders(senders, env));
  }
  return json(200, { status: "ok", queued: true });
}

// Answer with the offline bot; once every message is answered, drop it from the replay queue so
// the real bot doesn't answer it a second time later.
async function answerOffline(key, data, senders, request, env) {
  try {
    if (await answerWebhook(env, data, new URL(request.url).origin)) {
      await env.QUEUE.delete(key);
      return;
    }
  } catch (err) {
    console.log("offline bot failed", String(err));
  }
  await notifySenders(senders, env);
}

export function userMessageSenders(data) {
  const ids = new Set();
  for (const entry of data.entry || []) {
    for (const ev of entry.messaging || []) {
      const id = ev?.sender?.id;
      if (!id) continue;
      if (ev.message && !ev.message.is_echo) ids.add(String(id));
      else if (ev.postback) ids.add(String(id));
    }
  }
  return [...ids];
}

async function notifySenders(senders, env) {
  const text =
    env.OFFLINE_REPLY ||
    "Woccon is offline for a little while. Your message is saved, and I'll answer when I'm back.";
  for (const id of senders) {
    const k = `notified:${id}`;
    if (await env.QUEUE.get(k)) continue;
    try {
      const res = await fetch(
        "https://graph.facebook.com/v21.0/me/messages?access_token=" +
          encodeURIComponent(env.PAGE_ACCESS_TOKEN),
        {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ recipient: { id }, messaging_type: "RESPONSE", message: { text } }),
        },
      );
      console.log("offline reply", res.status);
      await env.QUEUE.put(k, "1", { expirationTtl: NOTIFY_EVERY_S });
    } catch (err) {
      console.log("offline reply failed", String(err));
    }
  }
}

// ---------------------------------------------------------------- replay (cron)

export async function replay(env, now = Date.now(), doFetch = fetch) {
  if (!(await env.QUEUE.get("pending"))) return { skipped: "nothing pending" };
  // Cron and health-triggered runs can overlap; a short lock keeps events from going twice.
  if (await env.QUEUE.get("replaying")) return { skipped: "replay already running" };
  await env.QUEUE.put("replaying", "1", { expirationTtl: 60 });
  try {
    return await replayBatch(env, now, doFetch);
  } finally {
    await env.QUEUE.delete("replaying");
  }
}

async function replayBatch(env, now, doFetch) {

  const origin = env.ORIGIN_URL.replace(/\/$/, "");
  let health;
  try {
    health = await doFetch(origin + "/health", { headers: { [REPLAY_HEADER]: "1" } });
  } catch {
    return { skipped: "origin unreachable" };
  }
  if (health.status !== 200) return { skipped: `origin health ${health.status}` };

  const list = await env.QUEUE.list({ prefix: "q:", limit: REPLAY_PER_RUN });
  let sent = 0, dropped = 0, failed = 0;
  for (const k of list.keys) {
    const ts = Number(k.name.split(":")[1]);
    if (!ts || now - ts > MAX_AGE_MS) {
      await env.QUEUE.delete(k.name);
      dropped++;
      continue;
    }
    const body = await env.QUEUE.get(k.name, "arrayBuffer");
    if (body === null) continue;
    const headers = { "content-type": "application/json", [REPLAY_HEADER]: "1" };
    if (k.metadata?.sig) headers["x-hub-signature-256"] = k.metadata.sig;
    if (k.metadata?.sig1) headers["x-hub-signature"] = k.metadata.sig1;
    let res;
    try {
      res = await doFetch(origin + "/webhook", { method: "POST", headers, body });
    } catch {
      return { sent, dropped, failed, stopped: "origin unreachable" };
    }
    if (ORIGIN_DOWN.has(res.status) || res.status === 503) {
      return { sent, dropped, failed, stopped: `origin ${res.status}` };
    }
    // Any other answer means the origin took it; an app error is not retried forever.
    if (res.ok) sent++;
    else failed++;
    await env.QUEUE.delete(k.name);
  }
  if (list.list_complete) await env.QUEUE.delete("pending");
  const result = { sent, dropped, failed, more: !list.list_complete };
  console.log("replay", JSON.stringify(result));
  return result;
}

// ---------------------------------------------------------------- helpers

function preview(url) {
  const off = url.searchParams.has("off");
  return new Response(null, {
    status: 302,
    headers: {
      location: "/panel/",
      "cache-control": "no-store",
      "set-cookie": off
        ? "woccon_copy=; Path=/; Max-Age=0; Secure; SameSite=Lax"
        : `${PREVIEW_COOKIE}; Path=/; Max-Age=3600; Secure; SameSite=Lax`,
    },
  });
}

async function status(env) {
  const list = await env.QUEUE.list({ prefix: "q:", limit: 1000 });
  const oldest = list.keys[0] ? Number(list.keys[0].name.split(":")[1]) : null;
  return json(200, {
    waiting: list.keys.length,
    more: !list.list_complete,
    oldest: oldest ? new Date(oldest).toISOString() : null,
    offlineReply: Boolean(env.PAGE_ACCESS_TOKEN),
    offlineBot: botEnabled(env),
    // The offline copy: when it was exported, and the nightly comparison with the real API.
    ...(await copyStatus(env)),
    verify: Boolean(env.VERIFY_TOKEN),
  });
}

async function copyStatus(env) {
  if (!env.DB) return { builtAt: null, check: null };
  try {
    const { results } = await env.DB.prepare("SELECT k, json FROM fixed WHERE k IN ('_built', '_check')").all();
    const get = (k) => {
      const r = results.find((x) => x.k === k);
      return r ? JSON.parse(r.json) : null;
    };
    return { builtAt: get("_built")?.builtAt ?? null, check: get("_check") };
  } catch {
    return { builtAt: null, check: null };
  }
}

function verify(url, env) {
  const q = url.searchParams;
  const expected = (env.VERIFY_TOKEN || "").trim();
  if (q.get("hub.mode") === "subscribe" && expected && (q.get("hub.verify_token") || "").trim() === expected) {
    return new Response(q.get("hub.challenge") || "", { status: 200, headers: failoverHeaders("text/plain") });
  }
  return new Response("Verification failed", { status: 403, headers: failoverHeaders("text/plain") });
}

function json(code, obj) {
  return new Response(JSON.stringify(obj), { status: code, headers: failoverHeaders("application/json") });
}

function failoverHeaders(type) {
  return {
    "content-type": `${type}; charset=utf-8`,
    "cache-control": "no-store",
    "x-failover": "offline",
  };
}

function offlinePage() {
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Woccon is offline</title>
<style>body{font-family:system-ui,-apple-system,sans-serif;margin:0;min-height:100vh;display:grid;place-items:center;background:#f6f4ef;color:#222}
main{max-width:32rem;padding:2rem}h1{font-size:1.4rem;margin:0 0 .75rem}p{line-height:1.5;margin:.5rem 0}</style></head>
<body><main><h1>Woccon is offline for a little while</h1>
<p>The server that runs Woccon can't be reached right now. Messages sent on Messenger are saved and will be answered when it's back.</p>
<p>The control panel will be available again once the server returns.</p></main></body></html>`;
  return new Response(html, { status: 503, headers: { ...failoverHeaders("text/html"), "retry-after": "300" } });
}
