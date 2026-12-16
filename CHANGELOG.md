## BioAtlas 1.3 馆藏补图

本轮针对两套旧标签都未命中的 74,829 个属。原有 729 属有参考图，新增首次有图 2,747 属，累计 3,476 属，仍有 71,353 属缺图。保留 60 个测试属隔离。至少两个具名种有图的目标属从 5 增至 373，至少三个的有 135 属。物种按库中双名去重，未另行合并异名。

新增 3,473 张缩略图和对应的 DINOv2 检索向量，涉及 2,856 属、2,402 个具名种。其余 1,071 条记录只鉴定到属。全库共 6,843 张参考图的向量。新增图片来自 [GBIF](https://www.gbif.org/) 汇聚的 67 份数据集，涉及 32 个发布单位。数据集数不能换算成博物馆数量。

- 打开 museum13.html 浏览本轮图片。在源码包目录解压配套图库包，保持 museum13-images 与 server.py 同级，重启 MCP 服务。无缩略图时仍可使用向量检索。
- museums 选择 catalog 查询发布单位、馆藏或机构代码，local 按 name 查看本地标本，live 传入 dataset 编号和 name 在线查询指定馆藏。gallery 的 status 和 search 可用 dataset 限定数据集。status 的 reference_library.genus_index 中，missing_both_without_image 表示仍缺图的目标属数，missing_both_multiple_species 表示有至少两个具名种配图的目标属数。
- databases 选择 museums 组可直接查询 [NHM London](https://data.nhm.ac.uk/dataset/collection-specimens)、[Naturalis](https://api.biodiversitydata.nl/scratchpad/) 和 [ALA](https://docs.ala.org.au/) 并对照 GBIF 标本及模式记录。在线返回的馆藏记录可能没有可用照片。

本轮按 GBIF 属键和上级分类核对馆藏，限定保存标本及可署名再利用的照片，按图像内容自动排除低质量、纯标签和近重复，优先不同物种。没有逐张人工复鉴，仍可能存在误标、局部图或混有标签的图片。缺图仅表示本地尚未收录，检索受数据授权、检索分页及图像可用性限制。模式信息沿用来源记录，不能单凭相似度确认物种。

# BioAtlas 1.2.0

- 两套属级文本索引覆盖 132,876 个节肢动物属，其中 74,829 个在两套原始标签中均无同名属。
- 新增 GBIF 实物标本特征库、来源清单、按类群查询的覆盖统计及完整性测试。
- identify 和 rank_image 支持 genus_group。独立展示属级与种级结果，避免混合不同分类阶元的分数。
- 保留七个 MCP 工具和原模型权重，无需重新下载视觉塔。

# BioAtlas 1.1.0

- 新增跨模型候选补查、缺失属标签提示及蜘蛛鉴别资料入口。
- 补充 85 条 GBIF 观察记录和 2 个已发表活体图版的特征向量，来源见 supplement.csv。
- 在线图库默认每个学名尝试 5 条，汇总截断前去重记录的数量、中位数、最高值及记录类型。
- 性状矩阵增加逐对比较。允许空观察列表，缺少双方证据时保留候选。
- 保留原有 7 个 MCP 工具和原始视觉排序字段。升级后重新启动客户端的 MCP 服务。

# BioAtlas 1.0.0

首个发行版，对应内部开发版 4.0。支持 Codex 与 DeepSeek Harness，提供 7 个 MCP 工具。

- 两套 BioCLIP 多视图检索，结合 iNat21 和 DINOv2 重排序。
- 支持本地标本图库、在线学名核对、照片与论文检索、诊断段落定位和形态矩阵。
- 提供模型分片校验、离线安装和本地自检。

下载下方 **Source code (zip)** 并解压，按照 [README](https://github.com/bielast/BioAtlas#readme) 安装依赖。运行 `python download_models.py` 自动下载并合并模型，无需逐个点击分片。模型共约 5.1 GB。

[使用指南](https://github.com/bielast/BioAtlas/blob/v1.0.0/使用说明.md) · [第三方许可](https://github.com/bielast/BioAtlas/blob/v1.0.0/NOTICE.md)
