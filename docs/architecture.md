# TaskDeck アーキテクチャ・仕様書（v12.34 基準）

## 1. 全体構成

TaskDeck は `index.html` 1ファイル（約 6,260 行 / 約 458 KB）に HTML・CSS・JavaScript・SVGアイコン/ファビコンをすべて内包したローカル完結型 Web アプリケーションです。

| セクション | 役割 |
|---|---|
| `<head>` | タイトル（バージョン表記）、SVG/PNG Data URI ファビコン、`apple-touch-icon`、全 CSS（CSS変数 `--bg`, `--sf`, `--ac` 等） |
| `<body>` | 5メニューバー（F/E/V/T/H）、ツールバー、プロジェクトピルバー、再接続バー、更新案内バナー、ワークスペース（`#mainVp` + `#drawer`）、各種モーダル群 |
| `<script>` | 単一 IIFE `(() => { ... })()` 内にデータモデル、永続化、5ビュー描画、ドロワー、コンテキストメニュー、受信箱、スプリント管理、更新チェック、ショートカットを実装 |

---

## 2. データモデル＆永続化

### 2.1 永続化レイヤー（3層構成）

1. **ローカルファイル / フォルダ連携（File System Access API）**
   - 単一JSONファイル連携（`state.fileHandle`）またはフォルダ連携（`state.dirHandle`）。
   - ハンドルは IndexedDB（`TaskDeckDB_v10` / `handles` ストア）に記憶し、再起動時は1クリック再接続バー（`#reconBar`）を表示。
   - フォルダ連携時は保存ごとに `taskdeck_summary.md` を自動生成可能（`state.autoSummary`）、`taskdeck_inbox.json` の自動監視（`state.autoInbox`）、日付付きバックアップJSON（`ベース名_YYYYMMDD.json`）の1日1回自動保存に対応。
2. **ブラウザミラー（localStorage）**
   - データ本体: `LS_DATA = 'taskdeck_data_v10'`
   - UI・表示設定: `LS_PREF = 'taskdeck_pref_v10'`
   - 手動更新直後フラグ: `LS_MANUAL_UPD = 'taskdeck_manual_upd_v10'`
3. **日次スナップショット（IndexedDB）**
   - `TaskDeckDB_v10` / `snaps` ストアに最大30日分のJSONスナップショットを自動保存し、バックアップ管理モーダルから任意の日付へ復元・DL可能。

### 2.2 メインデータ構造（`state.data` / `schemaVersion: 10`）

```json
{
  "schemaVersion": 10,
  "nextSeq": 5,
  "nextSprintSeq": 2,
  "currentSprintId": "SP-001",
  "sprints": [
    { "id": "SP-001", "name": "Sprint 1", "startDate": "2026-12-27", "endDate": "", "status": "active" }
  ],
  "projects": [
    { "id": "proj_unassigned", "name": "未分類", "code": "GEN", "color": "#64748b", "order": 0 }
  ],
  "categories": [
    { "id": "cat_dev", "name": "開発・技術", "color": "#3b82f6" }
  ],
  "masters": {
    "requesters": ["営業部 佐藤"],
    "reporters": ["部長 田中"]
  },
  "tickets": [
    {
      "id": "TD-001",
      "title": "チケット件名",
      "status": "todo | doing | review | done",
      "priority": "low | medium | high | urgent",
      "projectId": "proj_erp",
      "categoryId": "cat_dev",
      "start": "YYYY-MM-DD",
      "due": "YYYY-MM-DD",
      "completedAt": "YYYY-MM-DD or ''",
      "sprintId": "SP-001 or ''",
      "reminder": "YYYY-MM-DD or ''",
      "requester": "",
      "requesterLink": "URL (Slack/Teams/Outlook/Jira/SharePoint自動判定)",
      "reporter": "",
      "summary": "",
      "deliverable": "",
      "parentId": "TD-xxx or null",
      "relatedIds": ["TD-yyy"],
      "sortOrder": 10
    }
  ],
  "schedules": [
    { "id": "S-...", "ticketId": "TD-001", "date": "YYYY-MM-DD", "startMin": 570, "endMin": 660, "memo": "" },
    { "id": "T-...", "isTemp": true, "ticketId": null, "date": "YYYY-MM-DD", "startMin": 720, "endMin": 780, "title": "昼食", "memo": "" }
  ],
  "inboxProcessed": ["sourceId..."]
}
```

