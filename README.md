# BioAtlas

**本地照片鉴定、学名核对与分类文献检索 · MCP 服务器**

BioAtlas connects Codex and DeepSeek Harness to local biodiversity models, specimen records and taxonomic literature. Image ranking runs locally. [English quick start](#english-quick-start)

[下载 v1.0.0](https://github.com/bielast/BioAtlas/releases/tag/v1.0.0) · [使用指南](使用说明.md) · [模型与数据来源](NOTICE.md) · [测试方法](BENCHMARK.md)

用一张照片提出候选，再用标本和文献检查这些候选。BioAtlas 会同时保留模型分歧、近缘类群和需要复核的性状。只想检查学名、照片或论文时，可以直接从学名开始。

> **先看证据，再决定鉴定到哪一级。** 图像分数只用于排序。性别、虫态或关键结构不可见时，请保留多个候选。不要依据识图结果决定接触或采食。

## Windows 快速安装

准备 64 位 Python 3.11 或更新版本。建议使用 Python 3.13，预留 15 GB 可用空间。模型约 5.1 GB，安装 PyTorch 还需要额外空间。支持 CPU，可选 CUDA。首次推理需要加载模型。

从发行页下载源码 ZIP 并解压，或使用 Git 获取指定版本。在 PowerShell 中进入项目目录后执行以下命令。

~~~powershell
git clone --branch v1.0.0 https://github.com/bielast/BioAtlas.git
cd BioAtlas
~~~

如使用 ZIP，跳过以上两行。下面的操作在项目目录完成。

~~~powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe download_models.py
.\.venv\Scripts\python.exe download_models.py --check
~~~

下载脚本通过 HTTPS 从本项目的 GitHub Release 拉取 54 个分片，校验分片和合并文件的 SHA-256。无需 GitHub 登录或 API 密钥。中断后重跑相同命令，已验证的分片可复用。已有同名文件校验失败时默认停止，手动备份后可用 `--replace` 修复。

### 注册到宿主

按需执行一条或两条，随后重启相应客户端并新开会话。

~~~powershell
.\.venv\Scripts\python.exe install.py codex
.\.venv\Scripts\python.exe install.py dsh
~~~

- **Codex** 需要命令行工具在 PATH 中。用 `codex.exe mcp get bioatlas` 查看注册结果。
- **DeepSeek Harness** 需要已初始化的 Web 配置和 `@deepseek-ai/dsh-mcp-client`。安装脚本会备份并修改用户目录下的 `.dsh/profiles/web/cordis.patch.yml`。它不提供模型账户或额度。
- **其他 MCP 客户端** 选择 stdio，command 填虚拟环境 Python 的绝对路径，args 依次填 `-B`、`-X`、`utf8` 和 `server.py` 的绝对路径。

首次注册时会从 18 张 CC0 馆藏图初始化本机数据库。若已有指向不同目录的同名配置，安装程序会停止。请按[卸载说明](使用说明.md#安装与卸载)处理原配置，再重新注册。不要移动已注册的项目目录。

### 验证安装

~~~powershell
.\.venv\Scripts\python.exe smoke_test.py
.\.venv\Scripts\python.exe smoke_test.py --vision
~~~

第一条检查服务版本与工具清单。第二条额外使用自带标本做离线推理。如果出现下载错误，也可将发行页所有模型分片放到同一文件夹，再运行 `python download_models.py --parts <目录>`。

## 从问题选择工具

| 想做什么 | MCP 工具 | 主要结果 |
|---|---|---|
| 仅在本地比较照片 | `rank_image` | 多视图排序、模型支持、分歧与复核提示 |
| 根据外形或照片找候选 | `identify` | 综合排序、检索线索、候选名核对 |
| 用学名找照片和论文 | `lookup` | 接受名、异名、记录链接、照片许可和 DOI |
| 对照馆藏或野外观察 | `gallery` | 本地近邻、按类群筛选、可选在线扩库 |
| 检查分类与模式记录 | `databases` | 多来源查询结果和各来源异常 |
| 定位原文 | `fulltext` | 本地 PDF 或 PMC 开放全文中的诊断段落及定位号 |
| 逐条比较性状 | `matrix` | 对照引文、冲突、未知项和性别虫态限制 |

### 给宿主的示例指令

> 用 BioAtlas 的 rank_image 离线查看这张照片。先记录可见性状，再比较前五个候选。如果两套模型给出不同的目，请注明冲突部位和需要补拍的角度。

> 用 lookup 核对 Bombus johanseni，列出有出处的标本照片和相关修订。用 fulltext 定位鉴别段落，再用 matrix 比较同一性别和虫态的记录。

### 数据与隐私

`rank_image` 使用本机文件绝对路径。插件在本机处理图片，聊天客户端对附件的处理由宿主决定。联网工具会把学名、关键词、国家代码等发给相关服务。未发表的标本记录和敏感地点请勿放入检索词。本机图库写入 `library.sqlite`，不会随 Git 提交。

## English quick start

Use 64-bit Python 3.11+ on Windows. Clone this repository at tag `v1.0.0` or extract its source archive. In a virtual environment run `python -m pip install -r requirements.txt`, then `python download_models.py` and `python smoke_test.py --vision`. Run `python install.py codex` or `python install.py dsh` and restart your client. The Harness Web profile needs the DSH MCP client package.

Use `rank_image` with an absolute image path for offline ranking. Other tools can query external services using scientific names and search terms. Scores are ranking signals. Check diagnostic traits and primary references before assigning a species. See [third-party notices](NOTICE.md).
