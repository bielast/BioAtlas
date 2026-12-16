"""DINOv2 cosine retrieval over labeled specimens. No image upload."""
import csv,hashlib,sqlite3,json
from pathlib import Path
from functools import lru_cache
import torch,timm,numpy as np
from PIL import Image,ImageOps
from torchvision.transforms import ToTensor,Normalize
from safetensors.torch import load_file
ROOT=Path(__file__).resolve().parent

@lru_cache(1)
def encoder():
    torch.set_num_threads(min(4,torch.get_num_threads()))
    p=ROOT/'dino.safetensors'
    with p.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!='04d27f3400d059fc0cfd7d17dd1909a75bf3ea8fb3eeb48b97cb99e57ee20081':
            raise ValueError('Invalid DINOv2 weights')
    m=timm.create_model('vit_small_patch14_dinov2.lvd142m',pretrained=False,dynamic_img_size=True)
    m.load_state_dict(load_file(str(p)))
    return m.eval()

def local(s):
    p=Path(s)
    if not p.is_absolute() or str(p).startswith(('//',chr(92)*2)):raise ValueError('Absolute local path required')
    return p.resolve(strict=True)

def prepare(p):
    with Image.open(p,formats=['JPEG','PNG','TIFF','WEBP','BMP','GIF']) as im:
        if im.width*im.height>60000000:raise ValueError('Over 60 megapixels')
        im=ImageOps.pad(ImageOps.exif_transpose(im).convert('RGB'),(280,280),color=(128,128,128))
        return hashlib.sha256(im.tobytes()).hexdigest(),Normalize([.485,.456,.406],[.229,.224,.225])(ToTensor()(im))

@torch.inference_mode()
def embed(batch):
    f=encoder()(torch.stack(batch))
    return torch.nn.functional.normalize(f).cpu().numpy().astype('<f4')

