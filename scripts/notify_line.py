#!/usr/bin/env python3
"""TASKS.md を読んで、未完了があるときだけ LINE に通知する。

使い方:
  python3 scripts/notify_line.py --dry-run   # 送らずに内容だけ表示
  python3 scripts/notify_line.py             # 実際に送る

必要な環境変数:
  LINE_USER_ID  通知を受け取る自分の LINE ユーザーID
アクセストークンは環境側（プロキシ）が自動で付けるので、ここには書かない。
"""
import json
import os
import sys
import urllib.request

TASKS = os.path.join(os.path.dirname(__file__), "..", "TASKS.md")
SECTIONS = {"やってる途中": "🔄 途中", "まだやってない": "📋 放置"}


def collect(path):
    items, label = [], None
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                label = next((v for k, v in SECTIONS.items() if k in line), None)
            elif label and line.lstrip().startswith("- [ ]"):
                items.append(f"{label}: {line.lstrip()[5:].strip()}")
    return items


def main():
    items = collect(TASKS)
    if not items:
        print("未完了なし。通知しません。")
        return 0
    text = "未完了のタスク\n" + "\n".join(items[:10])
    if len(items) > 10:
        text += f"\n…ほか{len(items) - 10}件"
    if "--dry-run" in sys.argv:
        print(text)
        return 0
    user_id = os.environ.get("LINE_USER_ID")
    if not user_id:
        print("LINE_USER_ID が未設定です。", file=sys.stderr)
        return 1
    body = json.dumps({"to": user_id, "messages": [{"type": "text", "text": text}]}).encode()
    req = urllib.request.Request(
        "https://api.line.me/v2/bot/message/push",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ.get("LINE_CHANNEL_TOKEN", "placeholder"),
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        print("送信しました:", r.status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
