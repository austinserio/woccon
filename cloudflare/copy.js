// Offline copy of WocconWaker's public pages (Rules, Dictionary, Comparative, Listen audio).
//
// Served by failover-worker.js when UIC can't be reached. The panel itself is the same build
// the app serves (static assets). Its public API calls are answered from D1, which holds the
// exact JSON the real API returns, exported nightly by scripts/export_public_copy.py with the
// app's own serializers. Sort orders come from Postgres as ranks, so nothing is re-sorted or
// re-formatted here: this file only filters and pages, the way the Python routes do.

const COPY_HEADERS = { "x-failover": "copy", "cache-control": "no-store" };
const OFFLINE_DETAIL =
  "Woccon's server is offline. You're viewing a saved copy, so signing in and editing are unavailable until it's back.";

export async function serveCopy(request, env, url) {
  const path = url.pathname;
  if (request.method !== "GET" && request.method !== "HEAD") {
    return jsonText(503, JSON.stringify({ detail: OFFLINE_DETAIL }));
  }
  if (path === "/") return redirect("/panel/");
  if (path === "/panel" || path === "/panel/") return panelIndex(env, url);
  if (path.startsWith("/panel/")) return panelFile(env, url);
  if (path.startsWith("/api/")) {
    try {
      return await api(request, env, url);
    } catch (err) {
      console.log("copy api error", path, String(err && err.stack || err));
      return jsonText(503, JSON.stringify({ detail: OFFLINE_DETAIL }));
    }
  }
  return null; // not part of the copy
}

// ---------------------------------------------------------------- panel

async function panelIndex(env, url) {
  const res = await env.ASSETS.fetch(new URL("/panel/index.html", url));
  if (!res.ok) return res;
  const built = await fixed(env, "_built");
  const when = built?.builtAt ? formatDate(built.builtAt) : "an earlier backup";
  const banner =
    `<div id="woccon-offline-banner" role="status" style="position:fixed;left:0;right:0;bottom:0;z-index:2147483647;` +
    `background:#7c2d12;color:#fff7ed;font:14px/1.4 system-ui,-apple-system,sans-serif;padding:8px 16px;text-align:center">` +
    `Woccon's server is offline. This is a saved copy from ${escapeHtml(when)}. ` +
    `Signing in, editing and lessons will be back when the server is.</div>` +
    // Make room for the banner: the panel's sidebar is sticky and 100vh tall, so without this
    // the banner would cover its bottom (the Sign in link).
    `<style>aside.sticky.h-screen{height:calc(100vh - var(--woccon-banner,40px))}</style>` +
    `<script>(function(){var b=document.getElementById("woccon-offline-banner");function s(){var h=b.offsetHeight;` +
    `document.documentElement.style.setProperty("--woccon-banner",h+"px");document.body.style.paddingBottom=h+"px"}` +
    `s();addEventListener("resize",s)})()</script>`;
  const out = new HTMLRewriter()
    .on("body", {
      element(el) {
        el.append(banner, { html: true });
      },
    })
    .transform(res);
  return withHeaders(out, { ...COPY_HEADERS, "content-type": "text/html; charset=utf-8" });
}

async function panelFile(env, url) {
  const rest = url.pathname.slice("/panel/".length);
  if (rest && !rest.endsWith("/")) {
    const res = await env.ASSETS.fetch(new URL(url.pathname, url));
    if (res.ok) return withHeaders(res, { "x-failover": "copy" });
  }
  return panelIndex(env, url); // SPA routes, same as the app's catch-all
}

// ---------------------------------------------------------------- API

