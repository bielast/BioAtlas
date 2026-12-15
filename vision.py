"""Local inference for Birder ResNet v2 50 iNat21, 256px."""
from functools import lru_cache
from pathlib import Path
import hashlib
import torch
import torch.nn.functional as F
from PIL import Image, ImageOps

@lru_cache(1)
def weights():
    file=Path(__file__).with_name("inat.pt")
    with file.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!="2a34cdaa704f56cb231fb3726e35f90439fc6ab757f6578263e07f2c91b72e6a":
            raise ValueError("Model SHA256 mismatch")
        stream.seek(0)
        data=torch.load(stream,map_location="cpu",weights_only=True)
    torch.set_num_threads(min(4,torch.get_num_threads()))
    return data

@torch.inference_mode()
def predict(path,limit=5):
    if path.startswith(("//", "\\\\")) or not Path(path).is_absolute():
        raise ValueError("Use an absolute local image path")
    with Image.open(path,formats=("JPEG","PNG","WEBP","BMP","TIFF")) as im:
        if im.width*im.height>60000000: raise ValueError("Crop to under 60MP")
        im=ImageOps.exif_transpose(im).convert("RGB")
        variants=[ImageOps.pad(im,(256,256),color=(132,135,124)), ImageOps.fit(im,(256,256))]
    data=weights()
    w=data["state"]
    x=torch.stack([torch.frombuffer(bytearray(v.tobytes()),dtype=torch.uint8).view(256,256,3) for v in variants])/255
    stats=data["rgb_stats"]
    x=((x-torch.tensor(stats["mean"]))/torch.tensor(stats["std"])).permute(0,3,1,2)
    def bn(y,k):
        return F.batch_norm(y,*[w[k+"."+s] for s in ("running_mean","running_var","weight","bias")]).relu()
    def conv(y,k,stride=1):
        kernel=w[k+".weight"]
        return F.conv2d(y,kernel,stride=stride,padding=kernel.shape[-1]//2)
    x=F.max_pool2d(conv(x,"stem.0",2),3,2,1)
    for stage,n in enumerate((3,4,6,3),1):
        for i in range(n):
            k=f"body.stage{stage}.{i}."
            stride=2 if stage>1 and i==0 else 1
            y=bn(x,k+"block1.0")
            residual=conv(y,k+"block2",stride) if i==0 else x
            y=bn(conv(y,k+"block1.2.0"),k+"block1.2.1")
            y=bn(conv(y,k+"block1.3.0",stride),k+"block1.3.1")
            x=residual+conv(y,k+"block1.4")
    logits=F.linear(bn(x,"features.0").mean((2,3)),w["classifier.weight"],w["classifier.bias"])
    scores,ids=logits.mean(0).softmax(0).topk(limit)
    labels={i:s.split("_") for s,i in data["class_to_idx"].items()}
    return [dict(name=" ".join(labels[i][6:]),family=labels[i][5],order=labels[i][4],model_score=round(s,6))
            for i,s in zip(ids.tolist(),scores.tolist())]
