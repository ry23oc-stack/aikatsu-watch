# アイカツ！ウォッチ

オールアイカツ！公式ポータル（https://www.aikatsu.net/portal/topics/ ）のトピックスを1時間ごとに集めて、
本文から「受付期間」「予約締切」「入金期間」などを読み取り、締切が近づくとスマホに通知します。
公式Xの投稿は、スマホから登録フォームで追加できます。

## しくみ

- **GitHub Actions** が毎時、公式サイトの新着を確認（無料）
- 新着記事 → ntfy に「新着」通知
- 締切の **7日前・3日前・前日・3時間前** → ntfy にリマインド通知（同じ段階は1回だけ）
- 一覧ページ（**GitHub Pages**）をスマホのホーム画面に追加してアプリのように使える
- 公式Xで見つけた情報は「＋ Xの投稿を登録」から追加 → 一覧と通知の対象になる

## セットアップ（初回だけ・約15分）

### 1. スマホに ntfy を入れる
1. App Store / Google Play で「ntfy」をインストール
2. 「＋」→ トピック名を入力して購読
   - トピック名は誰でも購読できるので、**推測されにくい名前**にする（例：`aikatsu-7f3k9q2m`）

### 2. GitHub にリポジトリを作る
1. https://github.com/new で新しいリポジトリを作成
   - 名前：`aikatsu-watch`（なんでもOK）
   - **Public**（無料で Pages を使うため）
2. 「uploading an existing file」から、この `aikatsu-watch` フォルダの中身を**すべてドラッグ＆ドロップ**してコミット
   - `.github` フォルダも必ず含める（エクスプローラーで隠れている場合は「表示 → 隠しファイル」をオン）

### 3. 通知先を登録
リポジトリの **Settings → Secrets and variables → Actions → New repository secret**
- Name：`NTFY_TOPIC`
- Secret：手順1で決めたトピック名

### 4. 書き込みを許可
**Settings → Actions → General → Workflow permissions** を「**Read and write permissions**」にして Save

### 5. 一覧ページを公開
**Settings → Pages** → Source「Deploy from a branch」、Branch「main」フォルダ「**/docs**」→ Save
数分後に `https://<ユーザー名>.github.io/aikatsu-watch/` で見られます。

### 6. 動作確認
**Actions → collect → Run workflow** で手動実行。緑のチェックになればOK。
スマホで一覧ページを開き、共有メニューから「**ホーム画面に追加**」。

## 公式Xの投稿を登録する
1. Xで投稿の「共有 → リンクをコピー」
2. 一覧ページの「＋ Xの投稿を登録」→ GitHub のフォームに URL・タイトル・締切日時を入力して送信
3. 1〜2分で一覧に載り、締切リマインドの対象になります（Issue は自動で閉じます）

※ GitHub アプリまたはブラウザで GitHub にログインしておく必要があります。リポジトリの持ち主の登録だけが反映されます。

## 調整したいとき（`collector/collect.py` 上部）
| 設定 | 意味 | 既定 |
|---|---|---|
| `STAGES` | リマインドのタイミング | 7日前・3日前・前日・3時間前 |
| `NOTIFY_KINDS` | 通知する締切の種類 | 締切・受付・入金・販売・期限（「開催」終了日は通知しない） |
| `LIST_PAGES` | 一覧を何ページ見るか | 3（36件） |

収集間隔は `.github/workflows/collect.yml` の `cron`（既定：毎時7分）。

## 注意
- 締切は本文の文章から自動で読み取っています。書き方によっては拾えない・ずれることがあるので、
  大事なものはカードをタップして公式ページで確認してください。リマインド通知には読み取った元の文も載ります。
- プレミアムバンダイ等の販売ページ側にだけ書かれた締切は拾えません。気になるものは「Xの投稿を登録」と同じフォームで、販売ページのURLを登録できます。
- GitHub の定期実行は混雑時に数分〜十数分遅れることがあります。
