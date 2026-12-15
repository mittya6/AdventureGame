# キャラクター設定画プロンプト記録

生成日: 2026-12-15

生成方法: 篠原・和子・源三・藤堂・葵の5人は Antigravity CLI（agy）の画像生成
（既存ポートレートを参照画像として顔を合わせた）。澪・岡部・拓也の3人は
agy の画像生成 quota 枯渇（HTTP 429、リセット約40時間後）のため、
Muse の画像生成で既存ポートレートを参照して生成した。画風はどちらも同じ指定。

## 共通スタイル

```text
Character design reference sheet, painterly semi-realistic illustration like
1980s Japanese adventure game cover art, muted colors, plain muted dark
blue-grey background, NO text, no letters, no labels, no watermark.
Layout: on the LEFT one full-body front standing figure from head to shoes;
on the RIGHT three bust-up portraits of the SAME person showing expression
variations. Identical face, hairstyle and outfit in every cut, natural hands
with correct fingers.
```

## 各人物の指定（共通スタイルに続けて）

- 篠原圭：38-year-old Japanese police detective, slightly grey-streaked messy
  black hair, tired gentle eyes, light stubble, beige trench coat over white
  shirt, loosened dark necktie, slacks, leather shoes. Expressions: tired
  serious / gentle soft smile / sharp intense glare.
- 三宅澪：24-year-old Japanese nurse, shoulder-length dark brown wavy bob with
  bangs, bright cheerful smile, gentle kind eyes, cream cardigan over pale
  blouse, long skirt, flat shoes. Expressions: bright smile / serious worried /
  surprised.
- 三宅和子：58-year-old Japanese innkeeper, grey-streaked hair tied back in a
  low bun, weathered kind face, white blouse under dark indigo work apron, long
  dark skirt. Expressions: neutral calm / gentle warm smile / firm stern anger
  and resolve.
- 大西拓也：26-year-old Japanese shipyard worker, short black hair, sun-tanned
  sincere youthful face, sturdy build, navy work jacket over light undershirt,
  navy work trousers, work shoes. Expressions: bright cheerful smile / serious
  determined / troubled sad.（既存ポートレートなし。画風参照に kubota.png）
- 久保田源三：72-year-old former shipyard director, white swept-back hair,
  deeply wrinkled stern face, light grey stubble, worn dark work jacket over
  faded shirt, dark work trousers. Expressions: stern severe / faint gentle
  smile / angry.
- 藤堂誠一：55-year-old resort development executive, slicked-back
  salt-and-pepper hair, smooth confident smile with cold eyes, expensive dark
  charcoal suit, white shirt, dark tie. Expressions: polished sales smile /
  cold expressionless stare / suppressed anger.
- 白石葵：29-year-old local newspaper reporter, short black bob with wispy
  bangs, sharp intelligent eyes, olive/khaki casual jacket over white shirt,
  dark trousers, holding a blank spiral notebook. Expressions: neutral serious /
  confident cheerful smile / surprised anxious.
- 岡部茂：63-year-old ferry captain, deeply sun-tanned weathered wrinkled face,
  short grey hair, navy captain uniform with gold braid trim, navy peaked cap
  with gold anchor emblem, white shirt, black tie. Expressions: neutral serious /
  hearty broad laugh / intense grave serious.

## キービジュアル（docs/thumbnail.png）

同日、README用パッケージ風キービジュアルも生成（agy quota枯渇のため
Muse画像生成、篠原・澪のポートレートとフェリー風景画を参照）。
候補2枚から正面構図のAを採用し `docs/thumbnail.png`（1200×675）に、
夕景横顔構図のBは `docs/keyvisual-candidate-b.png` に保存。

```text
Wide 16:9 package key visual for a 1980s Japanese mystery adventure game,
painterly semi-realistic retro adventure game cover art, muted colors.
The detective (beige trench coat, loosened dark tie) large in the left
foreground, the young woman (cream cardigan, dark brown wavy bob) in the
right foreground, behind them the Seto Inland Sea at golden late afternoon:
calm sea, small green islands, a small white ferry in the distance, ferry
deck railing at the bottom, nostalgic melancholic mystery mood.
No text, no letters, no title, no logo, no watermark.
```