async function api(request, env, url) {
  const p = url.pathname.slice("/api".length);
  const q = url.searchParams;
  let m;

  if (p === "/auth/me") return jsonText(200, "null");
  if (p === "/lexicon/taxonomy") return fixedResponse(env, "lexicon/taxonomy");
  if (p === "/lexicon/stats") return fixedResponse(env, "lexicon/stats");
  if (p === "/rules/taxonomy") return fixedResponse(env, "rules/taxonomy");
  if (p === "/pending/catawba/stats") return fixedResponse(env, "pending/catawba/stats");
  if (p === "/rules/stats") {
    const cat = q.get("category") ?? "grammar";
    const v = await fixedRaw(env, `rules/stats?category=${cat}`);
    return jsonText(200, v ?? JSON.stringify({ total: 0, by_domain: {}, by_pos: {}, by_construction: {} }));
  }
  if (p === "/lexicon/grouped") return lexiconGrouped(env, q);
  if (p === "/lexicon/base") return lexiconBase(env, q);
  if (p === "/lexicon") return lexiconList(env, q);
  if ((m = p.match(/^\/lexicon\/([^/]+)\/variants$/))) return lexiconVariants(env, decodeURIComponent(m[1]));
  if ((m = p.match(/^\/lexicon\/([^/]+)$/))) return lexiconOne(env, decodeURIComponent(m[1]));
  if (p === "/rules/grouped") return rulesGrouped(env, q);
  if (p === "/rules") return rulesList(env, q);
  if (p === "/cognate-sets") return cognateList(env, q);
  if ((m = p.match(/^\/cognate-sets\/([^/]+)$/))) {
    return detail(env, "cognate_sets", decodeURIComponent(m[1]), "Cognate set not found");
  }
  if (p === "/correspondence-rules") return correspondenceList(env, q);
  if ((m = p.match(/^\/correspondence-rules\/([^/]+)$/))) {
    return detail(env, "correspondence_rules", decodeURIComponent(m[1]), "Correspondence rule not found");
  }
  if (p === "/pending/catawba/dictionary") return catawbaDictionary(env, q);
  if (p.startsWith("/pronunciation-audio/")) return audio(request, env, url, p.slice("/pronunciation-audio/".length));

  return jsonText(503, JSON.stringify({ detail: OFFLINE_DETAIL }));
}

// Postgres ILIKE '%x%': the exporter stored lowercased columns, so lowercase the needle and
// use LIKE with backslash as the escape character (Postgres' default for LIKE patterns).
function ilikeNeedle(s) {
  return `%${s.toLowerCase()}%`;
}

function intParam(q, name, dflt, min, max) {
  const raw = q.get(name);
  if (raw === null || raw === "") return dflt;
  if (!/^-?\d+$/.test(raw)) throw new ValidationError(name);
  const n = Number(raw);
  if (n < min || (max != null && n > max)) throw new ValidationError(name);
  return n;
}

function boolParam(q, name, dflt) {
  const raw = q.get(name);
  if (raw === null) return dflt;
  const v = raw.toLowerCase();
  if (["true", "1", "yes", "on", "y", "t"].includes(v)) return true;
  if (["false", "0", "no", "off", "n", "f"].includes(v)) return false;
  throw new ValidationError(name);
}

class ValidationError extends Error {}

function str(q, name) {
  const v = q.get(name);
  return v === null || v === "" ? null : v;
}

// ---- word search, the same as panel_api/services/plain_search.py: marks, length dots, glottal
// stops and spaces don't count unless they are typed. The exporter stored each form's plain
// letters (the *_p columns), so only what was typed is reduced here.

const SAME = { "ᴀ": "a", "ʌ": "a", "ǝ": "ə", "ɔ": "o", "ɛ": "e", "ı": "i", "ɪ": "i", "ʊ": "u", "ŋ": "n", "č": "c", "š": "s" };
const TYPED = { a: "[aə]", e: "[eə]", u: "[uə]", "ə": "[əaeu]" };

export function plain(text) {
  let s = (text || "").toLowerCase().normalize("NFC").replaceAll("tš", "c");
  s = [...s].map((c) => SAME[c] ?? c).join("").normalize("NFD").replace(/[^a-zə]/g, "");
  return s.replace(/tc|ch/g, "c").replaceAll("sh", "s");
}

// Postgres ILIKE '%q%' as a test on a lowercased column: % and _ are wildcards, \ escapes.
function ilikeTest(q) {
  const literal = (c) => c.replace(/[\\^$.*+?()[\]{}|/]/g, "\\$&");
  const chars = [...q.toLowerCase()];
  let re = "";
  for (let i = 0; i < chars.length; i++) {
    if (chars[i] === "\\" && i + 1 < chars.length) re += literal(chars[++i]);
    else re += chars[i] === "%" ? ".*" : chars[i] === "_" ? "." : literal(chars[i]);
  }
  const rx = new RegExp(re, "su");
  return (s) => s != null && rx.test(s);
}

