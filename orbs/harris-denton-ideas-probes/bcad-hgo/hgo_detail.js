(async()=>{
 const sleep=ms=>new Promise(s=>setTimeout(s,ms));
 const pick=async q=>{const j=await (await fetch('/bexar/api/property/property-search/property-basic-search-results?searchText='+encodeURIComponent(q)+'&skip=0&take=25')).json();const r=j.find(x=>x.PropertyTypeCodeOnly==='R'&&x.MarketValue>150000&&/^\d/.test(x.SitusAddress));return r&&r.PropertyId};
 const ids=[1193581,1450586,1084787];
 for(const q of ['"CONVERSE"','"SAN ANTONIO, TX 78228"']){ids.push(await pick(q));await sleep(1500);}
 const out=[];
 for(const id of ids){
  const t=await (await fetch('/bexar/api/property/property-details/property-detail-data?PropertyId='+id+'&Year=2026')).text();
  const j=JSON.parse(t);
  const keys=Object.keys(j);
  const addr=JSON.stringify(t.match(/"SitusAddress[^,]*/));
  out.push(id+' '+addr+' bytes='+t.length+' permitHits='+((t.match(/permit/gi)||[]).length)+' keys='+keys.join(','));
  await sleep(1500);
 }
 return out.join('\n');
})()
