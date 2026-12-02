#!/bin/bash
# usage: hgo_check.sh "<search text>"  -> opens first Real property detail and lists section headings
q="$1"
agent-browser open "https://hgo.harrisgovern.com/bexar/property/search" >/dev/null; sleep 5
ref=$(agent-browser snapshot -i | grep -oE 'textbox "Enter address[^[]*\[ref=e[0-9]+' | grep -oE 'e[0-9]+$')
agent-browser fill "@$ref" "$q" >/dev/null; agent-browser press Enter >/dev/null; sleep 9
idx=$(agent-browser eval "(()=>{const cards=document.body.innerText.split('PROPERTY ID').slice(1);return cards.findIndex(c=>c.includes('R (Real)')&&/\\\$[1-9]/.test(c))})()")
agent-browser eval "(()=>{const b=Array.from(document.querySelectorAll('button')).filter(b=>(b.title||b.getAttribute('aria-label')||'').includes('View Details'));b[$idx].click();return 1})()" >/dev/null
sleep 8
agent-browser get url
agent-browser eval "document.body.innerText" | sed 's/\\n/\n/g' > /tmp/p.txt
grep -A1 -E '^PROPERTY ADDRESS|^Property Use Code' /tmp/p.txt | tr '\n' ' '; echo
echo "Sections: $(sed -n '/^JUMP TO SECTION/,/^Property ID/p' /tmp/p.txt | grep -vE '^[0-9]{4}$|YEAR|JUMP' | tr '\n' ',')"
echo "permit mentions: $(grep -ci permit /tmp/p.txt)"
