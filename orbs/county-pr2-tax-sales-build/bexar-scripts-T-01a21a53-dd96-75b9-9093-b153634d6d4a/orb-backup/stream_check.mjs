// Stream the county car file from the public gateway as verify-roots.mjs does (fetch + Readable.fromWeb), into
// sha256 and per-S3-part md5s; nothing written to disk. usage: node stream_check.mjs <url> <expected.json>
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { Readable, Writable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
const [url, expPath] = process.argv.slice(2);
const exp = JSON.parse(readFileSync(expPath, 'utf8'));
const total = exp.parts.reduce((s, p) => s + p.size, 0);
const sha = createHash('sha256');
let got = 0, pi = 0, left = exp.parts[0].size, md5 = createHash('md5'), bad = [], md5s = [];
const t0 = Date.now();
let last = t0;
const sink = new Writable({
  write(chunk, _e, cb) {
    sha.update(chunk); got += chunk.length;
    let off = 0;
    while (off < chunk.length && pi < exp.parts.length) {
      const n = Math.min(left, chunk.length - off);
      md5.update(chunk.subarray(off, off + n)); off += n; left -= n;
      if (!left) {
        const m = md5.digest('hex'); md5s.push(m);
        if (m !== exp.parts[pi].md5) bad.push(exp.parts[pi].n);
        pi++; if (pi < exp.parts.length) { left = exp.parts[pi].size; md5 = createHash('md5'); }
      }
    }
    if (Date.now() - last > 60000) { last = Date.now(); console.error(JSON.stringify({ t: Math.round((last - t0) / 1000), bytes: got })); }
    cb();
  },
});
let res, out = { node: process.version, url };
try {
  res = await fetch(url);
  out.status = res.status; out.content_length = Number(res.headers.get('content-length'));
  await pipeline(Readable.fromWeb(res.body), sink);
  out.completed = true;
} catch (e) {
  out.completed = false;
  out.error = { name: e.name, message: e.message, cause: e.cause ? { name: e.cause.name, code: e.cause.code, message: e.cause.message } : undefined };
}
out.bytes = got; out.expected_bytes = total; out.elapsed_s = (Date.now() - t0) / 1000;
out.mb_per_s = Math.round(got / 1e6 / out.elapsed_s);
out.sha256 = got === total ? sha.digest('hex') : null;
out.parts_checked = md5s.length; out.parts_mismatched = bad;
if (got === total) out.etag_match = createHash('md5').update(Buffer.concat(md5s.map((m) => Buffer.from(m, 'hex')))).digest('hex') + '-185' === exp.etag;
console.log(JSON.stringify(out));
