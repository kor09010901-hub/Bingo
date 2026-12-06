# スマホ通知の準備（ntfy・完全無料・ボット不要）

日本時間 9〜21 時の毎時、未完了タスクがあるときだけスマホに通知が届く。AI は使わない。

## 1. スマホにアプリを入れる
App Store / Google Play で **ntfy** を検索して入れる。アカウント登録は不要。

## 2. 合言葉（トピック名）を決める
推測されない長いランダムな文字列にする。例: `bingo-tasks-k8x2q9m4v7`（これはそのまま使わず、自分で作る）。
合言葉を知っている人は誰でも通知を読めるので、他人には教えない。

アプリで「+」→ その合言葉を入力して登録（Subscribe）。

## 3. GitHub に登録する（自分でやる）
リポジトリの Settings → Secrets and variables → Actions → New repository secret
- 名前: `NTFY_TOPIC`
- 値: 手順2で決めた合言葉

## 4. main ブランチに入れる
定期実行は main にあるファイルだけが動く。Claude に「PR作って」と言って、GitHub 上でマージする。

## 5. 動作確認
GitHub の Actions タブ → 「Task reminder」→ Run workflow で、すぐ試せる。

## 費用
GitHub Actions の無料枠と ntfy の無料版で足りる。お金はかからない。