def gallery(action='status',manifest=None,image_path=None,group='',limit=5,offset=0,online=None,basis="PRESERVED_SPECIMEN",per_taxon=5,_all_stats=False,dataset=""):
    if dataset and (action not in ('status','search') or online):
        raise ValueError('dataset restricts local status/search only')
    db=sqlite3.connect(ROOT/'library.sqlite',timeout=10)
    try:
        db.execute('CREATE TABLE IF NOT EXISTS specimens(sha TEXT PRIMARY KEY, path TEXT UNIQUE, name TEXT, meta TEXT, vector BLOB)')
        info={}
        db.execute('CREATE TABLE IF NOT EXISTS extensions(sha TEXT PRIMARY KEY, source TEXT UNIQUE, meta TEXT, vector BLOB)')
        if action=='expand':
            info=expand(db,group,basis,limit,offset)
        elif action=='index':
            p=local(manifest)
            if p.suffix.lower()!='.csv':raise ValueError('Expected CSV manifest')
            import itertools
            with p.open(encoding='utf-8-sig',newline='') as f:
                records=list(itertools.islice(csv.DictReader(f),offset,offset+65))
            errors=[];count=0
            for i in range(0,min(64,len(records)),8):
                batch=[];rows=[]
                for j,r in enumerate(records[i:i+8]):
                    try:
                        path=(p.parent/r['path']).resolve(strict=True)
                        if not path.is_relative_to(p.parent):raise ValueError('Image must be under CSV folder')
                        name=r['name'].strip()
                        if not name:raise ValueError('Missing label')
                        sha,x=prepare(path)
                        old=db.execute('SELECT name,path FROM specimens WHERE sha=?',(sha,)).fetchone()
                        if old and old[0]!=name and old[1]!=str(path):raise ValueError('Conflicting label for duplicate')
                        meta={k:r.get(k,'') for k in ['catalog','source','credit','license','image_url']}
                        rows.append((sha,str(path),name,json.dumps(meta,ensure_ascii=False)));batch.append(x)
                    except Exception as e:errors.append([offset+i+j+2,str(e)[:120]])
                if batch:
                    with db:
                        for row,v in zip(rows,embed(batch)):
                            db.execute('INSERT OR REPLACE INTO specimens VALUES (?,?,?,?,?)',(*row,v.tobytes()))
                            count+=1
            info=dict(processed=count,errors=errors,next_offset=offset+64 if len(records)>64 else None)
        elif action=='search':
            sha,x=prepare(local(image_path))
            q=embed([x])[0]
            hits=[]
            for key,path,name,meta,v in db.execute('SELECT * FROM specimens WHERE sha<>?',(sha,)):
                if dataset:continue
                if group and not (name.casefold()+' ').startswith(group.strip().casefold()+' '):continue
                if not Path(path).is_file():continue
                hits.append(dict(name=name,path=path,cosine=round(float(q@np.frombuffer(v,dtype='<f4')),5),**json.loads(meta)))
            for key,meta,v in db.execute('SELECT sha,meta,vector FROM extensions WHERE sha<>?',(sha,)):
                r=json.loads(meta)
                if (dataset and r.get('dataset')!=dataset) or not eligible(r,group):continue
                score=float(q@np.frombuffer(v,dtype='<f4'))
                if score<=.985:hits.append(dict(cosine=round(score,5),**r))
            rejected=[]
            if online:
                hits,issues=compare_online(online,q,sha,per_taxon)
            else:
                refs,vectors=references()
                with Image.open(image_path) as im:
                    fp=np.array(ImageOps.grayscale(im).resize((12,12)),dtype='f4').ravel()
                for r,score in zip(refs,vectors@q):
                    if (dataset and r.get('dataset')!=dataset) or not eligible(r,group):continue
                    duplicate = r.get("fingerprint") and np.abs(np.frombuffer(bytes.fromhex(r['fingerprint']),dtype='u1')-fp).mean()<4
                    if r['sha']==sha or score>.985 or duplicate:
                        rejected.append(r['source']);continue
                    hits.append(dict(cosine=round(float(score),5),**{k:v for k,v in r.items() if k not in ['sha','fingerprint']}))
            seen=set();unique=[]
            for h in sorted(hits,key=lambda x:-x['cosine']):
                key=h.get('source') or h.get('link') or h.get('path')
                if key not in seen and key not in rejected and h["cosine"]<=.985:
                    seen.add(key);unique.append(h)
            hits=unique
            from museums import local_preview
            for hit in hits[:limit]:hit.update(local_preview(hit))
            from review import summarize
            summaries=summarize(hits,online or ())
            info=dict(by_taxon=summaries if online or _all_stats else summaries[:limit],
                      comparison_only=True,excluded_similar=rejected,online_issues=issues if online else [],matches=sorted(hits,key=lambda x:-x['cosine'])[:limit],compared=len(hits),note='已过滤疑似重复。by_taxon 按截断前的记录中位数排列，少于3条标记 sparse。不能用最高分或中位数定种。')
        elif action!='status':raise ValueError('Unknown action')
        n,s=db.execute('SELECT count(*),count(distinct name) FROM specimens').fetchone()
        refs,_=references()
        selected=[r for r in refs if r.get('dataset')==dataset] if dataset else refs
        subset=[x for x in selected if eligible(x,group)]
        stats=dict(reference_images=len(subset),records=len(set(r['source'] for r in subset)),
                   species_labels=len(set(r['name'] for r in subset if r['rank']=='species')),
                   preserved=sum(r['basis']=='PRESERVED_SPECIMEN' for r in subset),
                   observations=sum(r['basis']=='HUMAN_OBSERVATION' for r in subset),literature=sum(r['basis']=='LITERATURE_FIGURE' for r in subset))
        if action=='status':
            stats['datasets']=len({r['dataset'] for r in subset if r.get('dataset')})
            stats['species_per_genus']={}
            if group and ' ' not in group:
                species=sorted({r['name'] for r in subset if r.get('rank')=='species' and
                                r['name'].split()[0].casefold()==group.casefold()})
                if species:stats['species_per_genus']=dict(count=len(species),examples=species[:20])
            from broad import coverage
            stats['model_label_counts']=coverage(group) if group else coverage()
            try:
                with np.load(ROOT/'huge.npz',allow_pickle=False) as index:
                    summary=json.loads(index['summary'].tobytes())
                stats['bioclip25_label_counts']={x:summary['groups'].get(x,0) for x in group.split(',')} if group else summary['counts']
            except (OSError,ValueError,KeyError):
                stats['bioclip25_label_counts']=None
            try:
                import genus_index
                stats['genus_index']=genus_index.status(group,selected)
            except Exception as e:
                stats['genus_index_error']=str(e)[:150]
            stats['dataset_filter']=dataset or None
            stats['groups']=sorted({r['group'] for r in subset})
        return dict(indexed=n,labels=s,reference_library=stats,additional_indexed=db.execute('SELECT count(*) FROM extensions').fetchone()[0],**info)
    finally:db.close()

@lru_cache(64)
def thumbnail(key,url):
    import requests,io
    from bio import UA
    md5=hashlib.md5(url.encode()).hexdigest()
    api=f'https://api.gbif.org/v1/image/cache/400x/occurrence/{key}/media/{md5}'
    r=requests.get(api,timeout=(3,5),headers={'User-Agent':UA},allow_redirects=False)
    r.raise_for_status()
    if not r.headers.get('Content-Type','').startswith('image/'):raise ValueError('Thumbnail unavailable')
    sha,x=prepare(io.BytesIO(r.content))
    return sha,embed([x])[0]

def compare_online(names,q,sha,per_taxon=5):
    from bio import parallel
    import time
    started=time.monotonic()
    data,issues=parallel({n:lambda n=n:media_candidates(n) for n in names})
    seen={sha};hits=[];errors=list(issues.items());counts={}
    # GBIF requests one cache connection at a time.
    for i in range(per_taxon*2):
        for n,rows in data.items():
            if not rows and not i:errors.append([n,'No matching specimens or field records'])
            if i>=len(rows) or counts.get(n,0)>=per_taxon:continue
            r=rows[i]
            if time.monotonic()-started>36:
                errors.append([n,'Time budget reached']);continue
            try:
                k,v=thumbnail(r['link'].split('/')[-1],r['media']['identifier'])
                if k in seen or float(q@v)>.985:continue
                seen.add(k);counts[n]=counts.get(n,0)+1
                hits.append(dict(name=n,cosine=round(float(q@v),5),**r))
            except Exception as e:errors.append([r['link'],type(e).__name__])
    return hits,errors

