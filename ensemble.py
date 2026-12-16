"""BioAtlas 1.0. Rank local evidence, keeping conflicting predictions visible."""
from collections import defaultdict,Counter
from functools import lru_cache
import json,math
from broad import root,encode,weights,labels,torch,np,F,load_file
from PIL import Image,ImageOps
from torchvision.transforms import ToTensor,Normalize
from vision import predict

@lru_cache(1)
def huge():
    dev='cuda' if torch.cuda.is_available() and torch.cuda.mem_get_info()[0]>2350000000 else 'cpu'
    w=load_file(str(root/'huge.safetensors'),device=dev)
    if dev=='cpu':w={k:v.float() for k,v in w.items()}
    with np.load(root/'huge.npz',allow_pickle=False) as d:
        return w,d['lines'].tobytes(),d['offset'],json.loads(d['summary'].tobytes())

def views(path):
    with Image.open(path,formats=('JPEG','PNG','WEBP','BMP','TIFF')) as im:
        if im.width*im.height>60000000:raise ValueError('Crop to under 60MP')
        im=ImageOps.exif_transpose(im).convert('RGB')
        center=ImageOps.fit(im,(224,224),method=Image.Resampling.BICUBIC)
        crops=[center,ImageOps.pad(im,(224,224),color=(123,117,104)),ImageOps.mirror(center),
               ImageOps.fit(im,(224,224),method=Image.Resampling.BICUBIC,bleed=.115)]
        norm=Normalize([.48145466,.4578275,.40821073],[.26862954,.26130258,.27577711])
        return torch.stack([norm(ToTensor()(v)) for v in crops])

@torch.inference_mode()
def search(x,big,queries=None):
    if big:
        w,lines,offset,summary=huge()
    else:
        w=weights()
        lines,offset,_,summary=labels()
    q=encode(x.to(w['proj']),w,32 if big else 24)
    q=torch.cat([F.normalize((q.float()*q.new_tensor([.36,.32,.14,.18])[:,None]).sum(0,keepdim=True)),q]).to(w['proj'])
    if queries is not None:queries['B25' if big else 'B2']=q[0].clone()
    a=np.load(root/('huge.npy' if big else 'species.npy'),mmap_mode='c',allow_pickle=False)
    if a.shape!=(len(offset)-1,q.size(1)):raise ValueError('Invalid text matrix')
    sim=torch.cat([(torch.from_numpy(a[i:i+16384]).to(q)@q.T).float().cpu() for i in range(0,len(a),16384)])
    top=sim[:,0].topk(80).indices.tolist()
    crop=sim[:,1:].topk(8,dim=0).indices.T.tolist()
    pool=list(dict.fromkeys(top+sum(crop,[])))
    best=float(sim[top[0],0])
    result=[]
    for i in pool:
        k,p,c,o,f,g,s=lines[offset[i]:offset[i+1]].decode().split('|')
        if not g or not s or not o or not f:continue
        score=float(sim[i,0])
        result.append(dict(name=g+' '+s,phylum=p,order=o,family=f,genus=g,cosine=round(score,6),
                           gap=round(best-score,6),views=sum(i in z[:3] for z in crop),
                           genus_labels=summary['groups'].get(g,0)))
    return result

