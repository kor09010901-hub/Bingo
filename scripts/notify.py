#!/usr/bin/env python3
"""TASKS.md を読んで、未完了があるときだけスマホに通知する（ntfy 使用・無料・アカウント不要）。

使い方:
  python3 scripts/notify.py --dry-run   # 送らずに内容だけ表示
  python3 scripts/notify.py             # 実際に送る

必要な環境変数:
  NTFY_TOPIC  自分だけの合言葉（推測されない長いランダム文字列にする）
"""
import os
import sys
import urllib.request

TASKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "TASKS.md")
SECTIONS = {"やってる途中": "途中", "まだやってない": "放置"}


def collect(path):
    items, label = [], None
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                label = next((v for k, v in SECTIONS.items() if k in line), None)
            elif label and line.lstrip().startswith("- [ ]"):
                items.append(f"[{label}] {line.lstrip()[5:].strip()}")
    return items


def main():
    items = collect(TASKS)
    if not items:
        print("未完了なし。通知しません。")
        return 0
    text = "\n".join(items[:10])
    if len(items) > 10:
        text += f"\n…ほか{len(items) - 10}件"
    if "--dry-run" in sys.argv:
        print(text)
        return 0
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        print("NTFY_TOPIC が未設定です。", file=sys.stderr)
        return 1
    req = urllib.request.Request(
        f"https://ntfy.sh/{topic}",
        data=text.encode("utf-8"),
        headers={"Title": "Unfinished tasks", "Tags": "memo"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        print("送信しました:", r.status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
