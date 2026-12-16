"""Page/paragraph level extraction and evidence-linked morphological comparisons."""
import re,hashlib,requests,xml.etree.ElementTree as ET
from functools import lru_cache
from collections import defaultdict
from pathlib import Path
from bio import UA
def tidy(s):return ' '.join(s.split())
def text(e):return tidy(''.join(e.itertext())) if e is not None else ''
def remote(url):
    with requests.get(url,headers={'User-Agent':UA},timeout=(4,14),stream=True) as r:
        r.raise_for_status()
        buf=bytearray()
        for b in r.iter_content(65536):
            buf.extend(b)
            if len(buf)>20000000:raise ValueError('XML over 20 MB')
        return ET.fromstring(buf)

def article(pmc):
    urls=[f'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={pmc[3:]}&retmode=xml',
          f'https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextXML?format=xml']
    for url in urls:
        try:
            root=remote(url)
            if root.find('.//body') is not None:break
        except (requests.RequestException,ET.ParseError):pass
    else:raise ValueError('Full text unavailable. Supply a local text PDF.')
    ids=[text(x) for x in root.iter('article-id') if x.get('pub-id-type') in ('pmcid','pmc','pmcaid')]
    if not any(x in [pmc,pmc[3:]] for x in ids):raise ValueError('PMC identifier mismatch')
    info=dict(title=text(root.find('.//article-title')),doi=next((text(x) for x in root.iter('article-id') if x.get('pub-id-type')=='doi'),None),url=f'https://pmc.ncbi.nlm.nih.gov/articles/{pmc}/')
    rows=[]
    def walk(e,heading):
        if e.tag=='sec':heading=(heading+' / '+text(e.find('title'))).strip(' /')
        if e.tag in ('p','caption','tr','label','list-item'):
            val=' | '.join(text(x) for x in e) if e.tag=='tr' else text(e)
            if val:rows.append((f'P{len(rows)+1}',heading,val))
        else:
            for x in e:walk(x,heading)
    walk(root.find('.//body'),'')
    return info,rows

@lru_cache(5)
def load(source,stamp):
    if source.startswith('PMC') and source[3:].isdigit():return article(source)
    import pymupdf
    rows=[];empty=[]
    with pymupdf.open(source) as doc:
        if not doc.is_pdf or doc.needs_pass:raise ValueError('Provide an unlocked PDF')
        if len(doc)>1500:raise ValueError('Split PDF into <=1500 pages')
        for i,page in enumerate(doc,1):
            blocks=[tidy(b[4]) for b in page.get_text('blocks',sort=True) if b[6]==0 and tidy(b[4])]
            if not blocks:empty.append(i)
            rows.extend((f'p{i}.b{j}','',b) for j,b in enumerate(blocks,1))
        return dict(title=doc.metadata.get('title') or Path(source).name,pages=len(doc),pages_without_text=empty[:60],note='PDF 文件页码从1开始。无文字层的页需 OCR，多栏顺序及图版请对照原页。'),rows

def read(source):
    if re.fullmatch('PMC[0-9]+',source):return load(source,0)
    p=Path(source)
    if not p.is_absolute() or source.startswith(('//',chr(92)*2)) or p.suffix.lower()!='.pdf':raise ValueError('Use PMC number or absolute local PDF path')
    return load(str(p),p.stat().st_mtime_ns)

patterns={'diagnosis':r'diagnos|distinguish|differential|鉴别|鑑別|区别|识别特征','key':r'\bkey (?:to|for)|identification key|检索表|檢索表|\b\d+[ab]?[.)] .{1,180}\.{3}','description':r'descript|morpholog|redescr|形态|描述|形態','type':r'holotype|lectotype|paratype|type material|模式标本|正模|副模','figure':r'\bfigs?\b|\bplate\b|图版|圖版','traits':r'antenna|mandible|pubescence|terg\w+|tibia|elytr|wing|setae|hair|petal|sepal|leaf|leaves|spores?|触角|上颚|背板|鞘翅|翅脉|毛被|花瓣|叶片|孢子'}
def fulltext(source,query='',section='all',offset=0,limit=6):
    meta,rows=read(source);hits=[]
    for loc,h,b in rows:
        tags=[k for k,pat in patterns.items() if re.search(pat,h+' '+b,re.I)]
        if section!='all' and section not in tags:continue
        for i in range(0,len(b),850):
            part=b[i:i+950]
            if query and query.casefold() not in (h+' '+part).casefold():continue
            hits.append(dict(locator=loc,heading=h[:220],tags=tags,position=i,excerpt=part))
    if section!='all':
        hits.sort(key=lambda x: not bool(re.search(patterns[section],x['heading'],re.I)))
    return dict(source=source,metadata=meta,blocks=len(rows),matches=len(hits),passages=hits[offset:offset+limit],
                next_offset=offset+limit if offset+limit<len(hits) else None,note='标签是关键词定位。判断性状前核对上下文及物种归属，P 为 XML 段序号。')

def matrix(records,observed=None,context=''):
    obs={r['character'].strip():r['state'].strip() for r in observed or []}
    cells=defaultdict(lambda:defaultdict(list)); excluded=[];characters=list(obs)
    docs={}
    for i,r in enumerate(records,1):
        n,c,s=(r[k].strip() for k in ('name','character','state'))
        if context and r.get('context','').casefold()!=context.casefold():
            excluded.append([i,'context mismatch or unknown']);continue
        if c not in characters:characters.append(c)
        ev={k:v for k,v in r.items() if k not in ('character','name')}
        ev['verified_quote']=False
        if any(k in r for k in ['source','locator','quote']):
            if not all(k in r for k in ['source','locator','quote']):raise ValueError(f'Row {i}: source, locator and quote required together')
            src=r['source']
            if src not in docs:docs[src]={loc:t for loc,h,t in read(src)[1]}
            if len(tidy(r['quote']))<4 or tidy(r['quote']) not in docs[src].get(r['locator'],''):
                excluded.append([i,'quote not found at locator']);continue
            ev['verified_quote']=True
        cells[n][c].append(ev)
    table=[];discriminating=[]
    for c in characters:
        states={v['state'].strip().casefold() for row in cells.values() for v in row.get(c,[])}
        if len(states)>1 and sum(c in row for row in cells.values())>1:discriminating.append(c)
    for n,row in cells.items():
        status={}
        for c in characters:
            vals={v['state'].strip().casefold() for v in row.get(c,[])}
            if not vals:flag='unknown'
            elif len(vals)>1:flag='variable_or_conflict'
            elif c not in obs:flag='unobserved'
            elif obs[c].casefold() in vals:flag='match'
            else:flag='mismatch'
            status[c]=flag
        table.append(dict(name=n,cells=dict(row),comparison=status,matches=list(status.values()).count('match'),mismatches=list(status.values()).count('mismatch')))
    from review import pairwise
    names=list(dict.fromkeys(r['name'].strip() for r in records))
    pairs=pairwise(cells,obs,context,names[:12])
    return dict(pairwise=pairs,pairwise_truncated=len(names)>12,characters=characters,observed=obs,rows=table,distinguishing=discriminating,excluded=excluded,
                note='按统一性状名和离散状态逐字比较。引文核验仅证明文字存在，不证明归属或解释。未引证状态仅供假设，差异和缺失不能直接定种。pairwise 只比较前12个候选，要求明确相同 context、两方引文通过且状态单一。retain_both 为真时保留双方，为假也需核实鉴别价值。')
