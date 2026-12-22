"""筋トレVlog ショート動画エージェント（第1段階: 構成案まで）

使い方:  python -m agent.main <素材フォルダ> [--memo "今日は脚の日"]

流れ:
  ② 解析（動き・音量・文字起こし・静止画）
  ③ Claudeが編集プランを作る
  ⑤ 自動チェック → 問題があれば具体的な直し指示を付けてやり直し（最大N回）
  結果を「出力」フォルダに保存（plan.md を読んで確認）
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SETTINGS = {
    "min_seconds": 15,
    "max_seconds": 60,
    "target_seconds": 40,
    "min_clip_seconds": 0.8,
    "max_clip_seconds": 8,
    "max_hook_seconds": 3,
    "max_telop_chars": 18,
    "max_frames": 60,
    "max_attempts": 3,
    "whisper_model": "small",
    "creator_note": "",
}


def load_settings() -> dict:
    settings = dict(DEFAULT_SETTINGS)
    path = ROOT / "settings.json"
    if path.exists():
        settings.update(json.loads(path.read_text(encoding="utf-8")))
    return settings


def run_plan_loop(client, analyses, frames, settings, log):
    """編集プランのループ。返り値は (状態, プラン, 残った問題)。

    状態: accepted（合格） / blocked（素材から作れない） / exhausted（回数切れ・同じ問題の繰り返し）
    """
    from .plan import build_first_message, defects_message, request_plan
    from .validate import check_plan

    messages = [{"role": "user", "content": build_first_message(analyses, frames, settings)}]
    plan, defects, previous = None, [], None
    for attempt in range(1, settings["max_attempts"] + 1):
        print(f"\n③ 編集プランを作成中（{attempt}回目）… 1〜3分かかります")
        plan, content = request_plan(client, messages)
        if plan.get("status") == "blocked":
            log.append({"attempt": attempt, "result": "blocked", "reason": plan.get("blocked_reason")})
            return "blocked", plan, []

        defects = check_plan(plan, analyses, settings)
        log.append({"attempt": attempt, "defects": defects})
        if not defects:
            print("⑤ 自動チェック: 合格")
            return "accepted", plan, []

        print(f"⑤ 自動チェック: {len(defects)}件の問題 → 直し指示を付けてやり直します")
        for d in defects:
            print(f"   - {d}")
        if previous is not None and set(defects) == set(previous):
            print("   同じ問題が続いたので、ここで止めます")
            break
        previous = defects
        messages.append({"role": "assistant", "content": content})
        messages.append({"role": "user", "content": defects_message(defects)})
    return "exhausted", plan, defects


def fmt(t: float) -> str:
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


ROLE_LABEL = {"hook": "つかみ", "exercise": "種目", "last_rep": "ラストレップ", "talk": "トーク", "ending": "締め"}
STATUS_LABEL = {
    "accepted": "✅ 合格（自動チェックを通過）",
    "blocked": "⛔ 作成できず（素材の問題）",
    "exhausted": "⚠️ 未完成（問題が残っています。下の一覧を確認してください）",
}


def write_report(out_dir: Path, status: str, plan: dict, remaining: list[str], analyses: list[dict]) -> Path:
    lines = [f"# 編集プラン: {plan.get('theme') or '（テーマ未設定）'}", "", f"**状態**: {STATUS_LABEL[status]}", ""]
    if status == "blocked":
        lines += [f"理由: {plan.get('blocked_reason')}", ""]
    if remaining:
        lines += ["## 残っている問題"] + [f"- {d}" for d in remaining] + [""]

    clips = plan.get("clips", [])
    if clips:
        total = sum(c["end"] - c["start"] for c in clips)
        lines += [f"## カット構成（合計 {total:.1f}秒）", "",
                  "| # | 役割 | 素材 | 範囲 | 秒 | テロップ | 理由 |", "|---|---|---|---|---|---|---|"]
        for i, c in enumerate(clips, 1):
            lines.append(
                f"| {i} | {ROLE_LABEL.get(c['role'], c['role'])} | {c['source']} | "
                f"{fmt(c['start'])}〜{fmt(c['end'])} | {c['end'] - c['start']:.1f} | "
                f"{c['telop'] or '—'} | {c['reason']} |")
        lines.append("")

    if plan.get("title_candidates"):
        lines += ["## タイトル案"] + [f"{i}. {t}" for i, t in enumerate(plan["title_candidates"], 1)] + [""]
    if plan.get("caption"):
        lines += ["## キャプション（コピペ用）", "", "```", plan["caption"], " ".join(plan.get("hashtags", [])), "```", ""]
    bgm = plan.get("bgm") or {}
    if bgm:
        lines += ["## BGMの方向性", f"- 雰囲気: {bgm.get('mood')}", f"- テンポ: {bgm.get('bpm_range')}",
                  f"- メモ: {bgm.get('note')}", ""]
    if plan.get("advice_for_next_shoot"):
        lines += ["## 次の撮影へのアドバイス", plan["advice_for_next_shoot"], ""]
    lines += ["## 使った素材"] + [
        f"- {a['file']}（{a['duration']:.0f}秒・{a['orientation']}撮り・喋り{len(a['transcript'])}か所）"
        for a in analyses]

    report = out_dir / "plan.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="筋トレVlogの素材からショート動画の編集プランを作ります")
    parser.add_argument("folder", help="撮影素材が入ったフォルダ")
    parser.add_argument("--memo", default="", help="AIに伝えたいこと（例: 今日は脚の日。最後にPR更新）")
    parser.add_argument("--analyze-only", action="store_true", help="解析だけ行い、AIは呼ばない（動作確認用）")
    args = parser.parse_args(argv)

    folder = Path(args.folder).expanduser().resolve()
    if not folder.is_dir():
        print(f"フォルダが見つかりません: {folder}")
        return 1
    settings = load_settings()
    if args.memo:
        settings["creator_note"] = args.memo

    from .analyze import analyze_video, find_videos, pick_frames

    videos = find_videos(folder)
    if not videos:
        print(f"動画ファイル（mp4, mov など）が見つかりません: {folder}")
        return 1
    print(f"② 素材を解析します（{len(videos)}本）")
    work_dir = folder / ".shorts_work"
    analyses = [analyze_video(v, work_dir, settings) for v in videos]
    frames = pick_frames(analyses, settings["max_frames"])
    print(f"   静止画 {sum(len(f) for f in frames.values())}枚を用意しました")

    out_dir = ROOT / "出力" / f"{datetime.now():%Y%m%d_%H%M}_{folder.name}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "analysis.json").write_text(
        json.dumps(analyses, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.analyze_only:
        print(f"\n解析のみ完了: {out_dir / 'analysis.json'}")
        return 0

    import anthropic
    from .plan import PlanError

    log: list[dict] = []
    try:
        client = anthropic.Anthropic()
        status, plan, remaining = run_plan_loop(client, analyses, frames, settings, log)
    except PlanError as e:
        print(f"\n止まりました: {e}")
        return 1
    except anthropic.AuthenticationError:
        print("\nAPIキーが正しくありません。README の「APIキーの設定」を確認してください。")
        return 1
    except anthropic.APIConnectionError:
        print("\nインターネットに接続できません。接続を確認してもう一度実行してください。")
        return 1
    except anthropic.APIStatusError as e:
        print(f"\nAIサービスでエラーが起きました（{e.status_code}）: {e.message}")
        return 1
    except anthropic.AnthropicError as e:
        print(f"\nAIに接続できませんでした。APIキーが設定されているか確認してください。\n詳細: {e}")
        return 1

    (out_dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "run_log.json").write_text(
        json.dumps({"status": status, "attempts": log, "settings": settings}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    report = write_report(out_dir, status, plan, remaining, analyses)
    print(f"\n{STATUS_LABEL[status]}\n結果: {report}")
    return 0 if status == "accepted" else 2


if __name__ == "__main__":
    sys.exit(main())
