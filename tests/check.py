"""离线检查 Markdown 相对链接、代码块和本地实验文件。"""
import ast
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

root = Path(__file__).resolve().parents[1]
problems = []
for folder in ("tests", "scripts"):
    for source in (root / folder).glob("*.py"):
        ast.parse(source.read_text(encoding="utf-8"), filename=str(source))

tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
for name in tracked:
    if name.startswith((".lab/", ".env")) or re.search(r"(\.key|\.crt|\.pem|kubeconfig|acme\.json)$", name):
        problems.append(f"本地文件不应入库：{name}")

links = 0
for path in root.rglob("*.md"):
    if any(p in path.parts for p in (".git", ".lab", "node_modules")):
        continue
    fenced = False
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        for target in re.findall(r"\[[^\]]*\]\(([^)\s]+)\)", line):
            ref = urlsplit(target)
            if ref.scheme or not ref.path:
                continue
            links += 1
            link = (path.parent / unquote(ref.path)).resolve()
            if root not in link.parents or not link.exists():
                problems.append(f"{path.relative_to(root)}:{line_no} 找不到 {target}")
    if fenced:
        problems.append(f"{path.name} 存在未闭合代码块")
if problems:
    sys.exit("\n".join(problems))
print(f"✓ Python 语法、Git 文件清单与 {links} 条本地文档链接")
