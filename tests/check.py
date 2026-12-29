"""离线检查 Markdown 相对链接、代码块、本地实验文件及路由配置与练习页一致性。"""
import ast
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit


def section_block(text, indent, key):
    """提取指定缩进层级的 YAML 子块（仅标准库，不依赖 PyYAML）。"""
    lines = text.splitlines()
    header = " " * indent + f"{key}:"
    for index, line in enumerate(lines):
        if line == header:
            collected = []
            for child in lines[index + 1:]:
                stripped = child.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                if len(child) - len(child.lstrip(" ")) <= indent:
                    break
                collected.append(child)
            return "\n".join(collected)
    raise AssertionError(f"找不到 YAML 段：{key}")


def parse_compose_routes(path):
    text = path.read_text(encoding="utf-8")
    routers_text = section_block(text, 2, "routers")
    middlewares_text = section_block(text, 2, "middlewares")
    services_text = section_block(text, 2, "services")

    def router_int(name, field):
        block = section_block(routers_text, 4, name)
        match = re.search(rf"^\s+{re.escape(field)}:\s*(\d+)\s*$", block, re.M)
        if not match:
            raise AssertionError(f"routes.yaml 缺少 {name}.{field}")
        return int(match.group(1))

    api_block = section_block(routers_text, 4, "api")
    host_match = re.search(r"Host\(`([^`]+)`\)", api_block)
    if not host_match:
        raise AssertionError("routes.yaml 缺少 api Host 规则")

    strip_block = section_block(middlewares_text, 4, "strip-api")
    prefix_match = re.search(r'prefixes:\s*\["([^"]+)"\]', strip_block)
    if not prefix_match:
        raise AssertionError("routes.yaml 缺少 strip-api.prefixes")

    header_block = section_block(middlewares_text, 4, "mark-route")
    header_match = re.search(r"^\s+(X-[A-Za-z0-9-]+):\s*(\S+)\s*$", header_block, re.M)
    if not header_match:
        raise AssertionError("routes.yaml 缺少 mark-route.customResponseHeaders")

    rate_block = section_block(middlewares_text, 4, "slow-down")
    avg_match = re.search(r"^\s+average:\s*(\d+)\s*$", rate_block, re.M)
    period_match = re.search(r"^\s+period:\s*(\d+)([smh])\s*$", rate_block, re.M)
    burst_match = re.search(r"^\s+burst:\s*(\d+)\s*$", rate_block, re.M)
    if not (avg_match and period_match and burst_match):
        raise AssertionError("routes.yaml 缺少 slow-down.rateLimit 参数")

    rollout_block = section_block(services_text, 4, "rollout")
    weights = {
        name: int(weight)
        for name, weight in re.findall(r"name:\s*(\w+),\s*weight:\s*(\d+)", rollout_block)
    }
    if set(weights) != {"blue", "green"}:
        raise AssertionError(f"routes.yaml rollout 权重异常：{weights}")

    preview_block = section_block(routers_text, 4, "preview")
    preview_hdr = re.search(r"Header\(`([^`]+)`,\s*`([^`]+)`\)", preview_block)
    if not preview_hdr:
        raise AssertionError("routes.yaml 缺少 preview Header 规则")

    return {
        "host": host_match.group(1),
        "api_priority": router_int("api", "priority"),
        "preview_priority": router_int("preview", "priority"),
        "preview_header_name": preview_hdr.group(1),
        "preview_header_value": preview_hdr.group(2),
        "strip_prefix": prefix_match.group(1),
        "route_header_name": header_match.group(1),
        "route_header_value": header_match.group(2),
        "rate_average": int(avg_match.group(1)),
        "rate_period_value": int(period_match.group(1)),
        "rate_period_unit": period_match.group(2),
        "rate_burst": int(burst_match.group(1)),
        "weights": weights,
    }


def parse_k8s_route(path):
    text = path.read_text(encoding="utf-8")
    host_match = re.search(r'hostnames:\s*\["([^"]+)"\]', text)
    if not host_match:
        raise AssertionError("route.yaml 缺少 hostnames")
    header_match = re.search(r"\{name:\s*(X-[A-Za-z0-9-]+),\s*value:\s*([^}\s]+)\}", text)
    if not header_match:
        raise AssertionError("route.yaml 缺少 ResponseHeaderModifier")
    preview_match = re.search(
        r"\{type:\s*Exact,\s*name:\s*(X-[A-Za-z0-9-]+),\s*value:\s*([^}\s]+)\}", text
    )
    if not preview_match:
        raise AssertionError("route.yaml 缺少 preview header 匹配")
    weights = {
        name.removeprefix("shop-"): int(weight)
        for name, weight in re.findall(
            r"\{name:\s*(shop-(?:blue|green)),\s*port:\s*\d+,\s*weight:\s*(\d+)\}", text
        )
    }
    if set(weights) != {"blue", "green"}:
        raise AssertionError(f"route.yaml 分流权重异常：{weights}")
    return {
        "host": host_match.group(1),
        "route_header_name": header_match.group(1),
        "route_header_value": header_match.group(2),
        "preview_header_name": preview_match.group(1),
        "preview_header_value": preview_match.group(2),
        "weights": weights,
    }