// Every match for q among the rows that pass `pre`, in the app's order: the whole word or meaning,
// then matches as typed, then the ones found without marks. `keep` says whether a row also passes
// `post` (the filters the app adds after searching, which don't affect how the search is read).
async function search(env, table, { q, forms, pre, post, order, extra = [] }) {
  q = q.trim().normalize("NFC");
  const cols = [...forms.flatMap((f) => [`${f}_l`, `${f}_p`]), "english_l", ...extra];
  const { results } = await env.DB.prepare(
    `SELECT id, ${order} AS ord, ${post.where.length ? post.where.join(" AND ") : "1"} AS keep, ${cols.join(", ")} FROM ${table}${whereSql(pre)}`,
  ).bind(...post.args, ...pre.args).all();
  const like = ilikeTest(q);
  const typed = (r) => like(r.english_l) || forms.some((f) => like(r[`${f}_l`]));
  const letters = plain(q);
  let found;
  if (letters.length < 2 || (/[^\x00-\x7f]/.test(q) && results.some(typed))) {
    found = results.filter(typed).map((r) => ({ ...r, tier: 0 }));
  } else {
    const pattern = [...letters].map((c) => TYPED[c] ?? c).join("");
    const part = new RegExp(pattern);
    const whole = new RegExp(`^(?:${pattern})$`);
    const any = (r, rx) => forms.some((f) => r[`${f}_p`] && rx.test(r[`${f}_p`]));
    found = [];
    for (const r of results) {
      const asTyped = typed(r);
      if (!asTyped && !any(r, part)) continue;
      found.push({ ...r, tier: r.english_l === q.toLowerCase() || any(r, whole) ? 0 : asTyped ? 1 : 2 });
    }
  }
  return found.sort((a, b) => a.tier - b.tier || a.ord - b.ord);
}

// The stored rows for these ids, in this order (one bound value, since D1 allows only 100).
async function byIds(env, table, ids, cols) {
  if (!ids.length) return [];
  const { results } = await env.DB.prepare(
    `SELECT id, ${cols} FROM ${table} WHERE id IN (SELECT value FROM json_each(?))`,
  ).bind(JSON.stringify(ids)).all();
  const rows = new Map(results.map((r) => [r.id, r]));
  return ids.map((id) => rows.get(id));
}

function whereSql(w) {
  return w.where.length ? " WHERE " + w.where.join(" AND ") : "";
}

async function searchPage(env, table, found, page, pageSize, more = "") {
  const ids = found.slice((page - 1) * pageSize, page * pageSize).map((r) => r.id);
  const rows = await byIds(env, table, ids, "json AS j");
  return jsonText(
    200,
    `{"items":[${rows.map((r) => r.j).join(",")}],"total":${found.length},${more}"page":${page},"page_size":${pageSize}}`,
  );
}

// The app's lexicon filters: `pre` are the ones it applies before a word search, `post` after.
function lexiconFilters(f) {
  const pre = { where: [], args: [] };
  const { where, args } = { where: [], args: [] };
  if (f.view === "base") pre.where.push("is_base = 1");
  else if (f.view === "unlinked") pre.where.push("(is_base = 0 AND base_entry_id IS NULL)");
  for (const col of ["teaching_unit", "word_class", "lesson_band", "source"]) {
    if (f[col]) {
      where.push(`${col} = ?`);
      args.push(f[col]);
    }
  }
  if (f.pos) {
    where.push("pos_l LIKE ? ESCAPE '\\'");
    args.push(ilikeNeedle(f.pos));
  }
  if (f.dedupe) where.push("(is_base = 1 OR base_entry_id IS NULL)");
  return { pre, post: { where, args } };
}

function both({ pre, post }) {
  const w = { where: [...pre.where, ...post.where], args: [...pre.args, ...post.args] };
  return { sql: whereSql(w), args: w.args };
}

async function lexiconPage(env, f, order, page, pageSize) {
  const filters = lexiconFilters(f);
  if (!f.q?.trim()) return paged(env, "lexicon", both(filters), order, page, pageSize);
  const found = await search(env, "lexicon", { q: f.q, forms: ["woccon"], ...filters, order });
  return searchPage(env, "lexicon", found.filter((r) => r.keep), page, pageSize);
}

async function paged(env, table, where, order, page, pageSize, col = "json", more = "") {
  const total = await env.DB.prepare(`SELECT COUNT(*) AS n FROM ${table}${where.sql}`).bind(...where.args).first("n");
  const { results } = await env.DB.prepare(
    `SELECT ${col} AS j FROM ${table}${where.sql} ORDER BY ${order} LIMIT ? OFFSET ?`,
  ).bind(...where.args, pageSize, (page - 1) * pageSize).all();
  return jsonText(
    200,
    `{"items":[${results.map((r) => r.j).join(",")}],"total":${total},${more}"page":${page},"page_size":${pageSize}}`,
  );
}

