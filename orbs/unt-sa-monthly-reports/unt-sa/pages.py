"""usage: python3 -I pages.py ARK [ARK...] -> per canvas: ark, seq, label, flag, first OCR words (portal OCR via fetch.py)"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch
def canvases(ark):
    p, b = fetch.get(f'https://texashistory.unt.edu/ark:/67531/{ark}/manifest/')
    return json.loads(b)['sequences'][0]['canvases']
def ocr(ark, seq):
    p, b = fetch.get(f'https://texashistory.unt.edu/ark:/67531/{ark}/m1/{seq}/annotations/ocr/')
    if not p: return ''
    d = json.loads(b); ws = []
    for r in d['resources']:
        x, y, w, h = map(int, r['on'].split('xywh=')[1].split(','))
        ws.append((y // 10, x, r['resource']['chars']))
    return ' '.join(c for _, _, c in sorted(ws))
if __name__ == '__main__':
    for ark in sys.argv[1:]:
        for i, c in enumerate(canvases(ark), 1):
            t = ocr(ark, i).upper()
            flag = 'OVER' if ('AND OVER' in t or '100,000' in t or '100.000' in t) else ''
            print(ark, i, c['label'], flag, t[:150], sep='\t', flush=True)
