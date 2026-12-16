## BioAtlas 1.3 馆藏补图

本轮针对两套旧标签都未命中的 74,829 个属。原有 729 属有参考图，新增首次有图 2,747 属，累计 3,476 属，仍有 71,353 属缺图。保留 60 个测试属隔离。至少两个具名种有图的目标属从 5 增至 373，至少三个的有 135 属。物种按库中双名去重，未另行合并异名。

新增 3,473 张缩略图和对应的 DINOv2 检索向量，涉及 2,856 属、2,402 个具名种。其余 1,071 条记录只鉴定到属。全库共 6,843 张参考图的向量。新增图片来自 [GBIF](https://www.gbif.org/) 汇聚的 67 份数据集，涉及 32 个发布单位。数据集数不能换算成博物馆数量。

- 打开 museum13.html 浏览本轮图片。在源码包目录解压配套图库包，保持 museum13-images 与 server.py 同级，重启 MCP 服务。无缩略图时仍可使用向量检索。
- museums 选择 catalog 查询发布单位、馆藏或机构代码，local 按 name 查看本地标本，live 传入 dataset 编号和 name 在线查询指定馆藏。gallery 的 status 和 search 可用 dataset 限定数据集。status 的 reference_library.genus_index 中，missing_both_without_image 表示仍缺图的目标属数，missing_both_multiple_species 表示有至少两个具名种配图的目标属数。
- databases 选择 museums 组可直接查询 [NHM London](https://data.nhm.ac.uk/dataset/collection-specimens)、[Naturalis](https://api.biodiversitydata.nl/scratchpad/) 和 [ALA](https://docs.ala.org.au/) 并对照 GBIF 标本及模式记录。在线返回的馆藏记录可能没有可用照片。

本轮按 GBIF 属键和上级分类核对馆藏，限定保存标本及可署名再利用的照片，按图像内容自动排除低质量、纯标签和近重复，优先不同物种。没有逐张人工复鉴，仍可能存在误标、局部图或混有标签的图片。缺图仅表示本地尚未收录，检索受数据授权、检索分页及图像可用性限制。模式信息沿用来源记录，不能单凭相似度确认物种。

逐张署名、原始媒体地址、馆藏记录和许可见 museum13.csv，发布单位及数据集 DOI 见 collections13.csv。配套照片为 GBIF 缓存的缩略图，未另行改动。媒体沿用各自 CC0、CC BY 或 CC BY-SA 条款，不适用程序代码许可证。再使用请保留来源、作者与原许可链接。

## 1.2 属级向量与馆藏检索特征

[GBIF Backbone Taxonomy](https://doi.org/10.15468/39omei) 的 [simple.txt.gz](https://hosted-datasets.gbif.org/datasets/backbone/current/simple.txt.gz) 为学名与阶元来源。该快照 SHA-256 见 arthropods/manifest.json。仅采用动物界节肢动物门中已接受、非异名、属名无重复且有上级分类的标准拉丁属名。保留化石属与部分上级阶元不完整的记录，未验证所有最新分类变动。索引中 366 个属名在其他类群有同名命中，未计入严格的双缺口数字。

两套索引使用 Imageomics [BioCLIP 2](https://huggingface.co/imageomics/bioclip-2) 及 [BioCLIP 2.5 ViT-H/14](https://huggingface.co/imageomics/bioclip-2.5-vith14) 的文本塔和 OpenCLIP BPE 词表，以 a photo of a 后接界、门、纲、目、科、属及句点编码。按行对称 8 位量化，计算归一化余弦后用 1/(20+名次) 跨模型相加。未分发文本塔。组合标签不保证模型见过该属。各向量分片、元数据及哈希见 arthropods 目录。

新增 GBIF 馆藏记录逐条署名、许可及链接见 [museum12.csv](museum12.csv)。museum12.npz 仅含检索特征、缩略图指纹和出处。筛选有明确署名的 CC0、CC BY、CC BY-SA 媒体。记录类型按提供方登记，图像可能含标尺、标签、多个个体或标本局部，自动过滤不能保证逐条鉴定正确。不得将检索结果视为原图再使用许可。

## 1.1 蜘蛛补充图库

supplement.npz 包含 85 条公开观察记录和两个论文图版分区的 DINOv2 检索特征及元数据。逐条署名、记录链接、许可与原图地址见 [supplement.csv](supplement.csv)。未分发原照片。图版来自 [Lin 与 Li 2020](https://doi.org/10.3897/zookeys.954.52254)，ZooKeys 954 第 27 页图 7A 和 7C，按原图版分区提取并归一化，仅以属级标签检索。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。同一论文的两个分区并非独立来源。未将用户测试照片纳入索引。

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