async function lexiconList(env, q) {
  try {
    const f = {
      q: str(q, "q"), teaching_unit: str(q, "teaching_unit"), word_class: str(q, "word_class"),
      lesson_band: str(q, "lesson_band"), pos: str(q, "pos"), source: str(q, "source"),
      view: str(q, "view"), dedupe: boolParam(q, "dedupe", true),
    };
    const page = intParam(q, "page", 1, 1);
    const pageSize = intParam(q, "page_size", 50, 1, 200);
    const sort = str(q, "sort");
    let order = f.view === "base" ? "r_base" : "r_default";
    if (sort === "english") order = "r_english";
    else if (sort === "woccon") order = "r_woccon";
    return await lexiconPage(env, f, order, page, pageSize);
  } catch (e) {
    return validation(e);
  }
}

async function lexiconBase(env, q) {
  try {
    const f = { q: str(q, "q"), view: "base", dedupe: false };
    const page = intParam(q, "page", 1, 1);
    const pageSize = intParam(q, "page_size", 200, 1, 500);
    const sort = q.get("sort") ?? "order";
    const order = sort === "woccon" ? "r_woccon" : sort === "english" ? "r_english" : "r_base";
    return await lexiconPage(env, f, order, page, pageSize);
  } catch (e) {
    return validation(e);
  }
}

async function lexiconGrouped(env, q) {
  try {
    const f = {
      q: str(q, "q"), word_class: str(q, "word_class"), lesson_band: str(q, "lesson_band"),
      dedupe: boolParam(q, "dedupe", true),
    };
    const filters = lexiconFilters(f);
    let results;
    if (f.q?.trim()) {
      const found = await search(env, "lexicon", { q: f.q, forms: ["woccon"], ...filters, order: "r_default" });
      results = await byIds(env, "lexicon", found.filter((r) => r.keep).map((r) => r.id), "json AS j, teaching_unit AS u");
    } else {
      const where = both(filters);
      ({ results } = await env.DB.prepare(
        `SELECT json AS j, teaching_unit AS u FROM lexicon${where.sql} ORDER BY r_default`,
      ).bind(...where.args).all());
    }
    const units = (await fixed(env, "_units")) || [];
    return jsonText(200, grouped(results, units, "teaching_unit", "entries"));
  } catch (e) {
    return validation(e);
  }
}

// Same grouping as the Python routes: known groups in taxonomy order, then any others in the
// order they first appear.
function grouped(results, known, keyName, listName) {
  const groups = new Map();
  for (const r of results) {
    const key = r.u || "other";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(r.j);
  }
  const labels = new Map(known.map((k) => [k.id, k.label]));
  const order = [];
  for (const k of known) if (groups.has(k.id)) order.push(k.id);
  for (const k of groups.keys()) if (!order.includes(k)) order.push(k);
  const parts = order.map((k) => {
    const list = groups.get(k);
    const label = labels.get(k) ?? titleCase(k);
    return `{"${keyName}":${JSON.stringify(k)},"label":${JSON.stringify(label)},"count":${list.length},"${listName}":[${list.join(",")}]}`;
  });
  return `[${parts.join(",")}]`;
}

function titleCase(id) {
  // Python's str.title() after replacing underscores.
  return id.replace(/_/g, " ").toLowerCase().replace(/(^|[^a-zA-Z])([a-z])/g, (_, a, b) => a + b.toUpperCase());
}

async function lexiconVariants(env, id) {
  const base = await env.DB.prepare("SELECT is_base FROM lexicon WHERE id = ?").bind(id).first();
  if (!base || !base.is_base) return jsonText(404, JSON.stringify({ detail: "Base entry not found" }));
  const { results } = await env.DB.prepare(
    "SELECT json AS j FROM lexicon WHERE base_entry_id = ? AND is_base = 0 ORDER BY r_woccon",
  ).bind(id).all();
  return jsonText(200, `[${results.map((r) => stripCounts(r.j)).join(",")}]`);
}

async function lexiconOne(env, id) {
  const row = await env.DB.prepare("SELECT json AS j FROM lexicon WHERE id = ?").bind(id).first();
  if (!row) return jsonText(404, JSON.stringify({ detail: "Not found" }));
  return jsonText(200, stripCounts(row.j));
}

// GET /lexicon/{id} and /variants serialize without variant counts.
function stripCounts(j) {
  const o = JSON.parse(j);
  if (o.variant_count == null && o.source_count == null) return j;
  o.variant_count = null;
  o.source_count = null;
  return JSON.stringify(o);
}

