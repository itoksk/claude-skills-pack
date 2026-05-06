# Design Principles — training-deck

`tool-comparison-deck` の編集マガジン風デザインを継承する。AI 研修 13 枚デッキの全スライドはこの原則に従う。

## 配色 (4 色 + 1 アクセント)

```js
const C = {
  paper:     "FFFFFF",   // 真っ白 (背景)
  ink:       "111111",   // インク (主要テキスト)
  text:      "1F1F1F",   // 通常テキスト
  textSoft:  "6B6B6B",   // 補足テキスト
  textMuted: "AAAAAA",   // ラベル / 弱いテキスト
  rule:      "E5E5E5",   // 罫線
  red:       "E54B30",   // アクセント (単色のみ)
  cardBg:    "F4F2EC",   // カード背景 (オフホワイト)
  okBg:      "F6F6F6",   // OK 系の背景 (限定使用)
};
```

**禁止**:
- 追加色 (青・紫・緑など) を入れない
- グラデーションを使わない
- 半透明を多用しない (レーダーチャート以外)

## フォント

```js
const F_HEAD = "Hiragino Sans";    // 見出し (bold)
const F_BODY = "Hiragino Sans";    // 本文
const F_NUM  = "Helvetica Neue";   // 数字 / 英字
```

サイズ目安:
- 表紙タイトル: 24-40 (字数で自動調整)
- スライド大見出し (`bigHeadline`): 22-40 (字数で自動調整)
- セクションラベル (`topLabel`): 11
- 本文: 12-14
- 大数字 (factor / total): 56-92 (字数で自動調整)
- フッター: 10

## レイアウト

- スライドサイズ: 13.3 × 7.5 inch (LAYOUT_WIDE)
- 左右マージン: 0.7 inch (= 全スライド共通の `x: 0.7, w: 11.9`)
- 上部余白 (タイトルまで): 1.0
- 下部 footer ライン: y = 7.05
- 1 スライド = 1 トピック原則

## 共通コンポーネント

| 関数 | 役割 |
|---|---|
| `topLabel(s, num, label, rightText)` | セクション番号 + ラベル (左上) |
| `bigHeadline(s, text, y, sizeOverride)` | 大見出し (字数→フォントサイズ自動調整) |
| `hRule(s, y, x, w, color, weight)` | 細い罫線 |
| `pageFooter(s, footerText)` | フッター + ページ番号 |
| `setBg(s)` | 背景白 |
| `redNumber(s, num, x, y, size)` | 赤数字 prefix |
| `buildHighlightedRichText(text, highlights, baseOpts)` | ハイライト自動装飾 |

## ハイライトの 3 モード

```js
buildHighlightedRichText(text, [
  "通常ハイライト",                            // 黄背景 + 太字
  { text: "赤下線", mode: "underline" },      // 赤色 + 下線 + 太字
  { text: "赤太字", mode: "redbold" },        // 赤色 + 太字 (下線なし)
], { fontSize: 16, color: C.ink });
```

使い分け:
- **黄背景**: トーク (講師の話す内容) の中の重要数字・キーフレーズ
- **赤下線**: NG 事例の中で「絶対にやらないでほしい部分」
- **赤太字**: 数値の中で目立たせたい桁・単位

## 禁止事項

- タイトル下にアクセント線を引かない (AI 作成っぽさが出るため)
- 絵文字を使わない (Material Symbols アイコンか react-icons のみ)
- 1 スライドに 4 つ以上のトピックを詰め込まない
- 字数オーバー (見出し 30 字超 / story 各行 60 字超) は要警告

## 文体ルール (本スキルのガイドライン)

- **対象は常に非エンジニア・初心者**
- トーク (動画ならセリフ全文 / ライブならキーフレーズ) は口語 (「〜です」「〜ですね」)
- 1 分あたり 250-300 文字 (動画ならそのまま読み上げる速度。ライブなら参考)
- **改善率は 20-30% を目安**。50% 超は要根拠 (validate_data.js が警告)

## 禁止表現

以下は 本スキルのガイドライン上の禁止表現。validate_data.js が検出して警告する。

- 「革命的」
- 「完全自動化」
- 「95% 削減」
- 「100%」
- 「誰でも簡単に」

代わりに:
- 「楽になる」「時間が空く」
- 「自動化の余地がある」
- 「30% 程度の時間短縮」
- 「特定のパターンであれば」
- 「ツールを覚えれば」

## 写真・スクショの扱い

- 実スクショがあれば `demo.screenshotPath` で指定 (相対パス)
- なければ ASCII mockup が自動生成される (browser dots + 罫線パターン)
- 個人情報・他社ロゴが映らないようマスク必須
