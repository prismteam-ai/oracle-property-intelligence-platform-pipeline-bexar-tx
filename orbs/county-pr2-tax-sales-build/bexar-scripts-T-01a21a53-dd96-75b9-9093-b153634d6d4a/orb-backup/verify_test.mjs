// Run Atlas's CI gate (verifyGroup) on one group: node verify_test.mjs <cid> <schema> <tables>
import { verifyGroup } from '/home/user/atlas/scripts/verify-roots.mjs';
const [cid, schema, tables] = process.argv.slice(2);
await verifyGroup({ cid, schema, tables });
console.log('VERIFY OK');
