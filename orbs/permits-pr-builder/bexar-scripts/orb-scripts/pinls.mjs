// usage (env from filebase.env): ATLAS=<atlas clone> node pinls.mjs <cid>...  -> recursive pin/ls in FILEBASE_BUCKET per CID
const { rpc } = await import(process.env.ATLAS + '/scripts/filebase.mjs');
for (const cid of process.argv.slice(2)) {
  try {
    const r = await rpc(`pin/ls?arg=${cid}&type=recursive`, { timeoutMs: 120_000 });
    console.log(cid, JSON.stringify(r));
  } catch (e) { console.log(cid, 'ERROR', e.message.slice(0, 200)); }
}
