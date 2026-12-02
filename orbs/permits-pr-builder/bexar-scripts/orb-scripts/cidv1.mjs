// usage: node cidv1.mjs <cid>...  -> CIDv1 base32 of each (atlas node_modules multiformats)
const { CID } = await import(process.env.ATLAS + '/node_modules/multiformats/dist/src/cid.js');
for (const c of process.argv.slice(2)) console.log(c, CID.parse(c).toV1().toString());
