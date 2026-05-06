# 黄金比スケーリング 詳細リファレンス

## 数学的基盤

黄金比 φ = (1 + √5) / 2 ≈ 1.618

LiftKitは φ を「全音（wholestep）」とし、その平方根を段階的に取ることで4段階のステップを定義:

| ステップ | 計算 | 値 | 用途 |
|---------|------|------|------|
| wholestep | φ¹ | 1.618 | 大きなサイズ変化（セクション間余白等） |
| halfstep | φ^0.5 = √φ | 1.272 | 中程度の変化（line-height、コンポーネント間） |
| quarterstep | φ^0.25 = ⁴√φ | 1.128 | 小さな変化（微調整、視覚補正） |
| eighthstep | φ^0.125 = ⁸√φ | 1.062 | 最小変化（光学的補正） |

decrement版（-1した値）:
- wholestep-dec = 0.618（黄金比の逆数 - 1）
- halfstep-dec = 0.272
- quarterstep-dec = 0.128
- eighthstep-dec = 0.062

## 完全なサイズスケール（px換算、base=16px）

| トークン | 計算 | em値 | px値 |
|---------|------|------|------|
| 3xs | 1/φ³ | 0.236em | 3.78px |
| 2xs | 1/φ² | 0.382em | 6.11px |
| xs | 1/φ | 0.618em | 9.89px |
| sm | 1/φ | 0.618em | 9.89px |
| **md** | **1** | **1.000em** | **16.00px** |
| lg | φ | 1.618em | 25.89px |
| xl | φ² | 2.618em | 41.89px |
| 2xl | φ³ | 4.236em | 67.77px |
| 3xl | φ⁴ | 6.854em | 109.66px |
| 4xl | φ⁵ | 11.090em | 177.44px |

## CSS実装（完全版）

```css
:root {
  font-size: 16px;

  /* Core scale factor */
  --scale: 1.618;

  /* Step variants */
  --wholestep: 1.618;
  --halfstep: 1.272;
  --quarterstep: 1.128;
  --eighthstep: 1.062;

  /* Decrement variants (step - 1) */
  --wholestep-dec: 0.618;
  --halfstep-dec: 0.272;
  --quarterstep-dec: 0.128;
  --eighthstep-dec: 0.062;

  /* Size scale */
  --size-3xs: calc(1rem / var(--scale) / var(--scale) / var(--scale));
  --size-2xs: calc(1rem / var(--scale) / var(--scale));
  --size-xs:  calc(1rem / var(--scale));
  --size-sm:  calc(1rem / var(--scale));
  --size-md:  1rem;
  --size-lg:  calc(1rem * var(--scale));
  --size-xl:  calc(1rem * var(--scale) * var(--scale));
  --size-2xl: calc(1rem * var(--scale) * var(--scale) * var(--scale));
  --size-3xl: calc(1rem * var(--scale) * var(--scale) * var(--scale) * var(--scale));
  --size-4xl: calc(1rem * var(--scale) * var(--scale) * var(--scale) * var(--scale) * var(--scale));

  /* Unitless (for calc multiplication/division) */
  --size-sm-unitless: calc(1 / var(--scale));
  --size-xs-unitless: calc(1 / var(--scale) / var(--scale));
  --size-lg-unitless: var(--scale);
  --size-xl-unitless: calc(var(--scale) * var(--scale));
}
```

## タイポグラフィ詳細

### フォントサイズスケール

LiftKitのフォントサイズはφ累乗の中間値も使用:

| クラス | 計算 | 概算値 |
|-------|------|--------|
| caption | 1/φ | 0.618rem (9.9px) |
| subheading | 1/√φ | 0.786rem (12.6px) |
| body | 1 | 1rem (16px) |
| title3 | √φ | 1.272rem (20.4px) |
| title2 | φ^1.5 | 2.058rem (32.9px) |
| title1 | φ² | 2.618rem (41.9px) |
| display2 | φ³ | 4.236rem (67.8px) |
| display1 | φ⁴ | 6.854rem (109.7px) |

### line-height ルール

- 大きい文字（display, title）: quarterstep (1.128) ~ halfstep (1.272)
- 本文（body）: halfstep (1.272)
- 小さい文字（caption）: halfstep (1.272)

### letter-spacing ルール

- display: -0.022em（タイトに）
- title: -0.017em ~ -0.022em
- body: 0
- caption: +0.010em（広めに）

## コンポーネントpadding公式

### ボタン

```
padY = fontSize × (halfstep / xl-unitless)
     = fontSize × (1.272 / 2.618)
     ≈ fontSize × 0.486

padX = 1em

icon側padX = fontSize / wholestep ≈ fontSize × 0.618

icon-text間gap = padY / eighthstep ≈ padY × 0.942
```

### 汎用公式

任意のコンポーネントに応用:
- **快適なpadding**: fontSize × halfstep-dec (0.272) ~ fontSize × wholestep-dec (0.618)
- **タイトなpadding**: fontSize × quarterstep-dec (0.128) ~ fontSize × halfstep-dec (0.272)
- **ゆったりpadding**: fontSize × wholestep-dec (0.618) ~ fontSize × 1

## transform スケール

要素を拡大/縮小する時もφベースで:

```css
.scale-up-whole    { transform: scale(1.618); }
.scale-up-half     { transform: scale(1.272); }
.scale-up-quarter  { transform: scale(1.128); }
.scale-down-whole  { transform: scale(0.618); }
.scale-down-half   { transform: scale(0.786); }
.scale-down-quarter { transform: scale(0.886); }
```