@lru_cache(1)
def references():
    with np.load(ROOT/'references.npz',allow_pickle=False) as d:
        rows,vectors=json.loads(d['meta'].tobytes()),d['vectors']
    for extra in (ROOT/'supplement.npz',ROOT/'museum12.npz',ROOT/'museum13.npz'):
        if not extra.exists():continue
        with np.load(extra,allow_pickle=False) as d:
            rows.extend(json.loads(d['meta'].tobytes()))
            vectors=np.concatenate([vectors,d['vectors']])
    # Fill searchable ranks for older entries only when classification agrees.
    try:
        import genus_index
        labels,groups,_=genus_index.catalog()
        for row in rows:
            if row.get('rank') not in ('species','genus') or row.get('phylum'):continue
            ids=groups.get(row['name'].split()[0].casefold(),())
            if len(ids)!=1:continue
            tax=labels[ids[0]]
            if not row.get('order') or row['order']!=tax['order']:continue
            if row.get('family') and row['family']!=tax['family']:continue
            row.update(phylum='Arthropoda',**{'class':tax['class']})
    except (OSError,ValueError,KeyError):
        pass
    return rows,vectors

def eligible(row,group):
    g=group.strip().casefold()
    return not g or (row['name'].casefold()+' ').startswith(g+' ') or any((row.get(k) or '').casefold()==g for k in ('group','class','order','family','phylum'))

def media_candidates(n):
    from bio import resolve,get,GB
    t=resolve(n)
    if t.get('status')!='resolved':raise ValueError('Name unresolved')
    def query(**params):
        data=get(GB+'occurrence/search',taxonKey=t['key'],mediaType='StillImage',limit=24,**params)
        rows=[]
        for x in data['results']:
            if x.get('occurrenceStatus')=='ABSENT':continue
            if t['rank']=='SPECIES' and x.get('speciesKey')!=t['key']:continue
            for z in x.get('media',[]):
                if z.get('type')!='StillImage' or not z.get('identifier'):continue
                rows.append(dict(scientificName=x.get('scientificName'),basis=x.get('basisOfRecord'),
                    link='https://www.gbif.org/occurrence/'+str(x['key']),institution=x.get('institutionCode'),catalog=x.get('catalogNumber'),
                    media={k:z.get(k) for k in ['identifier','license','creator']}))
                break
        return rows
    a=query(basisOfRecord='PRESERVED_SPECIMEN')
    b=query(basisOfRecord='HUMAN_OBSERVATION')
    from itertools import zip_longest
    return [x for pair in zip_longest(a,b) for x in pair if x]

def expand(db,group,basis,limit,offset):
    import time,re
    from bio import resolve,GB,get
    if not group.strip():raise ValueError('Supply a scientific name as group')
    t=resolve(group)
    if t.get('status')!='resolved':return dict(unresolved=t)
    start=time.monotonic()
    page=get(GB+'occurrence/search',taxonKey=t['key'],basisOfRecord=basis,mediaType='StillImage',offset=offset,limit=50)
    prior={r['source'] for r in references()[0]}|{r[0] for r in db.execute('SELECT source FROM extensions')}
    used=[];failed=[];scanned=0
    for x in page['results']:
        if len(used)>=limit or time.monotonic()-start>32:break
        scanned+=1
        source='https://www.gbif.org/occurrence/'+str(x['key'])
        if source in prior or x.get('occurrenceStatus')=='ABSENT':continue
        m=next((z for z in x.get('media',[]) if z.get('type')=='StillImage' and z.get('identifier') and
                re.search(r'creativecommons.org/(?:licenses/by(?:-sa)?|publicdomain/zero)/',z.get('license') or '')),None)
        if not m:continue
        try:
            sha,v=thumbnail(x['key'],m['identifier'])
            r=dict(group=t['canonicalName'],name=x.get('species') or x.get('genus') or t['canonicalName'],
              order=x.get('order'),family=x.get('family'),source=source,catalog=x.get('catalogNumber'),
              institution=x.get('institutionCode'),image_url=m['identifier'],basis=x['basisOfRecord'],
              license=m['license'],credit=m.get('creator') or m.get('rightsHolder'))
            with db:
                cur=db.execute('INSERT OR IGNORE INTO extensions VALUES (?,?,?,?)',(sha,source,json.dumps(r),v.tobytes()))
                if cur.rowcount:used.append(r)
        except Exception as e:failed.append([source,type(e).__name__])
    return dict(added=used,skipped_errors=failed,scanned=scanned,next_offset=offset+scanned if scanned and offset+scanned<page['count'] else None)
