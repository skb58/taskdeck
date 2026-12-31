# TaskDeck プロジェクト開発ルール（Antigravity用）

TaskDeck は、**単一HTMLファイル（`index.html`）で完結するローカル実行・外部依存ゼロの高密度タスク管理＆週間計画アプリ**です。
このファイルは Antigravity が常時参照するプロジェクト憲法です。改修時は必ず本ルールと `docs/architecture.md`、`.agents/skills/taskdeck-update/SKILL.md` を遵守してください。

---

## 1. 絶対原則（不変条件）

1. **単一HTML・外部依存ゼロを維持する**
   - CDN・外部JS・外部CSS・外部フォント・外部画像への参照（`http://` / `https://` の `<script src>` / `<link href>` 等）を一切追加しない。
   - ファビコンやSVGアイコンも `index.html` 内へインライン埋め込みを維持する。
2. **既存データの後方互換性を絶対に壊さない**
   - ユーザーはローカルJSONファイル／フォルダ連携／IndexedDB日次スナップショットで実務データを運用している。
   - 新フィールドを追加する場合は必ず `normalizeData()` で安全にデフォルト補完し、旧バージョンのJSONを読み込んでもエラーにならないようにする。
   - 既存のステータスID（`todo` / `doing` / `review` / `done`）、優先度ID（`urgent` / `high` / `medium` / `low`）、`schemaVersion: 10` を破壊的に変更しない。
3. **破壊的変更・省略禁止**
   - コードの一部を省略プレースホルダ（`// ...省略` 等）で書き換えない。
   - 既存の Undo/Redo（`pushUndo()`）、自動保存/手動保存（`markDirty()`）、設定保存（`savePrefs()`）を新規操作でも必ず正しく呼ぶ。
4. **自動検証スクリプトの PASS を必須とする**
   - `index.html` を編集したら、報告やコミットの前に **必ず** 以下を実行して `ALL CHECKS PASSED` を確認する：
     ```bash
     python3 .agents/skills/taskdeck-update/scripts/verify_taskdeck.py
     ```

---

## 2. 過去の重要設計意図・再発させてはいけない地雷

以下は v1〜v12.34 の開発過程で確立した設計仕様です。意図せず先祖返りさせないでください。

- **`.sel` クラス競合の禁止（v10.3）**
  - `.sel` は `<select>` 要素のスタイル専用。カード・行の選択状態には必ず `.card-selected` / `.sub-card-selected` / `.tree-selected` / `.grid-selected` を使う。
- **週間計画（縦30分）のドラッグ＆ドロップ判定（v12.33）**
  - マウスカーソル位置ではなく、**半透明ゴースト（`.wk-drag-ghost`）が最も大きく重なっている領域（最大重なり面積）** で曜日列・30分枠・左ペイン戻し・左パレット内移動を判定する。
  - 再描画後も右時間割・左パレットの縦スクロール位置（`state.sch.weekScrollTop`, `state.sch.weekLeftScrollTop`）を維持する。
- **週間計画の開始日ずらし対応（v12.31）**
  - 月曜固定に戻さないこと。`state.sch.weekStart` は任意の曜日を取り得る（平日5日モードは土日をスキップして5営業日、1週間モードは連続7日）。
- **日付計算はローカルタイムゾーンのみ使用**
  - `new Date().toISOString().slice(0, 10)` のような UTC 変換は JST で日付ズレを起こすため禁止。必ず `todayStr()` / `addDays()` / `getMondayOf()` を使う。
- **日本語IME変換中の Enter 誤発火防止（v12.24 / v12.32）**
  - 入力欄の `Enter` キー処理では、必ず `e.isComposing || composing || e.keyCode === 229` で変換確定中の Enter を除外する。
- **親子チケットの継承ルール（v12.1 / v12.22 / v12.30 / v12.34）**
  - 子・孫チケットの `projectId` は常に最上位親（`getRootProjectId()`）を継承する。親のPJ変更時は `syncDescendantsProject()` で全子孫を同期。循環参照は `isDescendantTicket()` で防ぐ。
  - 親のステータス変更時は、変更前の親と同状態だった子孫を `setTicketStatus()` で追従移動する。
  - 親から子チケットを新規作成する際は、親のステータスとプロジェクトを初期値として継承する（`openNewDraft()`）。
- **完了（Done）と時間割・スプリントの関係（v12.20 / v12.29）**
  - チケットを Done にしても時間割の作業枠（`state.data.schedules`）は消さない。
  - 時間割ブロックの右クリックは即削除ではなくチケット右クリックメニュー（一時領域は一時領域用メニュー）を開く。
  - Done チケットはスプリント切替ボタンを押すまでボードの Done 列に残し、切替後に過去スプリントとしてアーカイブする（検索ビューでスプリント別に閲覧可能）。
- **右上保存バッジのレイアウト固定（v12.16）**
  - 保存実行中にバッジ文言を変えてボタン幅を伸縮させない。`.s-dot.saving` のスピナー切替のみで表現する。
- **自動更新の禁止（v12.10）**
  - 更新チェック機能は通知バナーと手動更新ボタンの表示のみ行い、ユーザーの操作なしに自動リロードしない。

---

## 3. 改修時の標準手順

1. 詳細な実装構成・関数マップを確認する場合は `docs/architecture.md` を参照する。
2. 改修ワークフロー（バージョン番号の更新箇所・チェックリスト）は `.agents/skills/taskdeck-update/SKILL.md` に従う。
3. 機能追加・修正を行ったら `APP_VERSION` をインクリメントし、`APP_CHANGELOG` の先頭に日本語で変更点を追記する。
4. `python3 .agents/skills/taskdeck-update/scripts/verify_taskdeck.py` を実行し、全チェックが PASS することを確認する。
5. 可能であればローカルブラウザで主要5ビュー・ドロワー・D&D・Undo の動作確認を行ってからコミットする。
