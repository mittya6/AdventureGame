# ADR-0030 保存をIndexedDBのみへ一本化（localStorage廃止）

- 日付: 2026-12-17
- 状態: 採用（ADR-0028の「localStorage＋IndexedDB二重書き」を置き換える。
  DB名・キー名・保存形式・1スロットはADR-0028のまま）

## 背景

ADR-0028では、既存プレイヤーのlocalStorageセーブを壊さず、
IndexedDB不可の環境でも従来どおり遊べるよう二重書きにした。
その後、安田から「既存ユーザいないからlocalStorageの対応は
消していい」と指示があった（2026-12-17）。PLiCyのクラウドセーブは
IndexedDBのみ対象であり、二重書きの突き合わせ・移行コードは
今後の保守対象として残す理由がなくなった。

## 決定

- セーブ（`setouchi-miotsukushi-save`）・設定
  （`setouchi-miotsukushi-settings`）・音量
  （`setouchi-miotsukushi-audio`）はIndexedDB
  （DB名 `setouchi-miotsukushi`、ストア `kv`）にのみ保存する。
  **DB名は今後も絶対に変更しない**（ADR-0028の決定を維持）。
- localStorageへの読み書き、起動時の突き合わせ、旧データ移行は
  すべて削除する。旧バージョンがlocalStorageに書いたデータは
  読まれない（既存ユーザがいない前提。localStorage側のデータ自体は
  消さないが、ゲームからは見えない）。
- 設定・音量の読み込みは非同期になるため、`boot()` が
  `hydrateStorage()` をawaitしてから最初のシーン表示に入る。
  BGMは開始オーバーレイのクリック後にしか再生されないので、
  音量・ミュートは再生開始前に反映済みになる。読み込み完了前に
  ユーザーが設定・音量を変えた場合は、その新しい値を優先し、
  読み込んだ古い値で上書きしない。
- セーブはIndexedDBの書き込み完了を待って成否を表示する。
  IndexedDBが使えない環境（ブロック、プライベートモード等）では
  保存できず「セーブできなかった」と表示するが、ゲーム自体は
  既定値・メモリ上の状態で進み、止まらない。
- 保存JSONの `savedAt` は残す（害がなく、将来の移行判断に使える）。

## 理由

- 保存先が1つになることで、突き合わせ・移行・二重書きの
  コードと検証が消え、PLiCy版とNetlify版の挙動が完全に揃う。
- 既存ユーザがいないため、旧localStorageセーブ互換を捨てる
  代償がない。IndexedDB不可環境での保存継続も、対象環境が
  限られる割にコードが増えるため捨てる。

## 帰結

- 検証は `tools/verify-storage.js`（IndexedDBのみ保存・
  localStorageに書かれないこと・リロード復元・旧localStorage
  データが読まれないこと・IndexedDB不可でも起動すること）で行う。
  `verify-ui.js`・`verify-music.js`・`verify-text-paging.js` の
  保存確認もIndexedDB前提に更新した。
- DB名・キー名の変更はセーブ消失に直結するので引き続き禁止。
