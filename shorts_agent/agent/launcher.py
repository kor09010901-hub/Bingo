"""run.bat から呼ばれる入口。素材フォルダとメモを日本語で聞いてから main を実行する。"""

from __future__ import annotations

import os
import subprocess
import sys

from . import main as main_module


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip().strip('"')
    except EOFError:
        return ""


def setup_key() -> int:
    """APIキーを Windows のユーザー環境変数に保存する。"""
    print("Anthropic の APIキー（sk-ant- で始まる文字列）を貼り付けて Enter を押してください。")
    print("（画面に表示されたキーは、他の人に見せないでください）")
    key = ask("> ")
    if not key.startswith("sk-ant-"):
        print("sk-ant- で始まっていません。キーをもう一度確認してください。")
        return 1
    if os.name == "nt":
        subprocess.run(["setx", "ANTHROPIC_API_KEY", key], check=True, capture_output=True)
        print("保存しました。この画面を閉じてから、run.bat を使ってください。")
    else:
        print("Windows以外では、環境変数 ANTHROPIC_API_KEY を自分で設定してください。")
    return 0


def run() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    if args and args[0] == "--setup-key":
        return setup_key()

    folder = args[0] if args else ""
    if not folder:
        print("撮影素材が入ったフォルダを、この画面にドラッグ＆ドロップして Enter を押してください。")
        folder = ask("> ")
    if not folder:
        print("フォルダが指定されませんでした。")
        return 1
    print("\nAIに伝えたいことがあれば入力してください（例: 今日は脚の日。最後にスクワットPR更新）")
    print("なければそのまま Enter。")
    memo = ask("> ")
    print()
    return main_module.main([folder] + (["--memo", memo] if memo else []))


if __name__ == "__main__":
    sys.exit(run())
