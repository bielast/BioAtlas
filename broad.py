"""BioCLIP 2 ViT-L/14 image tower + TreeOfLife-200M text index."""
from functools import lru_cache
from pathlib import Path
import torch, numpy as np,json
import torch.nn.functional as F
from PIL import Image,ImageOps
from torchvision.transforms import Normalize,ToTensor,Resize,CenterCrop,InterpolationMode
from safetensors.torch import load_file
root=Path(__file__).resolve().parent

@lru_cache(1)
def labels():
    with np.load(root/'taxonomy.npz',allow_pickle=False) as d:
        return d['lines'].tobytes(),d['offset'],d['orders'],json.loads(d['summary'].tobytes())

def coverage(taxon=''):
    summary=labels()[3]
    if not taxon:return summary['counts']
    return {x:summary['groups'].get(x) for x in taxon.split(',')}

@lru_cache(1)
def weights():
    torch.set_num_threads(min(6,torch.get_num_threads()))
    device='cuda' if torch.cuda.is_available() and torch.cuda.mem_get_info()[0]>2100000000 else 'cpu'
    model=load_file(str(root/'bioclip.safetensors'),device=device)
    if device=='cpu':model={k:v.float() for k,v in model.items()}
    return model

def encode(x,w,depth=24):
    width=w["proj"].shape[0]
    def ln(x,k):return F.layer_norm(x,(width,),w[k+'.weight'],w[k+'.bias'])
    def fc(x,k):return F.linear(x,w[k+'.weight'],w[k+'.bias'])
    x=F.conv2d(x,w['conv1.weight'],stride=14).flatten(2).transpose(1,2)
    x=ln(torch.cat([w['class_embedding'].expand(len(x),1,-1),x],1)+w['positional_embedding'],'ln_pre')
    for block in range(depth):
        k=f'transformer.resblocks.{block}.'
        t=F.linear(ln(x,k+'ln_1'),w[k+'attn.in_proj_weight'],w[k+'attn.in_proj_bias'])
        qkv=t.reshape(len(x),257,3,16,width//16).permute(2,0,3,1,4).unbind(0)
        a=F.scaled_dot_product_attention(*qkv).transpose(1,2).reshape(len(x),257,width)
        x=x+fc(a,k+'attn.out_proj')
        x=x+fc(F.gelu(fc(ln(x,k+'ln_2'),k+'mlp.c_fc')),k+'mlp.c_proj')
    return F.normalize((ln(x[:,0], 'ln_post')@w['proj']).float())

@torch.inference_mode()
def classify(path,limit=5):
    with Image.open(path,formats=['JPEG','PNG','TIFF','WEBP','BMP']) as im:
        if im.width*im.height>60000000:raise ValueError('Image too large')
        im=ImageOps.exif_transpose(im).convert('RGB')
        views=[CenterCrop(224)(Resize(224,interpolation=InterpolationMode.BICUBIC)(im)),ImageOps.pad(im,(224,224),color=(123,117,104))]
        norm=Normalize([.48145466,.4578275,.40821073],[.26862954,.26130258,.27577711])
        x=torch.stack([norm(ToTensor()(v)) for v in views])
    w=weights()
    q=F.normalize(encode(x.to(w['proj']),w).mean(0),dim=0)
    lines,offset,orders,summary=labels()
    index=np.load(root/'species.npy',mmap_mode='c',allow_pickle=False)
    if index.shape!=(len(offset)-1,768):raise ValueError('Label index mismatch')
    sim=torch.cat([(torch.from_numpy(index[i:i+16384]).to(w['proj'])@q.to(w['proj'])).float().cpu()
                   for i in range(0,len(index),16384)])
    def row(i):
        k,p,c,o,f,g,s=lines[offset[i]:offset[i+1]].decode().split('|')
        return dict(name=(g+' '+s).strip(),family=f,order=o,**{'class':c},phylum=p,kingdom=k,
                    cosine=round(float(sim[i]),6),order_labels=summary['groups'].get(o,0),genus_labels=summary['groups'].get(g,0))
    top=[row(i) for i in sim.topk(limit).indices.tolist()]
    # Rank orders by summed softmax, retaining only the score ordering.
    mass=np.bincount(orders,weights=(sim*100).softmax(0).numpy())
    by_order=[]
    for j in np.argsort(-mass):
        if not j:continue
        idx=np.where(orders==j)[0]
        r=row(int(idx[sim.numpy()[idx].argmax()]))
        by_order.append(dict(order=r['order'],best_label=r['name'],labels=len(idx)))
        if len(by_order)>=limit:break
    return dict(model='BioCLIP 2 / TreeOfLife-200M',labels=len(index),top=top,orders=by_order,
        caution='余弦相似度不是概率。标签稀少无法排除未收录的近缘种；目或属只有一个标签时，该标签仅作检索线索，严禁依此定种。')
