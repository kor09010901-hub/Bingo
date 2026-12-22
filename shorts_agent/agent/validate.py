"""⑤ 自動チェック: 編集プランが「完成の定義」を満たしているかを機械的に確かめる。

合否はAI自身ではなく、ここで決める。問題は「具体的な直し指示」として返す。
"""

from __future__ import annotations


def _fmt(t: float) -> str:
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


def check_plan(plan: dict, analyses: list[dict], settings: dict) -> list[str]:
    defects: list[str] = []
    if plan.get("status") == "blocked":
        return defects

    durations = {a["file"]: a["duration"] for a in analyses}
    clips = plan.get("clips", [])
    if not clips:
        return ["クリップが1つもありません"]

    total = 0.0
    for i, c in enumerate(clips, 1):
        name = f"{i}番目のクリップ（{c.get('source')} {_fmt(c.get('start', 0))}〜{_fmt(c.get('end', 0))}）"
        src = c.get("source")
        if src not in durations:
            defects.append(f"{name}: 素材「{src}」は存在しません。使えるのは {', '.join(durations)} です")
            continue
        start, end = float(c["start"]), float(c["end"])
        if start < 0 or end > durations[src] + 0.05:
            defects.append(f"{name}: 素材の長さ（{durations[src]:.1f}秒）の範囲外です")
        if end <= start:
            defects.append(f"{name}: 終わりが始まりより前になっています")
            continue
        length = end - start
        total += length
        if length < settings["min_clip_seconds"]:
            defects.append(f"{name}: {length:.1f}秒は短すぎます（{settings['min_clip_seconds']}秒以上）")
        if length > settings["max_clip_seconds"]:
            defects.append(f"{name}: {length:.1f}秒は長すぎます（{settings['max_clip_seconds']}秒以内に分割か短縮）")
        if len(c.get("telop", "")) > settings["max_telop_chars"]:
            defects.append(f"{name}: テロップ「{c['telop']}」が長すぎます（{settings['max_telop_chars']}文字以内）")

    by_source: dict[str, list[tuple[float, float, int]]] = {}
    for i, c in enumerate(clips, 1):
        by_source.setdefault(c.get("source"), []).append((float(c["start"]), float(c["end"]), i))
    for src, ranges in by_source.items():
        ranges.sort()
        for (s1, e1, i1), (s2, e2, i2) in zip(ranges, ranges[1:]):
            if s2 < e1 - 0.05:
                defects.append(f"{i1}番目と{i2}番目のクリップが {src} の同じ部分を重複して使っています")

    if total < settings["min_seconds"]:
        defects.append(f"合計 {total:.1f}秒 は短すぎます（{settings['min_seconds']}秒以上）")
    if total > settings["max_seconds"]:
        defects.append(f"合計 {total:.1f}秒 は長すぎます（{settings['max_seconds']}秒以内）")

    first = clips[0]
    if first.get("role") != "hook":
        defects.append("最初のクリップは role=hook にしてください")
    elif float(first["end"]) - float(first["start"]) > settings["max_hook_seconds"]:
        defects.append(f"最初のフック（hook）は {settings['max_hook_seconds']}秒以内にしてください")

    titles = plan.get("title_candidates", [])
    if len(titles) < 3:
        defects.append("タイトル案を3つ出してください")
    tags = plan.get("hashtags", [])
    if not (3 <= len(tags) <= 10):
        defects.append(f"ハッシュタグは3〜10個にしてください（今は{len(tags)}個）")
    bad = [t for t in tags if not t.startswith("#") or " " in t]
    if bad:
        defects.append(f"ハッシュタグは「#」で始め、空白を入れないでください: {', '.join(bad)}")
    if len(plan.get("caption", "")) > 2000:
        defects.append("キャプションが長すぎます（2000文字以内）")
    return defects