def check_sync(root):
    compose = parse_compose_routes(root / "labs/compose/dynamic/routes.yaml")
    k8s = parse_k8s_route(root / "labs/kubernetes/route.yaml")
    problems = []

    if compose["host"] != k8s["host"]:
        problems.append(f"域名不一致：Compose={compose['host']}，K8s={k8s['host']}")
    if (compose["route_header_name"], compose["route_header_value"]) != (
        k8s["route_header_name"],
        k8s["route_header_value"],
    ):
        problems.append("Compose 与 K8s 的响应头 X-Lab-Route 不一致")
    if (compose["preview_header_name"], compose["preview_header_value"]) != (
        k8s["preview_header_name"],
        k8s["preview_header_value"],
    ):
        problems.append("Compose 与 K8s 的预览请求头不一致")
    if compose["weights"] != k8s["weights"]:
        problems.append(f"权重不一致：Compose={compose['weights']}，K8s={k8s['weights']}")
    if compose["preview_priority"] <= compose["api_priority"]:
        problems.append("preview 的优先级必须高于 api")

    doc_delivery = (root / "docs/02-delivery.md").read_text(encoding="utf-8")
    period = f"{compose['rate_period_value']}{compose['rate_period_unit']}"
    expected_snippets = [
        f"优先级 {compose['api_priority']} 和 {compose['preview_priority']}",
        f"{{name: blue, weight: {compose['weights']['blue']}}}",
        f"{{name: green, weight: {compose['weights']['green']}}}",
        f"`average: {compose['rate_average']}`",
        f"`period: {period}`",
        f"`burst: {compose['rate_burst']}`",
    ]
    for snippet in expected_snippets:
        if snippet not in doc_delivery:
            problems.append(f"docs/02-delivery.md 未同步：{snippet}")

    payload = json.dumps({"compose": compose, "k8s": k8s}, ensure_ascii=False)
    js = r"""
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const { compose, k8s } = JSON.parse(fs.readFileSync(0, "utf8"));
const html = fs.readFileSync("playground/index.html", "utf8");
const source = html.match(/<script id="engine">([\s\S]*?)<\/script>/)[1];
const predict = vm.runInNewContext(source + "\npredict");
const base = { host: compose.host, path: compose.strip_prefix + "/orders?id=42", scheme: "http", preview: "" };

const apiRes = predict({ ...base, mode: "compose" });
assert.equal(apiRes.steps[1], "api");
assert.equal(apiRes.steps[3], "blue");
assert.equal(apiRes.upstream, "/orders?id=42");
assert.equal(apiRes.detail, `X-Forwarded-Prefix: ${compose.strip_prefix}`);

const prevRes = predict({ ...base, mode: "compose", preview: compose.preview_header_value });
assert.equal(prevRes.steps[1], "preview");
assert.equal(prevRes.steps[3], "green");
assert.ok(prevRes.reason.includes(`优先级 ${compose.preview_priority} 高于 api 的 ${compose.api_priority}`),
  `preview 说明未匹配优先级：${prevRes.reason}`);

const k8sPrev = predict({ ...base, mode: "k8s", preview: k8s.preview_header_value });
assert.equal(k8sPrev.steps[3], "shop-green");
assert.equal(k8sPrev.detail, `${k8s.route_header_name}: ${k8s.route_header_value}`);
assert.equal(k8sPrev.upstream, "/orders?id=42");

const b = compose.weights.blue, g = compose.weights.green;
const ratio = `${b} ∶ ${g}`;
const expectedBlue = Math.round(20 * b / (b + g));
const expectedGreen = 20 - expectedBlue;
for (const mode of ["compose", "k8s"]) {
  const splitRes = predict({ ...base, mode, path: "/split" });
  assert.equal(splitRes.steps[3], ratio);
  assert.ok(splitRes.reason.includes(`权重 ${b} 和 ${g}`), `split 说明未匹配权重：${splitRes.reason}`);
  assert.equal(splitRes.detail, `blue ${expectedBlue}  /  green ${expectedGreen}`);
}

const unitText = { s: "秒", m: "分钟", h: "小时" }[compose.rate_period_unit];
const limitRes = predict({ ...base, mode: "compose", path: "/limited" });
assert.equal(limitRes.detail, `${compose.rate_average} / ${compose.rate_period_value} ${compose.rate_period_unit}`);
assert.ok(limitRes.reason.includes(`等待约 ${compose.rate_period_value} ${unitText}`),
  `limited 说明未匹配周期：${limitRes.reason}`);
"""
    proc = subprocess.run(["node", "-e", js], input=payload, text=True, cwd=root, capture_output=True)
    if proc.returncode != 0:
        problems.append(f"playground/index.html 与路由配置不一致：\n{proc.stderr.strip()}")
    return problems


def main():
    root = Path(__file__).resolve().parents[1]
    problems = []
    for folder in ("tests", "scripts"):
        for source in (root / folder).glob("*.py"):
            ast.parse(source.read_text(encoding="utf-8"), filename=str(source))

    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
    for name in tracked:
        if name.startswith((".lab/", ".env")) or re.search(
            r"(\.key|\.crt|\.pem|kubeconfig|acme\.json)$", name
        ):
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

    try:
        problems.extend(check_sync(root))
    except AssertionError as exc:
        problems.append(str(exc))

    if problems:
        sys.exit("\n".join(problems))
    print(f"✓ Python 语法、Git 文件清单、{links} 条本地文档链接及路由/练习页/文档一致性")


if __name__ == "__main__":
    main()
