import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../failover-worker.js";
import { messageParts, webhookMessages, words, stem, OFFLINE_LESSON_TEXT, foundryChat } from "../bot.js";

// A tiny bot.json in the exporter's shape.
function fixture() {
  const lexicon = [
    { woccon: "Tauh-he", english: "dog", pronunciation: "tah-oo-hay", source: [0, "the community's English-Woccon list"], guide: "tah-oo-hay", is_base_entry: true },
    { woccon: "roosome", english: "acorns", pronunciation: "rue-sa-may", source: [3, "Lawson 1709"], guide: "rue-sa-may", is_base_entry: false },
  ];
  const chunks = [
    "Classification: Woccon language family is Eastern Siouan",
    "[Community] Woccon: Tauh-he | English: dog | POS: noun",
    "Woccon: roosome | English: acorns | POS: noun",
  ];
  const index = {};
  const stemIndex = {};
  chunks.forEach((c, i) => {
    for (const w of new Set(words(c))) {
      (index[w] ||= []).push(i);
      const s = stem(w);
      if (!(stemIndex[s] ||= []).includes(i)) stemIndex[s].push(i);
    }
  });
  const gloss = (t) => [...new Set(words(t).map(stem))].sort();
  return {
    bot: {
      lexicon, chunks, index, stem_index: stemIndex,
      documented: ["tauh-he", "roosome"],
      idf: Object.fromEntries(Object.keys(index).map((w) => [w, Math.log(1 + chunks.length / index[w].length)])),
      chunk_gloss: [null, ["dog"], ["acorn"]],
      lex_gloss: [[gloss("dog"), gloss("dog")], [gloss("acorns"), gloss("acorns")]],
      prompts: { docs: "SYSTEM\n\u0000DOCS\u0000\nEND", nodocs: "NODOCS", general: "GENERAL", placeholder: "\u0000DOCS\u0000" },
      params: { documented: { temperature: 0.2, num_predict: 1200, stop: ["User:"] }, general: { temperature: 0.6, num_predict: 800, stop: ["User:"] } },
      validator: { diacritic_invalid: true, diacritic_response: "D", phonology_response: "P" },
    },
    pron: {
      pq: [0, 0],
      pron: [
        { woccon: "Tauh-he", english: "dog", pronunciation: "tah-oo-hay", display_guide: "tah-oo-hay", has_audio: true,
          audio_url: "https://woccon.example/api/pronunciation-audio/h/" + "a".repeat(40) + ".mp3", variants: [] },
        null,
      ],
    },
  };
}

function memKV() {
  const m = new Map();
  return {
    m,
    async get(k, type) {
      const e = m.get(k);
      if (!e) return null;
      if (type === "json") return JSON.parse(e.v);
      return typeof e.v === "string" ? e.v : new TextDecoder().decode(e.v);
    },
    async put(k, v, opts = {}) { m.set(k, { v, metadata: opts.metadata }); },
    async delete(k) { m.delete(k); },
    async list({ prefix, limit }) {
      const keys = [...m.keys()].filter((k) => k.startsWith(prefix)).sort();
      return { keys: keys.slice(0, limit).map((name) => ({ name, metadata: m.get(name).metadata })), list_complete: keys.length <= limit };
    },
  };
}

