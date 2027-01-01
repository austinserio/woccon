/** A stress tick printed right above a length dot: one mark on the page, two characters in the spelling. */
export const STACK = "'·";

/** What to call the small raised marks, which are easy to mix up in print. */
export const RAISED: Record<string, string> = {
  "'": "tick",
  "·": "dot",
  [STACK]: "tick over dot",
  "ʾ": "curl like )",
  "ʿ": "curl like (",
};

/** Letters with their marks attached, so "ą́" counts as one, and so does a tick over a dot. */
export function letters(s: string): string[] {
  const out: string[] = [];
  for (const c of s.normalize("NFD")) {
    if (out.length && (/\p{M}/u.test(c) || out[out.length - 1] + c === STACK)) out[out.length - 1] += c;
    else out.push(c);
  }
  return out.map((c) => c.normalize("NFC"));
}

/** Which letters of `a` line up with the same letter in `b` (longest common subsequence). */
function shared(a: string[], b: string[]): boolean[] {
  const len = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--) len[i][j] = a[i] === b[j] ? len[i + 1][j + 1] + 1 : Math.max(len[i + 1][j], len[i][j + 1]);
  const out = new Array<boolean>(a.length).fill(false);
  for (let i = 0, j = 0; i < a.length && j < b.length; ) {
    if (a[i] === b[j]) {
      out[i++] = true;
      j++;
    } else if (len[i + 1][j] >= len[i][j + 1]) i++;
    else j++;
  }
  return out;
}

/** Older readings type some marks their own way: that difference is about typing, not about what is printed. */
const plain = (s: string) => s.replace(/[’‘]/g, "'").replace(/[”“"]/g, "'ʾ").replace(/\?/g, "ʔ").toLowerCase();

/**
 * One spelling as [letter, in doubt]: the letters some other reading had differently. Where another reading had one more
 * letter, the one before the gap is flagged. A reading that shares less than half is of something else and says nothing.
 */
export function doubtful(form: string, others: string[]): [string, boolean][] {
  const shown = letters(form);
  const a = shown.map(plain);
  const flags = new Array<boolean>(a.length).fill(false);
  for (const other of others) {
    const b = letters(plain(other));
    const inA = shared(a, b);
    const same = inA.filter(Boolean).length;
    if (same * 2 < Math.max(a.length, b.length)) continue;
    const inB = shared(b, a);
    const at = (mask: boolean[]) => mask.flatMap((m, i) => (m ? [i] : []));
    const ends = (mask: boolean[]) => [-1, ...at(mask), mask.length];
    const [ia, ib] = [ends(inA), ends(inB)];
    for (let k = 1; k < ia.length && k < ib.length; k++) {
      const mine = a.slice(ia[k - 1] + 1, ia[k]);
      const theirs = b.slice(ib[k - 1] + 1, ib[k]);
      if (![...mine, ...theirs].some((c) => /[^\s\p{Pd}.,;:!()[\]/]/u.test(c))) continue;
      if (mine.length) for (let i = ia[k - 1] + 1; i < ia[k]; i++) flags[i] = true;
      else flags[Math.max(0, ia[k - 1])] = true;
    }
  }
  return shown.map((c, i) => [c, flags[i] && c.trim() !== ""]);
}

/** Each spelling as [letter, differs], flagging the letters that some other spelling doesn't have there. */
export function differences(options: string[]): [string, boolean][][] {
  const words = options.map((o) => letters(o.replace(/[’‘]/g, "'")));
  return words.map((w, n) => {
    const same = words.filter((_, m) => m !== n).map((x) => shared(w, x));
    return w.map((c, i) => [c, same.some((s) => !s[i])]);
  });
}
