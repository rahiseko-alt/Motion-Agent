# Asset provenance and permissions

- サイトの動き: rahiseko-alt/codex-site-1126（2026-12-05 取得）の sites/ 配下25サイトを手元で起動し、Chromium のスマホ幅で録画（assets/clips/）。twosome は元サイト取得不可のため対象外。
  - 独自制作5件: Signal Lab（rive-field-studies）と、架空店舗サイト4件 nagi-nail-tokyo / sui-nail-atelier / aoi-beauty-atelier / utsuroi-nail-spa（構成は海外サイトのテンプレートを土台にした差し替え版【曖昧】）。
  - 実在企業サイトの再現版20件（合計25件）: carter-ogunsola, christen-dijoux, slate-teams, mindmarket, telescope, maxima-therapy, ironside-computers, bratiiev, eliza-doltu, nail-cotty, longleage, paint-box, townhouse, ever, chillhouse-soho, tenoverten, herzel-zahnarzt, arkskinclinic, emcell, neue-montreal。デザイン・ロゴ・写真の権利は各社に帰属。
  - 利用根拠: 利用者発言「デモと、あとこのリポジトリの実験用だから、それで使う許可はある。」。**各社の許可は本案件では確認していない【未確認】。公開・広告配信の前に各社の許可が必要。**
- エフェクト（30秒版）: 本案件で一から作った13種（src/fxlib.py、src/vfx.py。外部コードなし）を各サイトの録画にかけたもの。Signal Lab の画面の切り抜きは30秒版では不使用。
- 旧15秒版のエフェクト: 同リポジトリ sites/rive-field-studies（Signal Lab）。シーンはオリジナルと Rive 公開ランタイムリポジトリの MIT 素材（同フォルダ site/scenes/LICENSE）。再生部品 @rive-app/canvas・webgl2 2.55.1（MIT、リポジトリの lock ファイルどおり導入）。
- 図形・文字の動き: 本案件で Python/Pillow により新規描画。
- 書体: Inter / Inter Display（SIL Open Font License 1.1）。
- 音: numpy による波形合成でローカル生成。既成曲・サンプル音源は不使用。

- 訂正: brief.json の「独自4件＋再現版21件」は誤り。正しくは独自5件（Signal Lab を含む）＋再現版20件の計25件。brief は承認済みのため本文は変えず、ここで訂正する。
