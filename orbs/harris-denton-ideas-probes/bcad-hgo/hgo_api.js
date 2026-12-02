(async()=>{
 const out=[];
 const qs=['"VON ORMY"','"HELOTES"','"CONVERSE"','"LEON VALLEY"'];
 for(const q of qs){
  const r=await fetch('/bexar/api/property/property-search/property-basic-search-results?searchText='+encodeURIComponent(q)+'&skip=0&take=25');
  const t=await r.text(); out.push(q+' status '+r.status+' len '+t.length+' '+t.slice(0,300));
  await new Promise(s=>setTimeout(s,1500));
 }
 return out.join('\n');
})()
