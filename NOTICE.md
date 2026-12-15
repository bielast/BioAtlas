# 模型、数据与权利说明

BioAtlas 1.0.0 将独立来源的模型和数据组合用于候选检索。各项材料保留各自的许可和署名。仓库公开供查看和下载，作者未另行指定项目原创代码的开源许可。下列第三方许可仅适用于对应材料。

| 文件 | 上游及处理 | 许可 |
|---|---|---|
| bioclip.safetensors | [BioCLIP 2](https://huggingface.co/imageomics/bioclip-2) 视觉塔转为 FP16 | [MIT](LICENSE-BioCLIP.txt) |
| huge.safetensors | [BioCLIP 2.5 Huge](https://huggingface.co/imageomics/bioclip-2.5-vith14) 视觉塔转为 FP16 | [MIT](LICENSE-BioCLIP.txt) |
| species.npy / taxonomy.npz / huge.npy / huge.npz | [TreeOfLife-200M](https://huggingface.co/datasets/imageomics/TreeOfLife-200M/tree/main/embeddings) 标签和文本向量。转置、归一化和半精度存储 | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| dino.safetensors | [timm DINOv2 ViT-S/14](https://huggingface.co/timm/vit_small_patch14_dinov2.lvd142m) | [Apache 2.0](LICENSE-model.txt) |
| inat.pt | [Birder ResNet v2 50 iNat21](https://huggingface.co/birder-project/resnet_v2_50_inat21) | [Apache 2.0](LICENSE-model.txt) |
| USNM/ | Smithsonian NMNH 昆虫馆藏图，逐项来源、拍摄署名和链接见 [USNM.csv](USNM.csv) | CC0 |
| references.npz | 1,218 条公开记录的检索特征、指纹和元数据。原照片不包含在该索引中 | 见[图库索引](图库索引.csv)逐条署名和许可 |

参考图像特征由 DINOv2 提取，保留对应记录的来源与许可。使用原图或衍生材料时请遵守各记录的署名及相同方式共享等条款。外部数据库和论文受其原有许可与服务条款约束。安装的 Python 依赖各自适用上游许可。

[models.json](models.json) 记录分发文件的字节数和 SHA-256。不要从未知来源替换权重或校验清单。