function setup({ foundry = async () => ({ status: 200, body: { choices: [{ message: { content: "The word for dog is Tauh-he." } }] } }) } = {}) {
  const { bot, pron } = fixture();
  const graphCalls = [];
  const foundryCalls = [];
  const env = {
    QUEUE: memKV(),
    ORIGIN_URL: "https://woccon.example",
    PAGE_ACCESS_TOKEN: "page-token",
    FOUNDRY_API_KEY: "test-key",
    FOUNDRY_ENDPOINT: "https://res.services.ai.azure.com",
    FOUNDRY_DEPLOYMENT: "Llama-4-Scout-17B-16E-Instruct",
    ASSETS: {
      fetch: async (u) => {
        const p = new URL(u).pathname;
        if (p === "/_copy/bot.json") return Response.json(bot);
        if (p === "/_copy/bot-pron.json") return Response.json(pron);
        if (p.startsWith("/_copy/audio/")) return new Response(new Uint8Array([1, 2, 3]));
        return new Response("", { status: 404 });
      },
    },
    DB: { prepare: () => ({ first: async () => ({ json: JSON.stringify({ by_hash: { ["a".repeat(40)]: "clip.mp3" } }) }) }) },
  };
  globalThis.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    if (url.startsWith("https://graph.facebook.com/")) {
      if (url.includes("/message_attachments")) {
        graphCalls.push({ upload: true });
        return Response.json({ attachment_id: "att1" });
      }
      graphCalls.push(JSON.parse(init.body));
      return Response.json({ message_id: "m" });
    }
    if (url.includes("azure.com")) {
      foundryCalls.push({ url, headers: init.headers, body: JSON.parse(init.body) });
      const r = await foundry();
      return new Response(JSON.stringify(r.body ?? {}), { status: r.status });
    }
    return new Response("", { status: 530 }); // UIC is down
  };
  return { env, graphCalls, foundryCalls };
}

function webhook(text, extra = {}) {
  return new Request("https://woccon.example/webhook", {
    method: "POST",
    headers: { "content-type": "application/json", "x-hub-signature-256": "sha256=abc" },
    body: JSON.stringify({ object: "page", entry: [{ id: "p", messaging: [{ sender: { id: "u1" }, message: { text, ...extra } }] }] }),
  });
}

async function run(env, req) {
  const waits = [];
  const res = await worker.fetch(req, env, { waitUntil: (p) => waits.push(p) });
  await Promise.all(waits);
  return res;
}

const DOG = "The Woccon word for \u201cdog\u201d is **Tauh-he**, pronounced tah-oo-hay.\nListed in: the community's English-Woccon list.";
const texts = (calls) => calls.filter((c) => c.message && c.message.text).map((c) => c.message.text);

test("a word question is answered from the dictionary without the model", async () => {
  const { env, graphCalls, foundryCalls } = setup();
  await run(env, webhook("how do you say dog"));
  assert.equal(foundryCalls.length, 0);
  assert.deepEqual(texts(graphCalls), [DOG]);
  assert.equal([...env.QUEUE.m.keys()].filter((k) => k.startsWith("q:")).length, 0);
  assert.equal((await env.QUEUE.get("hist:u1", "json")).length, 2);
});

test("an open question goes to the model with what was looked up, and leaves the replay queue", async () => {
  const { env, graphCalls, foundryCalls } = setup();
  const res = await run(env, webhook("what is gender in woccon"));
  assert.equal(res.status, 200);
  assert.equal(foundryCalls.length, 1);
  assert.match(foundryCalls[0].url, /\/models\/chat\/completions\?api-version=2024-05-01-preview$/);
  assert.equal(foundryCalls[0].headers["api-key"], "test-key");
  assert.equal(foundryCalls[0].body.model, "Llama-4-Scout-17B-16E-Instruct");
  assert.equal(foundryCalls[0].body.temperature, 0.6);
  assert.match(foundryCalls[0].body.messages[0].content, /LEXICON LOOKUP: there is NO documented Woccon word for "gender"/);
  assert.deepEqual(graphCalls[0], { recipient: { id: "u1" }, sender_action: "typing_on" });
  assert.deepEqual(texts(graphCalls), ["The word for dog is Tauh-he."]);
  assert.equal([...env.QUEUE.m.keys()].filter((k) => k.startsWith("q:")).length, 0);
  assert.equal((await env.QUEUE.get("hist:u1", "json")).length, 2);
});

