#!/bin/bash
# usage: portal_query.sh <label> <streetnum> <predir> <streetname> [daterefField daterange]
# Opens a fresh portal page, fills address fields by typing (Blazor binds on change), searches, dumps grid rows.
OUT=/home/user/workspace/.amp/in/artifacts/t3b/lookups
mkdir -p $OUT
L=$1; SN=$2; PD=$3; ST=$4; DF=$5; DR=$6
agent-browser open https://legacypermitdataportal.sanantonio.gov/ >/dev/null
sleep 4
agent-browser snapshot -i > /tmp/snap.txt
ref(){ grep -m1 "$1" /tmp/snap.txt | grep -o 'ref=e[0-9]*' | cut -d= -f2; }
SNR=$(ref 'textbox "Street #"'); PDR=$(ref 'textbox "Pre Dir"'); STR=$(ref 'textbox "Street Name"'); BTN=$(ref 'button "Search"')
[ -n "$SN" ] && { agent-browser click @$SNR >/dev/null; agent-browser type @$SNR "$SN" >/dev/null; agent-browser press Tab >/dev/null; }
[ -n "$PD" ] && { agent-browser click @$PDR >/dev/null; agent-browser type @$PDR "$PD" >/dev/null; agent-browser press Tab >/dev/null; }
[ -n "$ST" ] && { agent-browser click @$STR >/dev/null; agent-browser type @$STR "$ST" >/dev/null; agent-browser press Tab >/dev/null; }
if [ -n "$DF" ]; then R=$(ref "combobox \"$DF\""); agent-browser click @$R >/dev/null; agent-browser type @$R "$DR" >/dev/null; agent-browser press Enter >/dev/null; agent-browser press Tab >/dev/null; fi
sleep 1
agent-browser click @$BTN >/dev/null
for i in $(seq 1 30); do
  sleep 2
  S=$(agent-browser eval "(()=>{const b=[...document.querySelectorAll('button')].find(x=>/Processing/.test(x.innerText));const err=document.querySelector('#blazor-error-ui');const g=document.querySelector('.e-gridcontent');return (b?'busy':'idle')+'|'+(err&&getComputedStyle(err).display!='none'?'ERR':'ok')+'|'+(g?'grid':'nogrid')})()")
  case "$S" in *idle*grid*|*ERR*) break;; esac
done
agent-browser screenshot --full $OUT/$L.png >/dev/null
agent-browser eval "(()=>{const g=document.querySelector('.e-gridcontent');const p=[...document.querySelectorAll('div')].find(d=>/items\)/.test(d.innerText)&&d.innerText.length<200);return JSON.stringify({state:'$S'.replace(/\"/g,''),pager:p?p.innerText.replace(/\s+/g,' '):null,rows:g?g.innerText:null})})()" > $OUT/$L.json
cat $OUT/$L.json | head -c 1500; echo
