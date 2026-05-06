---
name: liftkit-design-principles
description: "黄金比 (φ = 1.618) に基づくデザインシステムの原則を、任意の CSS / Tailwind プロジェクトに適用する。サイズ・余白・タイポグラフィ・コンポーネント padding を数学的に決められるトークン体系を提供。LiftKit (Chainlift/liftkit) のコア数学を抽出。デザイントークン、デザインシステム、黄金比、スケーリング、phi、Tailwind config、CSS変数、タイポグラフィ階層、padding 公式、Material Design 3 トークンの時に必ず使用。UI 実装時に「数式で揃えたい」「比率で美しく」と言われた時にも積極的に活用すること。"
user-invocable: true
argument-hint: "[--target=css|tailwind|both] [--with-dark-mode]"
---

# LiftKit Design Principles

黄金比（φ = 1.618）に基づくデザインシステムの原則を、任意のCSS/Tailwindプロジェクトに適用する。
LiftKit (https://github.com/Chainlift/liftkit) のコア数学を抽出したスキル。

## このスキルを使用する時

- デザイントークン（サイズ・余白・タイポグラフィ）を数学的に設計したい
- 黄金比ベースのスケーリングシステムを導入したい
- CSS変数やTailwindカスタムテーマで一貫したサイズ体系を作りたい
- 「LiftKit」「黄金比」「スケーリング」「デザイントークン設計」に言及された時

## このスキルを使用しない時

- LiftKit自体のインストール・セットアップ
- 既存デザインの色だけを変えたい場合
- デザインと無関係なタスク

---

## コア原則: 黄金比スケーリング

### スケールファクター

```
φ (phi)       = 1.618   -- wholestep（全音）
√φ            = 1.272   -- halfstep（半音）
⁴√φ           = 1.128   -- quarterstep（四分音）
⁸√φ           = 1.062   -- eighthstep（八分音）
```

### サイズスケール

base（md）= 1em を基準に、φの累乗で上下に展開:

```
3xs = 1em / φ³  ≈ 0.236em
2xs = 1em / φ²  ≈ 0.382em
xs  = 1em / φ   ≈ 0.618em
sm  = 1em / φ   ≈ 0.618em
md  = 1em       = 1.000em  ← 基準
lg  = 1em × φ   ≈ 1.618em
xl  = 1em × φ²  ≈ 2.618em
2xl = 1em × φ³  ≈ 4.236em
3xl = 1em × φ⁴  ≈ 6.854em
4xl = 1em × φ⁵  ≈ 11.09em
```

**要点**: すべてのサイズが同じ比率で増減するため、視覚的に自然な調和が生まれる。

---

## 適用パターン

### パターン1: CSS変数で導入

```css
:root {
  --scale: 1.618;

  --size-3xs: calc(1rem / var(--scale) / var(--scale) / var(--scale));
  --size-2xs: calc(1rem / var(--scale) / var(--scale));
  --size-xs:  calc(1rem / var(--scale));
  --size-sm:  calc(1rem / var(--scale));
  --size-md:  1rem;
  --size-lg:  calc(1rem * var(--scale));
  --size-xl:  calc(1rem * var(--scale) * var(--scale));
  --size-2xl: calc(1rem * var(--scale) * var(--scale) * var(--scale));

  /* 半音・四分音（微調整用） */
  --halfstep: 1.272;
  --quarterstep: 1.128;
}
```

### パターン2: Tailwind extendで導入

```js
// tailwind.config.js
const phi = 1.618;
const scale = (n) => `${Math.round(Math.pow(phi, n) * 1000) / 1000}rem`;

module.exports = {
  theme: {
    extend: {
      spacing: {
        'phi-3xs': scale(-3), // 0.236rem
        'phi-2xs': scale(-2), // 0.382rem
        'phi-xs':  scale(-1), // 0.618rem
        'phi-sm':  scale(-1), // 0.618rem
        'phi-md':  '1rem',
        'phi-lg':  scale(1),  // 1.618rem
        'phi-xl':  scale(2),  // 2.618rem
        'phi-2xl': scale(3),  // 4.236rem
      },
      fontSize: {
        'phi-xs':  scale(-1),
        'phi-sm':  scale(-0.5), // halfstep down
        'phi-base': '1rem',
        'phi-lg':  scale(0.5),  // halfstep up
        'phi-xl':  scale(1),
        'phi-2xl': scale(2),
        'phi-3xl': scale(3),
      },
    },
  },
};
```

### パターン3: 既存プロジェクトへの段階的適用

既にTailwindのデフォルトスケールを使っているプロジェクトには、主要なトークンだけ置き換える:

1. **タイポグラフィ**: `text-sm/base/lg/xl` のfont-sizeをφ比率に
2. **余白**: セクション間のgap/paddingをφスケールに
3. **コンポーネント内部**: padding = fontSize × (halfstep / xl) の公式

---

## タイポグラフィの数式

LiftKitのタイポグラフィは以下の公式:

| 要素 | font-size | line-height | letter-spacing |
|------|-----------|-------------|----------------|
| display1 | φ⁴ (6.85rem) | quarterstep (1.128) | -0.022em |
| display2 | φ³ (4.24rem) | halfstep (1.272) | -0.022em |
| title1 | φ² (2.62rem) | halfstep (1.272) | -0.022em |
| title2 | φ¹·⁵ (2.06rem) | halfstep (1.272) | -0.020em |
| body | 1rem | halfstep (1.272) | 0 |
| caption | 1/φ (0.62rem) | halfstep (1.272) | +0.010em |

**ルール**: 大きい文字ほどline-heightを小さく（タイト）、letter-spacingをネガティブに。

---

## コンポーネントのpadding公式

LiftKitのButton padding計算:

```
padY = fontSize × (halfstep / xl-unitless)
     = fontSize × (1.272 / 2.618)
     ≈ fontSize × 0.486

padX = fontSize × 1 (= 1em)

icon付きpadX = fontSize / wholestep
             = fontSize / 1.618
             ≈ fontSize × 0.618

gap(icon-text間) = padY / eighthstep
                 = padY / 1.062
```

この公式は任意のコンポーネント（card, badge, input等）にも応用可能。

---

## カラーシステム

詳細は `references/color-system.md` を参照。

基本方針:
- Material Design 3のトークン命名: `primary`, `onPrimary`, `primaryContainer`, `onPrimaryContainer`
- 各色に「on-」トークン（その上に載せるテキスト色）を必ずペアで定義
- light/dark両モードで全トークンを定義

---

## ヒアリング項目

適用前に確認:
- 対象はCSS変数？Tailwind？両方？
- 既存のスケーリングシステムはあるか？（ある場合は段階的移行）
- ダークモード対応は必要か？
- コンポーネントライブラリは何を使っているか？（shadcn, MUI等）

## 出力形式

- CSS変数定義 or Tailwind config拡張
- 必要に応じてユーティリティクラス
- 既存コードへの適用diff