def fuse(lists,inat,near,limit):
    # Gap and reciprocal ranks are computed within each encoder, never across cosine scales.
    rows={};points=Counter();families=Counter();orders=Counter();support=defaultdict(dict)
    for model,items in lists.items():
        weight=1.2 if model=='B25' else 1.
        for j,r in enumerate(items,1):
            key=r['name'].casefold()
            if model in support[key]:continue
            rows.setdefault(key,r)
            v=weight*(.55*math.exp(-max(0,r['gap'])*80)+.35/(j**.65)+.025*r['views'])
            points[key]+=v
            support[key][model]=[j,r['views']]
            if j<=10:
                families[r['family']]+=weight/j
                orders[r['order']]+=weight/j
    if not rows:raise ValueError('No binomial candidates')
    for j,r in enumerate(inat,1):
        key=r['name'].casefold()
        if key not in rows:
            rows[key]={**r,'genus':r['name'].split()[0],'genus_labels':0}
        points[key]+=(.12+.35*r['model_score'])/j
        support[key]['iNat21']=[j,0]
    for j,r in enumerate(near,1):
        key=r.get('name','').casefold()
        if key in rows and r.get('rank')=='species' and r.get('cosine',0)>.70:
            points[key]+=.08/j
            support[key].setdefault('DINO',[j,0])
    def total(k):
        r=rows[k]
        return points[k]+.055*math.log1p(families[r['family']])+.035*math.log1p(orders[r['order']])
    keys=sorted(rows,key=total,reverse=True)
    def display(k):
        r=rows[k]
        return dict(name=r['name'],order=r['order'],family=r['family'],score=round(total(k),4),
                    support=support[k],genus_labels=r['genus_labels'])
    first=display(keys[0])
    leads={k:v[0]['name'] for k,v in lists.items() if v}
    margin=total(keys[0])-total(keys[1]) if len(keys)>1 else 0
    agree=len(leads)==2 and all(x==first['name'] for x in leads.values())
    stable=agree and margin>=.15 and all(first['support'][m][1]>=2 for m in leads)
    flags=[]
    if not agree:flags.append('模型首选分歧或缺席')
    if first['genus_labels']<=1:flags.append('属内标签不足')
    if margin<.15:flags.append('前两名接近')
    if len({v[0]['order'] for v in lists.values() if v})>1:flags.append('目级冲突')
    return dict(pool_size=len(keys),leads=leads,ranked=[display(k) for k in keys[:limit]],
                order_votes=[o for o,_ in orders.most_common(4) if o],
                margin=round(margin,4),protect=stable,flags=flags,
                review='两模型且多视图一致时，除非能指出可见冲突特征，否则保留首选。分歧时比较备选，缺少证据只报告可靠上级。分数仅排序。')

def rank_image(image_path,limit=25,inat=None,near=None,genus_group=""):
    if not 1<=limit<=200:raise ValueError('limit must be 1-200')
    if inat is None:inat=predict(image_path,10)
    from review import review_queue,field_notes,summarize
    if near is None:
        from gallery import gallery
        found=gallery('search',image_path=image_path,limit=5,_all_stats=True)
        near=found['matches']
        summaries=found['by_taxon']
    else:
        summaries=summarize(near)
    x=views(image_path)
    lists={};issues={};queries={}
    for key in ('B25','B2'):
        try:lists[key]=search(x,key=='B25',queries)
        except Exception as e:issues[key]=type(e).__name__+' '+str(e)[:120]
    result=fuse(lists,inat,near,limit)
    from gallery import references
    refs=references()[0]
    coverage=[(huge()[3] if m=='B25' else labels()[3])['groups'] for m in lists]
    stats={s['name']:s for s in summaries}
    queue=review_queue(lists,result['ranked'],stats,refs,coverage)
    if genus_group or any(v and v[0].get('phylum')=='Arthropoda' for v in lists.values()):
        try:
            import genus_index
            scores={}
            for model in lists:
                try:scores[model]=genus_index.score(model,queries[model])
                except Exception as exc:issues['genus_'+model]=str(exc)[:160]
            supplemental=genus_index.rank(scores,genus_group,refs,min(10,limit))
            result['genus_search']=supplemental
            # The wider label space is kept separate from the species classifier.
            for item in supplemental['uncovered'][:2]:
                if item['name'] not in {row['name'] for row in queue}:
                    queue.append(dict(**item,reason='新增属级文本向量命中，需形态核实'))
        except Exception as exc:issues['genus_search']=str(exc)[:160]
    if result.get('genus_search',{}).get('ranked'):
        result['genus_search']['species_list_genus']=result['ranked'][0]['name'].split()[0]
        if result['genus_search']['ranked'][0]['name']!=result['genus_search']['species_list_genus']:
            result['flags'].append('属级检索与种级榜首所属属不同，须分别核实')
    result['review_candidates']=queue
    result['field_notes']=field_notes([x['name'] for x in result['ranked'][:5]+queue])
    if result['ranked'][0]['genus_labels']<=1:
        result['protect']=False
    if any(x.get('rank')=='genus' for x in queue):
        result['protect']=False
        result['flags'].append('复核项含原始模型未覆盖的属')
    result['review']='ranked 为原始视觉排序，review_candidates 为额外复核项，不能按分数排除未建模属。即使 protect 为真也需诊断证据。'
    result.update(issues=issues,inat=inat[:3],neighbors=[r.get('name') for r in near[:2]])
    return result
