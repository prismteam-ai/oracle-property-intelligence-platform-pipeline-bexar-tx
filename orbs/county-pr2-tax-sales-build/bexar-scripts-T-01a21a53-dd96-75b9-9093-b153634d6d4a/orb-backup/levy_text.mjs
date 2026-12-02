// levy_text of a Tax Office levy page, by the exact strip + slice of taxOfficeCodes() in bcad-transform/data_extractor.js
// (copied from it; check_levy.py asserts the copy is still verbatim). Reads JSON lines {id, html} on stdin, writes
// {id, levy_text} lines.
import { createInterface } from 'node:readline';

function levyText(page) {
  let t = page.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>/gi, "");
  t = t.replace(/<[^>]+>/g, "|").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").replace(/\s+/g, " ").replace(/\|[\s|]*\|/g, "|");
  const a = t.search(/\|\s*Year\s*\|\s*Market Value\s*\|/);
  const b = t.search(/\|\s*Roll Year\s*\|/);
  return t.slice(a < 0 ? 0 : a, b < 0 ? undefined : b);
}
for await (const line of createInterface({ input: process.stdin })) {
  if (!line) continue;
  const { id, html } = JSON.parse(line);
  process.stdout.write(JSON.stringify({ id, levy_text: levyText(html) }) + '\n');
}
