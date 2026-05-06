# LiftKit カラーシステム詳細

Material Design 3ベースのカラートークン体系。LiftKit独自のCSS変数命名規則で管理。

## トークン構造

### 命名規則

```
--{mode}__{role}_lkv

mode: light / dark
role: primary, secondary, tertiary, error, warning, success, info, surface, background, etc.
```

### 主要ロール一覧

| ロール | 用途 | on-トークン |
|-------|------|------------|
| primary | 主要アクション、ブランド色 | onprimary |
| primarycontainer | primary の弱い背景 | onprimarycontainer |
| secondary | 補助アクション | onsecondary |
| secondarycontainer | secondary の弱い背景 | onsecondarycontainer |
| tertiary | アクセント | ontertiary |
| tertiarycontainer | tertiary の弱い背景 | ontertiarycontainer |
| error | エラー状態 | onerror |
| errorcontainer | エラーの弱い背景 | onerrorcontainer |
| warning | 警告状態 | onwarning |
| warningcontainer | 警告の弱い背景 | onwarningcontainer |
| success | 成功状態 | onsuccess |
| successcontainer | 成功の弱い背景 | onsuccesscontainer |
| info | 情報状態 | oninfo |
| infocontainer | 情報の弱い背景 | oninfocontainer |
| background | ページ背景 | onbackground |
| surface | カード等の表面 | onsurface |
| surfacevariant | 弱い表面 | onsurfacevariant |
| outline | ボーダー | - |
| outlinevariant | 弱いボーダー | - |

### サーフェスコンテナ階層

5段階の表面レイヤー（z-indexの視覚的表現）:

```
surfacecontainerlowest  ← 最も低い（背景に近い）
surfacecontainerlow
surfacecontainer        ← 標準のカード
surfacecontainerhigh
surfacecontainerhighest ← 最も高い（モーダル等）
```

すべて `onsurface` をテキスト色として使用。

## ライトモード参考値

```css
:root {
  --primary: #0051e0;
  --on-primary: #faf8ff;
  --primary-container: #dbe1ff;
  --on-primary-container: #00174d;

  --secondary: #40617f;
  --on-secondary: #f7f9ff;

  --error: #bb0e45;
  --on-error: #fff8f7;

  --warning: #7d5800;
  --on-warning: #fff8f3;

  --success: #006b55;
  --on-success: #e6fff4;

  --background: #fefbff;
  --on-background: #171b27;
  --surface: #faf8ff;
  --on-surface: #171b27;

  --outline: #777777;
  --outline-variant: #c8c6c6;
}
```

## ダークモード参考値

```css
[data-theme="dark"] {
  --primary: #b5c4ff;
  --on-primary: #00297a;
  --primary-container: #003cac;
  --on-primary-container: #dbe1ff;

  --secondary: #a8caec;
  --on-secondary: #0b334f;

  --error: #ffb2bb;
  --on-error: #670021;

  --warning: #ffba28;
  --on-warning: #422c00;

  --success: #20ffce;
  --on-success: #00382b;

  --background: #171b27;
  --on-background: #d1d4e4;
  --surface: #222531;
  --on-surface: #c3c6d6;

  --outline: #464747;
  --outline-variant: #303030;
}
```

## on-トークンの自動解決ルール

1. `primary` → `onprimary`
2. `primarycontainer` → `onprimarycontainer`
3. `surfacecontainer*` → `onsurface`（全コンテナ共通）
4. `inversesurface` → `inverseonsurface`
5. `on-` で始まるトークンは逆引きで元の色を返す

## 既存プロジェクトへの適用ガイド

### Tailwindプロジェクトの場合

```js
// tailwind.config.js
module.exports = {
  theme: {
    extend: {
      colors: {
        primary: 'var(--primary)',
        'on-primary': 'var(--on-primary)',
        'primary-container': 'var(--primary-container)',
        surface: 'var(--surface)',
        'on-surface': 'var(--on-surface)',
        // ... 必要なロールのみ追加
      },
    },
  },
};
```

### ポイント

- すべての色に「on-」ペアを用意することでコントラスト比を保証
- container色は「弱い背景」として使い、テキストは on-container を使用
- surfaceの5段階で奥行きを表現（shadow不要のケースも）
