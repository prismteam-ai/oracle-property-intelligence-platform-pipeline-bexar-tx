const A = process.env.ATLAS + '/node_modules';
const { CID } = await import(A + '/multiformats/dist/src/cid.js');
const { sha256 } = await import(A + '/multiformats/dist/src/hashes/sha2.js');
const dagJson = await import(A + '/@ipld/dag-json/src/index.js');
for (const c of process.argv.slice(2)) {
  for (const gw of ['https://ipfs.filebase.io', 'https://ipfs.io']) {
    try {
      const r = await fetch(`${gw}/ipfs/${c}?format=raw`, { headers: { accept: 'application/vnd.ipld.raw' }, signal: AbortSignal.timeout(120000) });
      const b = new Uint8Array(await r.arrayBuffer()); const d = await sha256.digest(b);
      const ok = Buffer.compare(Buffer.from(d.digest), Buffer.from(CID.parse(c).multihash.digest)) === 0;
      const n = ok ? dagJson.decode(b) : {};
      console.log(gw, c, r.status, ok ? 'hash ok' : 'HASH MISMATCH', n.label, n.shards ? `${n.shards.length} shards` : '', n.county_root ? `county_root ${n.county_root}` : '', n.tables ? `${Object.keys(n.tables).length} tables` : '');
    } catch (e) { console.log(gw, c, 'ERR', e.message); }
  }
}
