import { s3Client } from '/home/user/src/atlas/scripts/s3.mjs';
import { fakeS3 } from '/home/user/src/atlas/tests/helpers.mjs';
import { writeFileSync } from 'node:fs';
const s3 = await fakeS3({ respond: ({ op }) => (op === 'CompleteMultipartUpload' ? { reset: true, after: true } : undefined) });
writeFileSync('/tmp/cutprobe.bin', Buffer.alloc(250, 1));
const c = s3Client({ endpoint: s3.url, accessKey: 'AK', secretKey: 'SK', sleep: async () => {}, log: console.log });
try { await c.uploadFile('b', 'k', '/tmp/cutprobe.bin', { partBytes: 100 }); } catch (e) { console.log('ERR', e.name, e.code, JSON.stringify(e.message)); }
await s3.close();
