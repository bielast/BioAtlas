"""Independent zero-shot genus search using normalized BioCLIP image features."""
from collections import Counter,defaultdict
from functools import lru_cache
from pathlib import Path
import hashlib,json
import numpy as np

ROOT=Path(__file__).resolve().parent/'arthropods'


def checked(item):
    path=ROOT/item['file']
    if path.resolve().parent != ROOT.resolve():
        raise ValueError('Invalid index path')
    data=path.read_bytes()
    if len(data)!=item['size'] or hashlib.sha256(data).hexdigest()!=item['sha256']:
        raise ValueError('Damaged index: '+path.name)
    return data


@lru_cache(1)
def catalog():
    manifest=json.loads((ROOT/'manifest.json').read_text('utf8'))
    rows=json.loads(checked(manifest['labels']))
    if len(rows)!=manifest['count']:
        raise ValueError('Invalid genus count')
    groups=defaultdict(list)
    for i,r in enumerate(rows):
        for key in {r['name'],r['class'],r['order'],r['family']}:
            if key:groups[key.casefold()].append(i)
    return rows,groups,manifest


def subset(group=''):
    rows,groups,_=catalog()
    g=group.strip().casefold()
    if g in ('','arthropoda'):return np.arange(len(rows))
    return np.asarray(groups.get(g,()),dtype=np.int32)


@lru_cache(2)
def vectors(model):
    rows,_,manifest=catalog()
    width={'B2':768,'B25':1024}[model]
    a=np.concatenate([np.frombuffer(checked(part),dtype='i1').reshape(-1,width)
                      for part in manifest['models'][model]])
    if len(a)!=len(rows):raise ValueError('Invalid genus index dimensions')
    norm=np.sqrt(np.einsum('ij,ij->i',a,a,dtype='f4'))
    if np.any(norm==0):raise ValueError('Empty genus vector')
    return a,norm


def status(group,refs):
    rows,_,manifest=catalog()
    ids=subset(group)
    pictured={r['name'].split()[0] for r in refs if r.get('rank') in ('genus','species')}
    preserved={r['name'].split()[0] for r in refs if r.get('basis')=='PRESERVED_SPECIMEN'}
    named={}
    for row in refs:
        if row.get('rank')=='species':
            named.setdefault(row['name'].split()[0],set()).add(row['name'])
    counts=Counter()
    for i in ids:
        r=rows[i]
        counts['missing_both']+=int(r['missing'])
        counts['missing_both_without_image']+=int(r['missing'] and r['name'] not in pictured)
        counts['missing_both_multiple_species']+=int(r['missing'] and len(named.get(r['name'],()))>=2)
        counts['pictured']+=int(r['name'] in pictured)
        counts['preserved']+=int(r['name'] in preserved)
        counts['missing_both_pictured']+=int(r['missing'] and r['name'] in pictured)
        counts['missing_both_preserved']+=int(r['missing'] and r['name'] in preserved)
    details={}
    if len(ids)==1:
        r=rows[ids[0]]
        details=dict(taxon=r,source='https://www.gbif.org/species/'+str(r['key']))
    ready=all((ROOT/part['file']).is_file() and (ROOT/part['file']).stat().st_size==part['size']
              for parts in manifest['models'].values() for part in parts)
    return dict(genera=len(ids),models=list(manifest['models']),files_present=ready,**counts,**details)


def score(model,q):
    # Bound transient memory, keep weights on CPU between calls.
    import torch
    a,norm=vectors(model)
    pieces=[]
    for i in range(0,len(a),8192):
        x=torch.from_numpy(a[i:i+8192]).to(device=q.device,dtype=torch.float32)
        pieces.append((x@q.float()).cpu().numpy())
    return np.concatenate(pieces)/norm


def rank(scores,group,refs,limit=10):
    rows,_,_=catalog()
    ids=subset(group)
    if not len(ids):return dict(scope=group,compared=0,ranked=[],uncovered=[],warning='未找到该分类范围，请检查学名')
    if not scores:raise ValueError('No usable genus encoder')
    rankings={}
    fusion=np.zeros(len(ids),dtype=np.float32)
    for model,values in scores.items():
        order=np.argsort(-values[ids],kind='stable')
        ranks=np.empty(len(ids),dtype=np.int32)
        ranks[order]=np.arange(1,1+len(ids))
        rankings[model]=ranks
        fusion+=1/(20+ranks)
    order=np.argsort(-fusion,kind='stable')
    pictured=Counter(r['name'].split()[0] for r in refs if r.get('rank') in ('genus','species'))
    def result(i):
        r=rows[ids[i]]
        return dict(name=r['name'],rank='genus',family=r['family'],order=r['order'],
                    gbif_key=r['key'],missing_both=r['missing'],reference_count=pictured[r['name']],
                    model_ranks={k:int(v[i]) for k,v in rankings.items()})
    gaps=[result(i) for i in order[:50] if rows[ids[i]]['missing']]
    return dict(scope=group or 'Arthropoda',compared=len(ids),ranked=[result(i) for i in order[:limit]],
                uncovered=gaps[:5],warning='属级零样本检索，含化石类群。uncovered 仅列融合前50中两原始词表均缺的属。名次随范围改变，单属检索不能验证身份。')
