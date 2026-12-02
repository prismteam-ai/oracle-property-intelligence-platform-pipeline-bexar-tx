#!/bin/bash
# Poll Filebase transfer/county2/<folder>/MANIFEST.txt; when present, download all parts,
# verify sha256+size, then unpack (tar folders into $HOME). Writes status to ~/incoming/<folder>.status
S=/home/user/workspace/.amp/in/orb-backup/s3.sh
. ~/.config/bexar/filebase.env
B="s3://$FILEBASE_BUCKET/transfer/county2"
mkdir -p ~/incoming
process() {
  f=$1; d=~/incoming/$f; mkdir -p "$d"
  until $S s3 cp "$B/$f/MANIFEST.txt" "$d/MANIFEST.txt" --only-show-errors 2>/dev/null; do sleep 30; done
  echo "manifest $(date -Is)" > ~/incoming/$f.status
  # download all parts in parallel (8 at a time)
  awk '{print $1}' "$d/MANIFEST.txt" | xargs -P 8 -I{} sh -c '[ -f "'"$d"'/{}" ] && [ "$(stat -c%s "'"$d"'/{}")" = "$(awk -v n={} "\$1==n{print \$3}" "'"$d"'/MANIFEST.txt")" ] || '"$S"' s3 cp "'"$B/$f"'/{}" "'"$d"'/{}" --only-show-errors'
  echo "downloaded $(date -Is)" >> ~/incoming/$f.status
  bad=0
  while read -r name sha size; do
    [ -z "$name" ] && continue
    got_size=$(stat -c%s "$d/$name" 2>/dev/null || echo missing)
    echo "$sha  $d/$name" >> "$d/.sums"
    [ "$got_size" = "$size" ] || { echo "SIZE MISMATCH $name $got_size != $size" >> ~/incoming/$f.status; bad=1; }
  done < "$d/MANIFEST.txt"
  if ! sha256sum -c --quiet "$d/.sums" >> ~/incoming/$f.status 2>&1; then bad=1; fi
  rm -f "$d/.sums"
  if [ $bad = 1 ]; then echo "VERIFY FAILED $(date -Is)" >> ~/incoming/$f.status; return; fi
  echo "verified $(wc -l < "$d/MANIFEST.txt") parts $(date -Is)" >> ~/incoming/$f.status
  if awk '{print $1}' "$d/MANIFEST.txt" | grep -q '\.tar'; then
    if awk '{print $1}' "$d/MANIFEST.txt" | grep -q '\.part[0-9]*$'; then
      awk '{print $1}' "$d/MANIFEST.txt" | sort | sed "s|^|$d/|" | xargs cat | tar -x --no-same-owner --delay-directory-restore -C ~ \
        && echo "extracted $(date -Is)" >> ~/incoming/$f.status || echo "EXTRACT FAILED" >> ~/incoming/$f.status
    else
      for t in $(awk '{print $1}' "$d/MANIFEST.txt" | sort); do tar -x --no-same-owner --delay-directory-restore -C ~ -f "$d/$t" || echo "EXTRACT FAILED $t" >> ~/incoming/$f.status; done
      echo "extracted $(date -Is)" >> ~/incoming/$f.status
    fi
  fi
  echo "DONE $(date -Is)" >> ~/incoming/$f.status
}
process tax-office & process bcad-laptop & process bcad-orb & wait
