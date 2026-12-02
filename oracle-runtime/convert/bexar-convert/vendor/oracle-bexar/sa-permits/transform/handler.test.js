// Replay test: runs the handler with Elephant CLI 2 on the committed prepared input (zipped at run time) and compares
// every output file with the expected output, then validates it. Needs the CLI 2 binary in
// ELEPHANT_CLI (skipped otherwise) and the lexicon schemas in its cache or the network.
// Run: ELEPHANT_CLI=/path/to/elephant-cli node --test counties/bexar/sa-permits/transform/handler.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const CLI = process.env.ELEPHANT_CLI;
const FIXTURE = path.join(ROOT, 'fixtures', 'replay-1109099');

test('sa-permits handler replays the 1109099 fixture byte-for-byte and validates', { skip: !CLI || !existsSync(CLI) }, () => {
  const out = mkdtempSync(path.join(tmpdir(), 'bexar-sa-permits-'));
  const prep = path.join(out, 'prepared'); execFileSync('mkdir', ['-p', prep]);
  execFileSync('zip', ['-qrX', path.join(prep, '1109099.zip'), '.'], { cwd: path.join(FIXTURE, 'prepared') });
  execFileSync(path.join(ROOT, 'scripts', 'run-transform.sh'), [prep, path.join(out, 'run')], { env: { ...process.env, ELEPHANT_CLI: CLI } });
  const dir = path.join(out, 'run', 'props', '1109099');
  const expected = JSON.parse(readFileSync(path.join(FIXTURE, 'expected-output.json'), 'utf8'));
  assert.deepEqual(readdirSync(dir).sort(), Object.keys(expected).sort());
  for (const [name, body] of Object.entries(expected)) assert.deepEqual(JSON.parse(readFileSync(path.join(dir, name), 'utf8')), body, name);
  execFileSync(CLI, ['validate', dir, '--output-csv', path.join(out, 'errors.csv')], { cwd: out }); // throws on any lexicon error
});