test("a question Azure never starts to answer is asked again, and a streamed answer is put together", async () => {
  const { env } = setup();
  env.FOUNDRY_TRY_MS = [60, 60, 1000];
  const piece = (o) => `data: ${JSON.stringify({ choices: [o] })}\n\n`;
  let calls = 0;
  globalThis.fetch = (url, init) => {
    calls += 1;
    if (calls === 1) return new Promise((_, no) => init.signal.addEventListener("abort", () => no(init.signal.reason)));
    if (calls === 2) return Promise.resolve(new Response(piece({ delta: { content: "cut" } })));
    const bytes = new TextEncoder().encode(piece({ delta: { content: "ką́ " } }) + piece({ delta: { content: "yes" } }) + piece({ delta: {}, finish_reason: "stop" }) + "data: [DONE]\n\n");
    return Promise.resolve(new Response(new ReadableStream({ start(c) { c.enqueue(bytes.slice(0, 45)); c.enqueue(bytes.slice(45)); c.close(); } })));
  };
  assert.equal(await foundryChat(env, [], {}), "ką́ yes");
  assert.equal(calls, 3);
});

test("if the model can't be reached, the message stays queued and the sender is told", async () => {
  const { env, graphCalls } = setup({ foundry: async () => ({ status: 500, body: { error: "down" } }) });
  await run(env, webhook("tell me about dogs"));
  assert.equal([...env.QUEUE.m.keys()].filter((k) => k.startsWith("q:")).length, 1);
  assert.match(texts(graphCalls).join("\n"), /offline for a little while/);
});

test("lesson requests get the offline note, without calling the model", async () => {
  const { env, graphCalls, foundryCalls } = setup();
  await run(env, webhook("x", { quick_reply: { payload: "VOCAB_LESSON" } }));
  assert.equal(foundryCalls.length, 0);
  assert.deepEqual(texts(graphCalls), [OFFLINE_LESSON_TEXT]);
});

test("pronunciation questions get the guide and the clip from the copy", async () => {
  const { env, graphCalls, foundryCalls } = setup();
  await run(env, webhook("how do you pronounce dog"));
  assert.equal(foundryCalls.length, 0);
  assert.match(texts(graphCalls)[0], /Tauh-he[\s\S]*Pronunciation: tah-oo-hay[\s\S]*recording you can play/);
  assert.ok(graphCalls.some((c) => c.upload));
  assert.ok(graphCalls.some((c) => c.message?.attachment?.payload?.attachment_id === "att1"));
});

test("a word question gets the recording after the text reply", async () => {
  const { env, graphCalls } = setup();
  await run(env, webhook("how do I say dog"));
  const sendIdx = graphCalls.findIndex((c) => c.message?.text === DOG);
  const audioIdx = graphCalls.findIndex((c) => c.message?.attachment?.payload?.attachment_id === "att1");
  assert.ok(sendIdx >= 0 && audioIdx > sendIdx);
});

test("no recording for a word that isn't documented", async () => {
  const { env, graphCalls } = setup({ foundry: async () => ({ status: 200, body: { choices: [{ message: { content: "unused" } }] } }) });
  await run(env, webhook("how do I say cat"));
  assert.ok(!graphCalls.some((c) => c.upload || c.message?.attachment));
});

test("long replies are split like the app's", () => {
  const long = ("A sentence that goes on. ".repeat(100)).trim();
  const parts = messageParts(long);
  assert.ok(parts.length === 2);
  assert.match(parts[0], /\n\n📄 \(Part 1\/2\)$/);
  assert.match(parts[1], /^📄 \(Part 2\/2\)\n\n/);
});

test("webhook events map to messages like messenger_integration", () => {
  const msgs = webhookMessages({ object: "page", entry: [{ messaging: [
    { sender: { id: 1 }, postback: { payload: "GET_STARTED" } },
    { sender: { id: 2 }, message: { text: "hi", is_echo: true } },
    { sender: { id: 3 }, message: { quick_reply: { payload: "PRON_VARIANTS" }, text: "Other spellings" } },
    { sender: { id: 4 }, delivery: {} },
  ] }] });
  assert.deepEqual(msgs, [
    { user: "1", text: "Hello! I'm interested in learning about Woccon.", source: "postback" },
    { user: "3", text: "variants", source: "quick_reply" },
  ]);
});
