# usage: lyr.sh <FeatureServer url> -> per layer: name, count, fields, one sample row
u=$1
curl -s --max-time 30 "$u?f=json" | python3 -I -c "import json,sys; d=json.load(sys.stdin); print('\n'.join(str(l['id'])+' '+l['name'] for l in d.get('layers',[])+d.get('tables',[])))" | while read id name; do
 sleep 1; n=$(curl -s --max-time 30 "$u/$id/query?where=1%3D1&returnCountOnly=true&f=json"); sleep 1
 echo "## $name [$id] $n"
 curl -s --max-time 30 "$u/$id/query?where=1%3D1&outFields=*&resultRecordCount=2&returnGeometry=false&f=json" | python3 -I -c "import json,sys; d=json.load(sys.stdin); print([f['name'] for f in d.get('fields',[])]); [print(x['attributes']) for x in d.get('features',[])]" | cut -c1-900
done