function ruleWhere(f) {
  const where = [];
  const args = [];
  for (const col of ["category", "grammar_domain", "pos_tag", "construction_type"]) {
    if (f[col]) {
      where.push(`${col} = ?`);
      args.push(f[col]);
    }
  }
  if (f.q) {
    where.push("(content_l LIKE ? ESCAPE '\\' OR content_normalized_l LIKE ? ESCAPE '\\')");
    args.push(ilikeNeedle(f.q), ilikeNeedle(f.q));
  }
  return { sql: where.length ? " WHERE " + where.join(" AND ") : "", args };
}

async function rulesGrouped(env, q) {
  const f = {
    category: q.get("category") ?? "grammar", pos_tag: str(q, "pos_tag"),
    construction_type: str(q, "construction_type"), q: str(q, "q"),
  };
  const where = ruleWhere(f);
  const { results } = await env.DB.prepare(
    `SELECT json AS j, grammar_domain AS u FROM rules${where.sql} ORDER BY r_default`,
  ).bind(...where.args).all();
  const domains = (await fixed(env, "_domains")) || [];
  return jsonText(200, grouped(results, domains, "grammar_domain", "rules"));
}

async function rulesList(env, q) {
  const f = {
    category: str(q, "category"), grammar_domain: str(q, "grammar_domain"), pos_tag: str(q, "pos_tag"),
    construction_type: str(q, "construction_type"), q: str(q, "q"),
  };
  const where = ruleWhere(f);
  const { results } = await env.DB.prepare(
    `SELECT json AS j FROM rules${where.sql} ORDER BY r_default`,
  ).bind(...where.args).all();
  return jsonText(200, `[${results.map((r) => r.j).join(",")}]`);
}

async function cognateList(env, q) {
  try {
    const where = [];
    const args = [];
    const gloss = str(q, "gloss");
    if (gloss) {
      where.push("gloss_l LIKE ? ESCAPE '\\'");
      args.push(ilikeNeedle(gloss));
    }
    const tier = str(q, "evidence_tier");
    if (tier) {
      where.push("evidence_tier = ?");
      args.push(tier);
    }
    if (q.get("rudes_appendix") !== null) {
      where.push("rudes_appendix = ?");
      args.push(intParam(q, "rudes_appendix", null, -2147483648));
    }
    const page = intParam(q, "page", 1, 1);
    const pageSize = intParam(q, "page_size", 50, 1, 200);
    const w = { sql: where.length ? " WHERE " + where.join(" AND ") : "", args };
    return await paged(env, "cognate_sets", w, "r_default", page, pageSize, "json_list");
  } catch (e) {
    return validation(e);
  }
}

async function correspondenceList(env, q) {
  try {
    const where = [];
    const args = [];
    for (const col of ["rule_kind", "correspondence_status", "environment"]) {
      const v = str(q, col);
      if (v) {
        where.push(`${col} = ?`);
        args.push(v);
      }
    }
    const page = intParam(q, "page", 1, 1);
    const pageSize = intParam(q, "page_size", 50, 1, 200);
    const w = { sql: where.length ? " WHERE " + where.join(" AND ") : "", args };
    return await paged(env, "correspondence_rules", w, "r_default", page, pageSize, "json_list");
  } catch (e) {
    return validation(e);
  }
}

async function detail(env, table, id, notFound) {
  const row = await env.DB.prepare(`SELECT json_detail AS j FROM ${table} WHERE id = ?`).bind(id).first();
  if (!row) return jsonText(404, JSON.stringify({ detail: notFound }));
  return jsonText(200, row.j);
}

const SARAW = "COALESCE(dialect, '') IN ('saraw', 'saraw_speaker')";
const DIALECTS = {
  catawba: `NOT (${SARAW})`, saraw: SARAW, saraw_marked: "COALESCE(dialect, '') = 'saraw'",
  saraw_speaker: "COALESCE(dialect, '') = 'saraw_speaker'",
};

