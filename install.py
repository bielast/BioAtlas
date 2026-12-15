"""Register the local MCP server on this Windows account."""
from pathlib import Path
import datetime, json, shutil, subprocess, sys
home=Path.home()
server=Path(__file__).resolve().with_name("server.py")
args=["-B","-X","utf8",str(server)]
stamp=datetime.datetime.now().strftime("%Y%m%d%H%M%S")
def backup(p):
    if p.exists(): shutil.copy2(p,p.with_name(p.name+".before-bioatlas-"+stamp))
def codex():
    exe=shutil.which("codex.exe") or shutil.which("codex")
    if not exe: raise RuntimeError("Codex CLI not found")
    config=home/".codex"/"config.toml"
    import tomllib
    current=tomllib.loads(config.read_text("utf-8-sig")).get("mcp_servers",{}).get("bioatlas") if config.exists() else None
    if current:
        if current.get("command")==sys.executable and current.get("args")==args:return
        raise RuntimeError("Existing bioatlas entry differs. Check codex mcp get bioatlas.")
    backup(config)
    subprocess.run([exe,"mcp","add","bioatlas","--",sys.executable,*args],check=True)
def dsh():
    p=home/".dsh"/"profiles"/"web"/"cordis.patch.yml"
    old=p.read_text("utf-8-sig")
    if not (p.parents[1]/"node_modules/@deepseek-ai/dsh-mcp-client/package.json").exists():
        raise RuntimeError("Missing @deepseek-ai/dsh-mcp-client")
    block="""# BEGIN BioAtlas
- insert:
    - id: mcp-bioatlas
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: bioatlas
        transport: stdio
        command: %s
        args: %s
        toolCallTimeoutMs: 90000
# END BioAtlas
"""%(json.dumps(sys.executable,ensure_ascii=False),json.dumps(args,ensure_ascii=False))
    if block in old:return
    if "bioatlas" in old.lower() or any(line.strip()=="[]" for line in old.splitlines()):
        raise RuntimeError("Inspect existing profile patch before merging")
    backup(p)
    with p.open("a",encoding="utf8") as f:f.write("\n"+block)
if __name__=="__main__":
    import requests,torch,PIL,pymupdf,timm,safetensors,numpy
    if not server.with_name("inat.pt").is_file():raise FileNotFoundError("inat.pt")
    for asset in ('huge.safetensors','huge.npy','huge.npz','bioclip.safetensors','species.npy','taxonomy.npz','references.npz','dino.safetensors'):
        if not server.with_name(asset).is_file():raise FileNotFoundError(asset)
    from gallery import gallery
    if not server.with_name('library.sqlite').exists():
        print(gallery('index',manifest=str(server.with_name('USNM.csv'))))
    for fn in (codex,dsh):
        if not sys.argv[1:] or fn.__name__ in sys.argv[1:]:
            fn()
            print(fn.__name__,"registered")
