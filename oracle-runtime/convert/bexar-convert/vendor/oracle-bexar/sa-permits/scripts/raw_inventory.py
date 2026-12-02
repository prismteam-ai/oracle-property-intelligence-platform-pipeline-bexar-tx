"""Independent raw-field inventory of an LPDP detail capture (stdlib html.parser).
Emits JSON: [{"tab","kind":"field"|"grid","key","label","value"}] for every non-empty value.
Grids: Syncfusion <id>_header_table (columns) + <id>_content_table (rows); key = grid/column."""
import sys, json, html.parser, re
class P(html.parser.HTMLParser):
    def __init__(s):
        super().__init__(convert_charrefs=True)
        s.tab=None; s.out=[]; s.cur_ta=None; s.buf=''; s.th=''; s.in_th=False
        s.grid=None; s.gkind=None; s.cols={}; s.rows={}; s.row=None; s.cell=None; s.in_style=False
        s.grid_stack=[]
    def handle_starttag(s,t,a):
        a=dict(a)
        if t in('style','script'): s.in_style=True
        if t=='section': s.tab=a.get('data-tab') or a.get('data-capture')
        if t=='th' and not s.grid: s.in_th=True; s.th=''
        if t=='table' and a.get('id','').endswith(('_header_table','_content_table')):
            gid,kind=a['id'].rsplit('_',2)[0],a['id'].rsplit('_',2)[1]
            s.grid_stack.append((gid,kind)); s.grid=gid; s.gkind=kind
            s.cols.setdefault((s.tab,gid),[]); s.rows.setdefault((s.tab,gid),[])
        elif t=='table' and s.grid: s.grid_stack.append(None)
        if s.grid and s.gkind=='header' and t=='th': s.cell=''
        if s.grid and s.gkind=='content' and t=='tr' and 'e-row' in (a.get('class') or '') : s.row=[]
        if s.grid and s.gkind=='content' and t=='td' and s.row is not None: s.cell=''
        if t=='textarea': s.cur_ta=a.get('id') or ''; s.buf=''
        if t=='input' and a.get('id') and a.get('value') and not s.grid:
            s.out.append({'tab':s.tab,'kind':'field','key':a['id'],'label':s.th.strip(),'value':a['value']})
    def handle_endtag(s,t):
        if t in('style','script'): s.in_style=False
        if t=='th' and s.in_th and not s.grid: s.in_th=False
        if t=='textarea' and s.cur_ta is not None:
            if s.buf.strip() and not s.grid: s.out.append({'tab':s.tab,'kind':'field','key':s.cur_ta,'label':s.th.strip(),'value':s.buf.strip()})
            s.cur_ta=None
        if s.grid and s.gkind=='header' and t=='th' and s.cell is not None: s.cols[(s.tab,s.grid)].append(s.cell.strip()); s.cell=None
        if s.grid and s.gkind=='content' and t=='td' and s.cell is not None and s.row is not None: s.row.append(s.cell.strip()); s.cell=None
        if s.grid and s.gkind=='content' and t=='tr' and s.row is not None: s.rows[(s.tab,s.grid)].append(s.row); s.row=None
        if t=='table' and s.grid_stack:
            s.grid_stack.pop()
            live=[g for g in s.grid_stack if g]
            s.grid,s.gkind=(live[-1] if live else (None,None))
    def handle_data(s,d):
        if s.in_style: return
        if s.cur_ta is not None: s.buf+=d
        elif s.cell is not None: s.cell+=d
        elif s.in_th: s.th+=d
def inventory(path):
    p=P(); p.feed(open(path,encoding='utf-8').read())
    out=list(p.out)
    for (tab,gid),rows in p.rows.items():
        cols=p.cols.get((tab,gid),[])
        for i,r in enumerate(rows):
            for j,v in enumerate(r):
                if v and j<len(cols): out.append({'tab':tab,'kind':'grid','key':f'{gid}/{cols[j] or "#"+str(j)}','label':cols[j],'value':v,'row':i})
    return out
if __name__=='__main__':
    print(json.dumps(inventory(sys.argv[1]),indent=0))
