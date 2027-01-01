// Serve copy.js from an export on this machine, for scripts/test_public_copy.py:
//   node cloudflare/test/serve-copy.mjs OUT   (OUT from scripts/export_public_copy.py; prints the port)
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { serveCopy } from "../copy.js";

const out = process.argv[2];
const db = new DatabaseSync(":memory:");
db.exec(readFileSync(`${out}/data.sql`, "utf8"));

// The parts of D1 that copy.js uses, with D1's limit of 100 bound values.
const prepare = (sql) => {
  const stmt = db.prepare(sql);
  const bound = (args) => ({
    bind: (...a) => {
      if (a.length > 100) throw new Error("D1 allows 100 bound values");
      return bound(a);
    },
    all: async () => ({ results: stmt.all(...args) }),
    first: async (col) => {
      const row = stmt.get(...args) ?? null;
      return col && row ? row[col] : row;
    },
  });
  return bound([]);
};
const ASSETS = {
  fetch: async (url) => {
    try {
      return new Response(readFileSync(`${out}/assets${new URL(url).pathname}`));
    } catch {
      return new Response(null, { status: 404 });
    }
  },
};

const server = createServer(async (req, res) => {
  const url = new URL(req.url, "http://copy.test");
  const r = (await serveCopy(new Request(url, { method: req.method }), { DB: { prepare }, ASSETS }, url)) ?? new Response(null, { status: 404 });
  res.writeHead(r.status, Object.fromEntries(r.headers));
  res.end(Buffer.from(await r.arrayBuffer()));
});
server.listen(0, "127.0.0.1", () => console.log(server.address().port));
