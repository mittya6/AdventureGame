# 腰上立ち絵シート

ゲーム表示用人物画像（`img/character/<name>/<expression>.png`）の原素材。
同じ人物の腰から上（太ももあたりまで）の立ち姿×表情3種を横に並べたシートで、
`tools/make_expression_cutouts.py` が3等分して背景透過・切り抜きする（ADR-0017）。

## 経緯

- 2026-12-15、安田指摘「体が消えちゃってる」への対応。従来は設定画
  （`materials/character-sheets/`）の表情バストアップ切り抜きで、胸から下が
  唐突に切れて浮いて見えた。
- 設定画の全身立ち絵＋表情顔の合成も試したが、頭の大きさの違いで
  不自然になるため採用しなかった。
- 設定画を参照に、腰上立ち姿×表情3種のシートを新規生成した。
  篠原・拓也・藤堂はAntigravity（agy）、和子・岡部・源三・澪・葵は
  Museの画像生成（Antigravityの画像生成クォータ枯渇のため）。
  和子は初回生成で3体の大きさ・位置がばらばらだったため生成し直した。

## プロンプト（要旨）

設定画の人物について、腰から上（太ももあたりまで）の立ち姿を横に3体並べ、
左から指定の表情3種。3体とも同じ服装・同じポーズ・同じ大きさ・同じ位置で
腕と手まで描く。顔・髪型・年齢感は設定画と同一。背景は無地の暗い青灰色。
画風は1980年代ミステリーADV風の厚塗り。文字・ラベルなし、横長構図。

## 表情の並び（左→右）

| 人物 | 左 | 中央 | 右 |
|---|---|---|---|
| shinohara | normal | smile | angry |
| kazuko | normal | smile | angry |
| okabe | normal | smile | serious |
| kubota | normal | smile | angry |
| mio | smile | sad | surprised |
| aoi | normal | smile | surprised |
| todo | smile | normal | angry |
| takuya | smile | serious | sad |
