#!/usr/bin/env python3
"""把 Traefik 的 JSON 访问日志压缩为便于比较的列。"""
import json
import sys

print(f"{'CLIENT':>6} {'ORIGIN':>6} {'ms':>8}  {'ROUTER':<25} {'SERVICE':<16} PATH")
for line in sys.stdin:
    try:
        entry = json.loads(line)
    except ValueError:
        continue
    if not isinstance(entry, dict) or "DownstreamStatus" not in entry:
        continue
    path = entry.get("RequestPath", "-").split("?", 1)[0]
    print(f"{entry['DownstreamStatus']:>6} {entry.get('OriginStatus', '-'):>6} "
          f"{entry.get('Duration', 0) / 1e6:>8.2f}  "
          f"{entry.get('RouterName', '-'):<25} {entry.get('ServiceName', '-'):<16} {path}")
