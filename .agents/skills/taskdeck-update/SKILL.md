---
name: taskdeck-update
description: TaskDeck（単一HTMLタスク管理アプリ `index.html`）の機能追加・不具合修正・バージョン更新・自動検証を行う際の標準ワークフロー。`index.html` を編集するときは必ずこのスキルを使用する。
---

# TaskDeck 改修スキル（taskdeck-update）

## 1. 事前確認
1. ルートの `GEMINI.md` の不変条件と地雷リストを確認する。
2. 変更箇所の前後と関連関数を `docs/architecture.md` と `index.html` から特定する。
3. 既存の保存データ（JSON / localStorage / IndexedDB）との後方互換性に影響しないか確認する。

## 2. 実装ルール
- **単一HTML完結**: 外部CDN・外部JS/CSSを追加せず、`index.html` 内で完結させる。
- **Undo/保存フック**: データを変更する操作には必ず `pushUndo()` と `markDirty()` を入れる。UI設定変更には `savePrefs()` を入れる。
- **CSS競合回避**: 選択状態のクラスに `.sel` を使わない（`.card-selected` 等を使用）。
- **日付・IME安全**: 日付はローカル時刻ヘルパー（`todayStr`, `addDays`, `getMondayOf`）のみ使用し、Enterキー処理では必ず IME 変換中（`e.isComposing || e.keyCode === 229`）をガードする。
- **最小差分編集**: 無関係な関数やスタイルを壊さず、対象箇所をピンポイントに編集する。

## 3. バージョン更新（必須・全9箇所＋日付）
機能変更・不具合修正を行ったら、マイナーバージョン（例: `v12.34` → `v12.35`）を上げ、以下の **全9箇所** を必ず同期させる：

1. `<title>TaskDeck vX.Y ...`
2. メニュー内 `更新履歴 (v1〜vX.Y)・最新版へ更新`
3. `#mbHint` の初期テキスト `TaskDeck vX.Y`
4. `#verBadge` のテキスト `vX.Y`
5. `#mLog` 見出し `更新履歴 (v1〜vX.Y)`
6. `#updCurVer` のテキスト `vX.Y`
7. `#mAbout` 内の `TaskDeck vX.Y`（必要に応じてリリース日も更新）
8. `<script>` 内 `const APP_VERSION = 'vX.Y';`
9. `<script>` 内 `const APP_CHANGELOG = [` の**先頭要素**に `{ version:'vX.Y', date:'YYYY-MM-DD', items:[...] }` を追加

## 4. 自動検証（必須）
編集後、必ず以下のスクリプトを実行し、終了コード `0`（`ALL CHECKS PASSED`）を確認する：

```bash
python3 .agents/skills/taskdeck-update/scripts/verify_taskdeck.py
```

検証内容：
- HTML基本構造・単一 `<script>` ブロック・ファイルサイズ確認
- 外部ネットワーク依存（CDN等）ゼロ確認
- バージョン表記 9箇所の完全一致＆旧バージョン表記の取り残し検出
- JavaScript 構文チェック（`node --check` 併用＋Python字句/括弧/テンプレートリテラル整合性チェック）
- 静的 HTML `id` の重複検出
- JS 内 `document.getElementById('...')` の参照先ID欠損チェック
- 既知回帰（`.sel` 競合・必須関数欠損など）の防止チェック

## 5. 完了前チェック＆コミット
- 画面変更を伴う場合は、可能ならブラウザで 5ビュー（ボード・スケジュール・ツリー・グリッド・検索）と詳細ドロワー・Undo を確認する。
- 大幅な仕様変更を行った場合は `docs/architecture.md` も合わせて最新化する。
- コミットメッセージは変更内容が分かる形式で記載する（例: `feat(v12.35): ...` / `fix(v12.35): ...`）。