- **重要**: すべての読込経路（localStorage / JSONファイル / フォルダ / Undo / スナップショット復元）は必ず `normalizeData(raw)` を通過し、不足フィールド補完・スプリント整合・親子PJ同期（`syncAllChildProjects()`）を行う。

---

## 3. 5つのメインビュー

### 3.1 ボードビュー（`renderBoard`）
- 4ステータス列：`todo`（未着手）/ `doing`（進行中・ToDo）/ `review`（待ち）/ `done`（完了）。
- プロジェクト別スイムレーン（ON/OFF切替・折りたたみ可）。プロジェクトカラーを淡く彩度を抑えて外枠・見出し・背景に適用（`softProjectStyle()`）。
- 多階層の子・孫チケットを親直下にツリー線（`┠` / `┗`）付きで1行コンパクト表示（`subCardHTML`）。
- 親と別ステータス列にある子チケットは、該当列に親のゴーストカード（`ghostParentCardHTML`）をうっすら表示して直下に束ねる。
- ドラッグ＆ドロップ機能：
  - 列間移動・スイムレーン間移動・`sortOrder` 並び替え（青い挿入ライン）。
  - ステータス列の枠より下の余白スペースへドロップしても横位置に対応する列の末尾へ移動（`resolveBoardDropCol`）。
  - 他チケットの上で約 `0.45秒`（`CHILD_HOVER_MS = 450`）静止すると「`↳ 子に追加`」モードへ切替わり、ドロップで子チケット化（`attachAsChild`）。

### 3.2 スケジュールビュー（`renderSchedule` / `renderWeekPlanner`）
3モードを切り替えて運用（いずれも `state.data.schedules` を共有）：
1. **週間計画（縦30分）（既定）**
   - 左ペイン：状態フィルタ（未着手+ToDo / ToDo / 未着手 / 全状態）、未配置のみ、PJ別線引、ハイブリッド2列表示（幅380px以上または手動ボタン）、配置済み薄表示＆クリック時の点滅ハイライト＆別週自動ジャンプ。
   - 右ペイン：縦30分刻み（1スロット=24px）の週間時間割。表示開始日を任意の曜日へずらし可能（`◀ 前週` / `‹ 前日` / `今週` / `今日` / `翌日 ›` / `次週 ▶` / カレンダー指定）。平日(5日)は土日スキップ、1週間(7日)は連続7日、土日のみに対応。
   - Pointer Events カスタムドラッグ（`startWeekCustomDrag`）：半透明ゴーストの**最大重なり面積**で曜日列・30分枠・左ペイン戻し・左パレット内移動を判定。
   - 空き時間帯の左ドラッグで作業外の一時領域（`isTemp: true`、斜線グレー表示）を作成可能（`openTempEditModal`）。
   - 予定ブロック上段にクリックでステータス循環できる `[未着]/[todo]/[wait]/[done]` ラベル。30分枠（高さ34px未満）は自動で1行表示（`.is-short`）。
   - 上部に「表示中の時間を削除」「すべての時間を削除」ボタン（チケット本体や期日・リマインド等の日付は一切消さない）。
2. **横時間割（`mode === 'time'`）**
   - 指定1日の横軸時間割（粒度15/30/60/120分、07-22時 / 0-24時）。一時領域専用行あり。
3. **日単位ガント（`mode === 'day'`）**
   - `start` 〜 `due` を日単位の帯で表示。現在時刻の赤点線インジケーター（1分ごと更新）。

### 3.3 階層ツリービュー（`renderTree`）
- 親子関係をツリー線でネスト表示し、子チケットの進捗バーを表示。

### 3.4 コンパクトグリッドビュー（`renderGrid`）
- 列ソート可能な一覧表（ID / PJ / タイトル / 状態 / スプリント / 優先 / カテゴリ / 期日 / 完了日 / リマインド / 依頼元 / 報告先）。
- 行ドラッグ時に上部へステータスドロップバー（`#gDropbar`）を表示。過去スプリント完了の表示切替付き。

### 3.5 チケット検索・スプリント履歴ビュー（`renderSearch`）
- 過去スプリントでアーカイブされた完了チケットを含め、全チケットを横断検索・スプリント別グループ表示・単一スプリント絞り込み表示。
- スプリント切替モーダル（`openSprintModal`）で次スプリント作成・現スプリントのDone確定アーカイブ・過去スプリント名称編集が可能。

---

## 4. チケット詳細編集・コンテキストメニュー・補助機能

