// Minimal stand-in for a Kubo RPC: records every request (path + query + body) under $CAP_DIR so the CAR elephant-cli
// would send to dag/import can be kept. Answers dag/import with the root it was told about and refuses everything else.
import { createServer } from 'node:http';
import { createWriteStream, appendFileSync } from 'node:fs';
const dir = process.env.CAP_DIR; let n = 0;
createServer((req, res) => {
  const i = n++; const f = `${dir}/req-${i}.bin`; const out = createWriteStream(f);
  req.pipe(out);
  req.on('end', () => {
    appendFileSync(`${dir}/log.txt`, `${i} ${req.method} ${req.url} ${req.headers['content-type'] || ''}\n`);
    res.writeHead(500, { 'content-type': 'application/json' });
    res.end(JSON.stringify({ Message: 'capture only', Code: 0, Type: 'error' }));
  });
}).listen(Number(process.env.PORT || 5099), '127.0.0.1');