async function catawbaDictionary(env, q) {
  try {
    // Same rule as the app. Nobody is signed in here, and the copy holds approved words only.
    if ((q.get("status") ?? "approved") !== "approved") {
      return jsonText(401, JSON.stringify({ detail: "Sign in to see words that are not approved yet" }));
    }
    const pre = { where: ["status = 'approved'"], args: [] };
    const doc = str(q, "document_id");
    if (doc) {
      pre.where.push("source_document_id = ?");
      pre.args.push(doc);
    }
    const dialect = q.get("dialect");
    if (dialect !== null && !Object.hasOwn(DIALECTS, dialect)) throw new ValidationError("dialect");
    const post = { where: dialect ? [DIALECTS[dialect]] : [], args: [] };
    const page = intParam(q, "page", 1, 1);
    const pageSize = intParam(q, "page_size", 100, 1, 500);
    const order = (q.get("sort") ?? "catawba") === "english" ? "r_english" : "r_catawba";
    // How many the same search finds in the other dialect's tab.
    const other = dialect === "catawba" ? SARAW : `NOT (${SARAW})`;
    const needle = q.get("q") || "";
    if (needle.trim()) {
      const found = await search(env, "catawba", {
        q: needle, forms: ["catawba", "woccon_cited"], pre, post, order, extra: [`${other} AS other`],
      });
      const elsewhere = dialect ? found.filter((r) => r.other).length : 0;
      return await searchPage(env, "catawba", found.filter((r) => r.keep), page, pageSize, `"elsewhere":${elsewhere},`);
    }
    const elsewhere = dialect
      ? await env.DB.prepare(`SELECT COUNT(*) AS n FROM catawba${whereSql(pre)} AND ${other}`).bind(...pre.args).first("n")
      : 0;
    return await paged(env, "catawba", both({ pre, post }), order, page, pageSize, "json", `"elsewhere":${elsewhere},`);
  } catch (e) {
    return validation(e);
  }
}

async function audio(request, env, url, rest) {
  const map = (await fixed(env, "_audio")) || { by_name: {}, by_hash: {} };
  let asset = null;
  let m;
  if ((m = rest.match(/^h\/([^/]+)\.mp3$/)) || (m = rest.match(/^clip\/([^/]+)$/))) {
    if (/^[0-9a-f]{40}$/.test(m[1])) asset = map.by_hash[m[1]] || null;
  } else if (!rest.includes("/")) {
    let name;
    try {
      name = decodeURIComponent(rest);
    } catch {
      name = rest;
    }
    if (!name.endsWith(".mp3") || name.includes("/") || name.includes("..")) {
      return jsonText(400, JSON.stringify({ detail: "Invalid filename" }));
    }
    asset = map.by_name[name] || null;
  }
  if (!asset) return jsonText(404, JSON.stringify({ detail: "Audio clip not found" }));
  const res = await env.ASSETS.fetch(new URL(`/_copy/audio/${asset}`, url));
  if (!res.ok) return jsonText(404, JSON.stringify({ detail: "Audio clip not found" }));
  const headers = {
    "content-type": "audio/mpeg",
    "cache-control": "public, max-age=86400",
    "accept-ranges": "bytes",
    "x-failover": "copy",
  };
  // Clips are small; buffering gives HEAD a Content-Length like the app's (Messenger probes it).
  const bytes = await res.arrayBuffer();
  headers["content-length"] = String(bytes.byteLength);
  return new Response(request.method === "HEAD" ? null : bytes, { status: 200, headers });
}

// ---------------------------------------------------------------- helpers

async function fixedRaw(env, k) {
  const row = await env.DB.prepare("SELECT json FROM fixed WHERE k = ?").bind(k).first();
  return row ? row.json : null;
}

async function fixed(env, k) {
  const raw = await fixedRaw(env, k);
  return raw ? JSON.parse(raw) : null;
}

async function fixedResponse(env, k) {
  const raw = await fixedRaw(env, k);
  return raw ? jsonText(200, raw) : jsonText(503, JSON.stringify({ detail: OFFLINE_DETAIL }));
}

function validation(e) {
  if (e instanceof ValidationError) {
    return jsonText(422, JSON.stringify({ detail: [{ loc: ["query", e.message], msg: "Invalid value" }] }));
  }
  throw e;
}

function jsonText(status, body) {
  return new Response(body, { status, headers: { ...COPY_HEADERS, "content-type": "application/json" } });
}

function redirect(location) {
  return new Response(null, { status: 302, headers: { ...COPY_HEADERS, location } });
}

function withHeaders(res, extra) {
  const h = new Headers(res.headers);
  for (const [k, v] of Object.entries(extra)) h.set(k, v);
  return new Response(res.body, { status: res.status, headers: h });
}

function formatDate(iso) {
  const d = new Date(iso);
  return d.toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short", timeZone: "America/New_York" }) + " ET";
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