- **詳細編集画面（`#drawer`）**
  - デフォルトはフローティングウインドウ（ドラッグ移動可、右パネル固定と切替可）。
  - 新規作成時はタイトル欄へフォーカス。既存チケット表示時は「概要・メモ」欄の末尾へフォーカス。
  - タイトル入力欄で Enter（IME確定除く）すると保存して閉じる。
  - **優先度**は右クリックメニューと同じ4ボタン（`▽ 低 / ● 中 / ▲ 高 / 🔥 緊急`）、**ステータス**はプルダウン。
  - 親チケット「設定 / 変更」・関連チケット「＋ 関連を追加」モーダル（`openTicketPicker`）は開くと自動でチケット番号検索欄へフォーカスし、絞り込み後の Enter で先頭候補を即確定。
  - 「＋ 子を追加」は親チケットのステータス・プロジェクトを自動継承。
- **右クリックコンテキストメニュー（`openTicketCtxMenu` / `openTempCtxMenu`）**
  - 全ビューのチケット（および時間割の予定ブロック）を右クリックして、リマインド日（日付入力・今日/明日/今週末/来週末・解除）、ステータス、優先度、編集、子追加、リンクを開く、削除を即実行。
- **Copilot / Power Automate 受信箱（`#mInbox`）**
  - `taskdeck_inbox.json` または貼り付けJSONから新規・更新候補を解析し、チェック選択で一括正式チケット化。`sourceId` の重複処理防止（最大500件記憶）。
- **グローバル操作**
  - 物理キー（`e.code`）ベースの IME 対応ショートカット：`1`〜`5`（ビュー）、`Q`（全PJ）、`W`〜`P`（PJ切替、Shiftで複数選択）、`N`（新規）、`/`（検索）、`Esc`（閉じる）、`Ctrl+S/Shift+S/O/Z/Y`。
  - 右クリック＋左右ドラッグでビュー切替（スワイプガイドHUD表示）。
  - `input[type="date"]` クリック時に `showPicker()` でカレンダーを直接開く。
- **更新チェック（`checkUpdate` / `applyLatestUpdate`）**
  - デフォルト `./index.html`（または設定URL）を fetch し、`APP_VERSION` の数値比較（`isNewerVersion`）と `APP_CHANGELOG` 抽出（`extractRemoteChangelog`）を実施。自動更新は行わず、黄色バナー＋右上更新ボタンで通知のみ行う。

---

## 5. 主要関数マップ（`index.html` `<script>` 内）

| 機能領域 | 主な関数 |
|---|---|
| 初期化・イベント | `init`, `runCmd`, `loadPrefs`, `savePrefs` |
| データ正規化・親子制御 | `defaultData`, `normalizeData`, `getRootProjectId`, `syncDescendantsProject`, `isDescendantTicket`, `setTicketStatus`, `getFilteredTickets` |
| 永続化・バックアップ | `markDirty`, `writeToDisk`, `openJSONFile`, `saveAsJSON`, `linkFolder`, `activateHandle`, `saveDailySnapshot`, `runDailyBackupIfNeeded`, `updateSaveStatus` |
| 画面共通 | `updateChrome`, `renderMain`, `renderAll`, `showToast`, `showConfirm`, `pushUndo`, `doUndo`, `doRedo` |
| ボード | `renderBoard`, `cardHTML`, `subCardHTML`, `ghostParentCardHTML` |
| スケジュール・週間計画 | `renderSchedule`, `renderWeekPlanner`, `layoutDayEvents`, `bindTimeInteractions`, `updateScheduleNowLine`, `updateWeekNowLine` |
| ツリー・グリッド・検索 | `renderTree`, `renderGrid`, `renderSearch` |
| ドロワー・ピッカー | `openNewDraft`, `openTicketDrawer`, `renderDrawerContent`, `renderDrawerPrio`, `bindDrawerFields`, `openTicketPicker`, `commitDraftIfNeeded` |
| コンテキスト・一時領域 | `openTicketCtxMenu`, `openTempCtxMenu`, `openTempEditModal`, `saveTempEditModal` |
| スプリント・マスタ・受信箱 | `openSprintModal`, `openProjModal`, `openMastModal`, `openBackupModal`, `checkInboxFolder`, `parseInboxPayload`, `approveInboxItems` |
| 更新チェック | `checkUpdate`, `applyLatestUpdate`, `extractRemoteChangelog`, `updateUpdBanner`, `refreshUpdModalUI` |
