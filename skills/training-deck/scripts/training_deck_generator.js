// 研修スライドデッキ ジェネレータ (training-deck)
// tool-comparison-deck の編集マガジン風デザインを継承し、13 枚版に再構成。
// 1セッション = 13 スライド (録画動画 10 分 / ライブ研修 30-60 分想定):
//   01 COVER / 02 OPENING / 03 BACK OF ENVELOPE / 04 BEFORE-AFTER /
//   05 GOAL / 06 DEMO / 07 BLUEPRINT 3-STEP /
//   08-10 STEP DETAIL ×3 / 11 CAUTION / 12 USE SCENES / 13 WRAP UP

const pptxgen = require("pptxgenjs");
const fs = require("fs");
const path = require("path");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const SI = require("react-icons/si");
const FA = require("react-icons/fa");

// ============================================================
// 配色 (training-deck — tool-comparison-deck 由来)
// ============================================================
const C = {
  paper:     "FFFFFF",
  ink:       "111111",
  text:      "1F1F1F",
  textSoft:  "6B6B6B",
  textMuted: "AAAAAA",
  rule:      "E5E5E5",
  red:       "E54B30",
  cardBg:    "F4F2EC",
  okBg:      "F6F6F6",
};

const F_HEAD = "Hiragino Sans";
const F_BODY = "Hiragino Sans";
const F_NUM  = "Helvetica Neue";

// ============================================================
// アイコン
// ============================================================
const ASSET_DIR = path.join(__dirname, "assets");

const ICON_MAP = {
  // react-icons
  openai:     { lib: SI, key: "SiOpenai" },
  gemini:     { lib: SI, key: "SiGooglegemini" },
  copilot:    { lib: FA, key: "FaMicrosoft" },
  claude:     { lib: SI, key: "SiClaude" },
  google:     { lib: SI, key: "SiGoogle" },
  slack:      { lib: SI, key: "SiSlack" },
  notion:     { file: "notion.svg" },
  notebooklm: { file: "notebooklm.svg" },
  figma:      { file: "figma.svg" },
  // 文字マーク fallback
  whisper:    { mark: "W" },
  webhook:    { mark: "WH" },
  api:        { mark: "API" },
  excel:      { mark: "X" },
  word:       { mark: "W" },
  ppt:        { mark: "P" },
  zoom:       { mark: "Z" },
  teams:      { mark: "MS" },
  default:    { mark: "AI" },
};

async function iconToBase64(iconKey, color = C.ink, size = 256) {
  const meta = ICON_MAP[iconKey] || ICON_MAP.default;
  if (!meta) return null;

  if (meta.lib && meta.key) {
    const Comp = meta.lib[meta.key];
    if (!Comp) return null;
    const svg = ReactDOMServer.renderToStaticMarkup(
      React.createElement(Comp, { color: "#" + color, size: String(size) })
    );
    const buf = await sharp(Buffer.from(svg)).png().toBuffer();
    return "image/png;base64," + buf.toString("base64");
  }

  if (meta.file) {
    const filePath = path.join(ASSET_DIR, meta.file);
    if (!fs.existsSync(filePath)) return null;
    const ext = path.extname(meta.file).toLowerCase();
    if (ext === ".svg") {
      let svgContent = fs.readFileSync(filePath, "utf8");
      svgContent = svgContent
        .replace(/fill="(?!none)[^"]*"/g, `fill="#${color}"`)
        .replace(/<svg([^>]*)>/, (m, attrs) => {
          if (/fill=/.test(attrs)) return m;
          return `<svg${attrs} fill="#${color}">`;
        });
      const buf = await sharp(Buffer.from(svgContent), { density: 300 })
        .resize(size, size, { fit: "inside" })
        .png()
        .toBuffer();
      return "image/png;base64," + buf.toString("base64");
    } else {
      const buf = fs.readFileSync(filePath);
      return "image/png;base64," + buf.toString("base64");
    }
  }

  if (meta.mark) {
    const fontSize = meta.mark.length === 1 ? 140 : (meta.mark.length === 2 ? 100 : 70);
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
      <rect width="256" height="256" rx="32" fill="#${color}"/>
      <text x="128" y="148" text-anchor="middle" fill="#FFFFFF" font-family="Helvetica Neue, Arial, sans-serif" font-weight="700" font-size="${fontSize}">${meta.mark}</text>
    </svg>`;
    const buf = await sharp(Buffer.from(svg)).png().toBuffer();
    return "image/png;base64," + buf.toString("base64");
  }

  return null;
}

// ============================================================
// 入力
// ============================================================
const dataPath = process.argv[2];
if (!dataPath) {
  console.error("Usage: node training_deck_generator.js <data.json>");
  process.exit(1);
}
const D = JSON.parse(fs.readFileSync(dataPath, "utf8"));
if (!D.outputPath) {
  console.error("data.outputPath is required");
  process.exit(1);
}

// ============================================================
// プリフライト validation — 文字重なり・はみ出し対策の最後の砦
// 環境変数 SKIP_VALIDATE=1 で skip 可 (CI 等で個別に検証する場合)
// ============================================================
if (!process.env.SKIP_VALIDATE) {
  const { execFileSync } = require("child_process");
  const validatorPath = path.join(__dirname, "validate_data.js");
  if (fs.existsSync(validatorPath)) {
    try {
      execFileSync("node", [validatorPath, dataPath], { stdio: "inherit" });
    } catch (err) {
      console.error("\n❌ validate_data.js でエラー検出。修正してから再実行してください。");
      console.error("   (SKIP_VALIDATE=1 環境変数でスキップ可)");
      process.exit(1);
    }
  }
}

// ============================================================
// テキスト整形ヘルパー — はみ出し対策
// ============================================================

// 字数オーバー時に末尾を「…」で切り詰める
function truncate(text, maxLen) {
  if (!text || typeof text !== "string") return text;
  if (text.length <= maxLen) return text;
  return text.substring(0, maxLen - 1) + "…";
}

// テキスト推定幅 (inch) を字数とフォントサイズから粗く計算
// 日本語フル幅 ≈ font-size pt × 1.0 (pt × 0.0139 inch/pt × 1.0)
// 英数字半角 ≈ font-size pt × 0.55
function estimateTextWidth(text, fontSize) {
  if (!text) return 0;
  const fullW = (text.match(/[　-鿿＀-￯]/g) || []).length;
  const halfW = text.length - fullW;
  return (fullW * 1.0 + halfW * 0.55) * fontSize * 0.0139;
}

// 指定幅 (inch) に収まるよう、フォントサイズを段階的に下げる
function autoFitFontSize(text, widthInch, baseFontSize, minFontSize = 8) {
  let size = baseFontSize;
  while (size > minFontSize && estimateTextWidth(text, size) > widthInch) {
    size -= 1;
  }
  return size;
}

// ============================================================
// メイン
// ============================================================
async function main() {
  // アイコンキャッシュ
  const iconCache = {};
  const collectIcons = (obj) => {
    if (!obj) return;
    if (typeof obj === "string") return;
    if (Array.isArray(obj)) { obj.forEach(collectIcons); return; }
    if (obj.icon) iconCache[obj.icon] = null;
    if (obj.tool) iconCache[String(obj.tool).toLowerCase()] = null;
    Object.values(obj).forEach(collectIcons);
  };
  collectIcons(D);
  for (const key of Object.keys(iconCache)) {
    iconCache[key] = await iconToBase64(key);
  }

  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.3 x 7.5
  pres.author = "training-deck";
  pres.title = D.videoTitle || "研修スライド";

  // ----------------------------------------------------------
  // 動的アウトライン — 内容に応じてスライド数を伸縮
  // ----------------------------------------------------------
  function buildOutline(D) {
    // ユーザーが明示的に outline を指定していればそれを採用
    if (Array.isArray(D.outline) && D.outline.length > 0) {
      return D.outline;
    }
    // データの存在から自動判定
    const order = [];
    order.push("cover"); // always
    if (D.openingHeadline || (D.openingStory && D.openingStory.length)) order.push("opening");
    if (D.backOfEnvelope) order.push("boe");
    if (D.beforeAfter) order.push("ba");
    if (D.judgments && D.judgments.length) order.push("goal");
    if (D.demo && (D.demo.headline || (D.demo.points && D.demo.points.length))) order.push("demo");
    if (D.blueprint && D.blueprint.steps && D.blueprint.steps.length) order.push("blueprint");
    if (D.stepDetails && D.stepDetails.length) {
      // ステップ詳細は配列の長さぶん展開
      D.stepDetails.forEach((_, idx) => order.push(`step:${idx}`));
    }
    if (D.cautionNg || (D.cautionOks && D.cautionOks.length)) order.push("caution");
    if (D.useScenes && D.useScenes.length) order.push("useScenes");
    order.push("wrap"); // always
    return order;
  }

  const slideOrder = buildOutline(D);
  const TOTAL_PAGES = slideOrder.length;
  let pageCounter = 0;
  const PAGE_INFO = (sectionShort) => {
    pageCounter += 1;
    return {
      page: pageCounter,
      total: TOTAL_PAGES,
      footer: `${sectionShort.toUpperCase()}      ${String(pageCounter).padStart(2, "0")} — ${String(TOTAL_PAGES).padStart(2, "0")}${pageCounter === TOTAL_PAGES ? " · END" : ""}`,
    };
  };

  // ----------------------------------------------------------
  // 共通コンポーネント
  // ----------------------------------------------------------
  function topLabel(s, num, label, rightText) {
    s.addText([
      { text: String(num).padStart(2, "0"), options: { color: C.red, bold: false, charSpacing: 2 } },
      { text: "  " + label.toUpperCase(), options: { color: C.text, bold: false, charSpacing: 3 } },
    ], {
      x: 0.7, y: 0.55, w: 8, h: 0.35,
      fontSize: 11, fontFace: F_HEAD, valign: "middle", margin: 0,
    });
    if (rightText) {
      s.addText(rightText, {
        x: 6.0, y: 0.55, w: 6.6, h: 0.35,
        fontSize: 11, fontFace: F_HEAD, color: C.textSoft, charSpacing: 2,
        align: "right", valign: "middle", margin: 0,
      });
    }
  }

  function bigHeadline(s, text, y = 1.0, sizeOverride) {
    const W_INCH = 12.0;
    const len = (text || "").length;
    let size = sizeOverride || 40;
    if (!sizeOverride) {
      if (len > 22) size = 36;
      if (len > 30) size = 32;
      if (len > 40) size = 26;
      if (len > 50) size = 22;
    }
    // さらに推定幅で再調整 (はみ出し対策)
    size = autoFitFontSize(text, W_INCH - 0.2, size, 18);
    s.addText(text, {
      x: 0.7, y, w: W_INCH, h: 1.4,
      fontSize: size, fontFace: F_HEAD, color: C.ink, bold: true,
      align: "left", valign: "top", margin: 0,
    });
  }

  function hRule(s, y, x = 0.7, w = 11.9, color = C.rule, weight = 0.75) {
    s.addShape(pres.shapes.LINE, {
      x, y, w, h: 0,
      line: { color, width: weight },
    });
  }

  function pageFooter(s, footerText) {
    hRule(s, 7.05, 0.7, 11.9, C.rule, 0.5);
    const parts = footerText.split(/ {3,}/);
    s.addText(parts[0] || "", {
      x: 0.7, y: 7.15, w: 6, h: 0.3,
      fontSize: 10, fontFace: F_HEAD, color: C.textSoft,
      charSpacing: 3, valign: "middle", margin: 0,
    });
    if (parts[1]) {
      s.addText(parts[1], {
        x: 6.6, y: 7.15, w: 6.0, h: 0.3,
        fontSize: 10, fontFace: F_NUM, color: C.textSoft,
        align: "right", valign: "middle", margin: 0,
      });
    }
  }

  function setBg(s) { s.background = { color: C.paper }; }

  // ハイライト自動装飾 (黄背景 / 赤下線 / 赤太字 の3モード)
  function buildHighlightedRichText(text, highlights = [], baseOpts = {}) {
    if (!highlights || highlights.length === 0) {
      return [{ text, options: baseOpts }];
    }
    let segments = [{ text, opts: baseOpts }];
    highlights.forEach((h) => {
      const mark = typeof h === "string" ? h : h.text;
      const mode = typeof h === "string" ? "highlight" : (h.mode || "highlight");
      if (!mark) return;
      const newSegs = [];
      segments.forEach((seg) => {
        const idx = seg.text.indexOf(mark);
        if (idx === -1) { newSegs.push(seg); return; }
        if (idx > 0) newSegs.push({ text: seg.text.slice(0, idx), opts: seg.opts });
        const opts = { ...seg.opts };
        if (mode === "highlight") {
          opts.highlight = "FFE872";
          opts.bold = true;
        } else if (mode === "underline") {
          opts.underline = { style: "sng", color: C.red };
          opts.color = C.red;
          opts.bold = true;
        } else if (mode === "redbold") {
          opts.color = C.red;
          opts.bold = true;
        }
        newSegs.push({ text: mark, opts });
        if (idx + mark.length < seg.text.length) {
          newSegs.push({ text: seg.text.slice(idx + mark.length), opts: seg.opts });
        }
      });
      segments = newSegs;
    });
    return segments.map(s => ({ text: s.text, options: s.opts }));
  }

  // 番号 prefix の赤数字
  function redNumber(s, num, x, y, size = 18) {
    s.addText(String(num).padStart(2, "0"), {
      x, y, w: 0.7, h: 0.4,
      fontSize: size, fontFace: F_NUM, color: C.red, bold: true,
      align: "left", valign: "middle", margin: 0,
    });
  }

  // ----------------------------------------------------------
  // スピーカーノート ビルダー
  // 各スライドに対応する講師トーク (動画ならセリフ全文 / ライブならキーフレーズ) を
  // 自動で組み立てる。D.notes.<slideKey> が指定されていればそれを優先する。
  // ----------------------------------------------------------
  function note(slideKey) {
    const N = D.notes || {};
    if (N[slideKey]) return String(N[slideKey]);
    return composeAutoNotes(slideKey);
  }

  function composeAutoNotes(key) {
    const lines = [];
    const j = (arr) => Array.isArray(arr) ? arr.filter(Boolean).join("\n") : "";
    switch (key) {
      case "cover": {
        lines.push(`【今日のテーマ】 ${D.videoTitle || ""}`);
        if (D.coverEditorial) lines.push(`「${D.coverEditorial}」`);
        if (D.target) lines.push(`対象: ${D.target}`);
        if (D.duration) lines.push(`想定時間: ${D.duration} 分`);
        lines.push("\n[トーク開始]\n");
        lines.push(`今日は「${D.videoTitle}」をテーマに、${D.duration || 10} 分でお届けします。`);
        if (D.target) lines.push(`特に ${D.target} の方に向けた内容です。`);
        return lines.join("\n");
      }
      case "opening": {
        lines.push(`【01 OPENING — 現場の風景】`);
        if (D.openingHeadline) lines.push(D.openingHeadline);
        if (D.openingStory && D.openingStory[0]) lines.push(`\n「${D.openingStory[0]}」`);
        const rest = (D.openingStory || []).slice(1);
        if (rest.length) lines.push(`\n${rest.join("\n")}`);
        lines.push(`\n[トークの狙い] 受講者の "あるある" を引き出して共感を得る。`);
        return lines.join("\n");
      }
      case "boe": {
        const boe = D.backOfEnvelope || {};
        lines.push(`【02 BACK OF ENVELOPE — 試算】`);
        if (D.backOfEnvelopeHeadline) lines.push(D.backOfEnvelopeHeadline);
        if (boe.factor1) lines.push(`${boe.factor1.label || "F1"}: ${boe.factor1.value}${boe.factor1.unit || ""}`);
        if (boe.factor2) lines.push(`${boe.factor2.label || "F2"}: ${boe.factor2.value}${boe.factor2.unit || ""}`);
        if (boe.total) lines.push(`合計: ${boe.total.value}${boe.total.unit || ""}${boe.total.suffix || ""}`);
        if (Array.isArray(boe.commentMain)) lines.push(`\n${boe.commentMain.map(s => s.text).join("")}`);
        if (boe.commentSub) lines.push(boe.commentSub);
        return lines.join("\n");
      }
      case "ba": {
        const ba = D.beforeAfter || {};
        lines.push(`【03 BEFORE / AFTER — 改善イメージ】`);
        if (ba.headline) lines.push(ba.headline);
        if (Array.isArray(ba.before)) lines.push(`\nBefore: ${ba.before.join(" → ")}`);
        if (Array.isArray(ba.after)) lines.push(`After:  ${ba.after.join(" → ")}`);
        if (ba.improvement) {
          const imp = ba.improvement;
          const rate = imp.rate || ((imp.from && imp.to) ? `${Math.round((1 - imp.to/imp.from)*100)}%削減` : "");
          lines.push(`\n${imp.from || ""}${imp.unit || ""} → ${imp.to || ""}${imp.unit || ""} (${rate})`);
        }
        return lines.join("\n");
      }
      case "goal": {
        lines.push(`【04 GOAL — 持ち帰る判断軸】`);
        if (D.goalHeadline) lines.push(D.goalHeadline);
        (D.judgments || []).forEach((g, i) => {
          lines.push(`Q${i + 1}. ${g.label} → ${g.tool} (${g.reason || ""})`);
        });
        return lines.join("\n");
      }
      case "demo": {
        const dm = D.demo || {};
        lines.push(`【05 DEMO — 完成形を先に見せる】`);
        if (dm.headline) lines.push(dm.headline);
        (dm.points || []).forEach((p, i) => {
          lines.push(`POINT ${String(i + 1).padStart(2, "0")} ${p.title}: ${p.body}`);
        });
        lines.push(`\n[トークの狙い] 完成形を 30 秒以内で見せて、興味を引く。`);
        return lines.join("\n");
      }
      case "blueprint": {
        const bp = D.blueprint || {};
        lines.push(`【06 BLUEPRINT — 3 ステップ全体像】`);
        if (bp.headline) lines.push(bp.headline);
        (bp.steps || []).forEach((s, i) => {
          lines.push(`STEP ${s.no || String(i + 1).padStart(2, "0")} ${s.title} - ${s.tool} → ${s.outcome}`);
        });
        return lines.join("\n");
      }
      case "step1":
      case "step2":
      case "step3": {
        const idx = parseInt(key.replace("step", ""), 10) - 1;
        const sd = (D.stepDetails || [])[idx] || {};
        lines.push(`【0${7 + idx} STEP ${String(idx + 1).padStart(2, "0")} 詳細 — ${sd.title || ""}】`);
        lines.push(`画面: ${sd.screenLabel || ""}`);
        if (sd.operation) lines.push(`\n■ 操作\n${sd.operation}`);
        if (sd.talk) lines.push(`\n■ トーク\n${sd.talk}`);
        if (sd.trap) lines.push(`\n⚠️ 落とし穴: ${sd.trap}`);
        return lines.join("\n");
      }
      case "caution": {
        lines.push(`【10 CAUTION — 注意点】`);
        if (D.cautionHeadline) lines.push(D.cautionHeadline);
        if (D.cautionNg) lines.push(`\nNG: ${D.cautionNg}`);
        if (Array.isArray(D.cautionOks)) {
          lines.push(`\nOK 対策:`);
          D.cautionOks.forEach((ok, i) => lines.push(`${i + 1}. ${ok}`));
        }
        return lines.join("\n");
      }
      case "useScenes": {
        lines.push(`【11 USE SCENES — 活用シーン】`);
        if (D.useScenesHeadline) lines.push(D.useScenesHeadline);
        (D.useScenes || []).forEach((sc) => {
          lines.push(`- ${sc.label}: ${sc.body}`);
        });
        return lines.join("\n");
      }
      case "wrap": {
        lines.push(`【12 WRAP UP — 持ち帰り】`);
        if (D.wrapHeadline) lines.push(D.wrapHeadline);
        (D.wrapTakeaways || []).forEach((t, i) => lines.push(`${i + 1}. ${t}`));
        if (D.nextEp) {
          lines.push(`\n[次回] Video ${D.nextEp.num || "??"} - ${D.nextEp.title || ""}`);
          if (D.nextEp.hook) lines.push(`「${D.nextEp.hook}」`);
        }
        return lines.join("\n");
      }
      default:
        return "";
    }
  }

  // ----------------------------------------------------------
  // SLIDE 01: COVER (表紙)
  // ----------------------------------------------------------
  function addCover() {
    const s = pres.addSlide();
    setBg(s);
    pageCounter += 1;

    hRule(s, 0.55, 0.7, 11.9, C.rule, 0.5);
    hRule(s, 6.95, 0.7, 11.9, C.rule, 0.5);

    // 上部: 講座 / セッション番号
    const courseLine = `${D.course || "AI活用研修"}    ·    Video ${D.videoNo || "01"}    ·    ${D.duration || 10} min`;
    s.addText(courseLine, {
      x: 0.7, y: 0.85, w: 11.9, h: 0.35,
      fontSize: 11, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3,
      valign: "middle", margin: 0,
    });

    // 中央: タイトル
    const fullTitle = D.videoTitle || D.title || "";
    let line1 = fullTitle, line2 = "";
    const splitChars = ["！", "!", "。", "、", "、 "];
    for (const ch of splitChars) {
      const idx = fullTitle.indexOf(ch);
      if (idx > 4 && idx < fullTitle.length - 4) {
        line1 = fullTitle.substring(0, idx + 1);
        line2 = fullTitle.substring(idx + 1).trim();
        break;
      }
    }
    const maxLen = Math.max(line1.length, line2.length || 0);
    let titleFont = 40;
    if (maxLen > 18) titleFont = 36;
    if (maxLen > 22) titleFont = 32;
    if (maxLen > 26) titleFont = 28;
    if (maxLen > 30) titleFont = 24;
    s.addText(line2 ? `${line1}\n${line2}` : line1, {
      x: 0.9, y: 2.0, w: 11.5, h: 3.0,
      fontSize: titleFont, fontFace: F_HEAD, color: C.ink, bold: true,
      valign: "middle", margin: 0, lineSpacingMultiple: 1.25,
    });

    // 下部: editorial サブタイトル
    if (D.coverEditorial) {
      s.addText(`「${D.coverEditorial}」`, {
        x: 0.9, y: 5.3, w: 11.5, h: 0.6,
        fontSize: 16, fontFace: F_HEAD, color: C.textSoft, italic: true,
        valign: "middle", margin: 0,
      });
    }

    // 右下: ターゲット職種
    const target = D.target || "";
    if (target) {
      hRule(s, 5.85, 5.5, 7.1, C.rule, 0.5);
      s.addText(`FOR  ${target.toUpperCase()}`, {
        x: 5.5, y: 5.95, w: 7.1, h: 0.45,
        fontSize: 11, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3,
        align: "right", valign: "middle", margin: 0,
      });
    }

    s.addNotes(note("cover"));
  }

  // ----------------------------------------------------------
  // SLIDE 02: OPENING (現場あるある)
  // ----------------------------------------------------------
  function addOpening() {
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO("opening");

    topLabel(s, "01", "OPENING / 現場の風景", null);
    bigHeadline(s, D.openingHeadline || "毎週、その作業に時間をかけていませんか？");

    hRule(s, 2.8);

    // 左: 引用
    const story = D.openingStory || ["「終業30分前。あの作業だけが残ってる…」"];
    s.addText(`「${story[0]}」`, {
      x: 0.7, y: 3.2, w: 7.0, h: 0.6,
      fontSize: 18, fontFace: F_HEAD, color: C.ink, bold: true, margin: 0,
    });
    const bodyLines = story.slice(1);
    s.addText(bodyLines.join(" "), {
      x: 0.7, y: 4.1, w: 7.0, h: 1.8,
      fontSize: 13, fontFace: F_BODY, color: C.text,
      valign: "top", margin: 0, lineSpacingMultiple: 1.6,
    });

    // 右: シンプルなイラスト枠 (シーンの ASCII 風 mockup)
    s.addText("FIG.01 / SCENE", {
      x: 8.5, y: 3.0, w: 4.0, h: 0.3,
      fontSize: 10, fontFace: F_HEAD, color: C.textMuted, charSpacing: 3, margin: 0,
    });
    s.addShape(pres.shapes.RECTANGLE, {
      x: 8.5, y: 3.4, w: 4.0, h: 2.2,
      fill: { color: C.paper }, line: { color: C.text, width: 0.75 },
    });
    [0, 1, 2].forEach((i) => {
      s.addShape(pres.shapes.OVAL, {
        x: 8.65 + i * 0.18, y: 3.52, w: 0.08, h: 0.08,
        fill: { color: C.text }, line: { color: C.text, width: 0 },
      });
    });
    [0, 1, 2].forEach((i) => {
      s.addShape(pres.shapes.RECTANGLE, {
        x: 8.7, y: 3.85 + i * 0.18, w: 2.5 - i * 0.5, h: 0.04,
        fill: { color: C.textMuted }, line: { color: C.textMuted, width: 0 },
      });
    });
    s.addShape(pres.shapes.RECTANGLE, {
      x: 8.7, y: 4.8, w: 0.9, h: 0.22,
      fill: { color: C.red }, line: { color: C.red, width: 0 },
    });

    // シーンラベル (時間帯)
    const sceneTime = D.sceneTime || "10:14 AM";
    s.addShape(pres.shapes.RECTANGLE, {
      x: 9.0, y: 5.7, w: 0.9, h: 0.22,
      fill: { color: C.paper }, line: { color: C.text, width: 0.5 },
    });
    s.addText(sceneTime, {
      x: 9.0, y: 5.7, w: 0.9, h: 0.22,
      fontSize: 8, fontFace: F_NUM, color: C.text,
      align: "center", valign: "middle", margin: 0,
    });

    s.addNotes(note("opening"));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // SLIDE 03: BACK OF ENVELOPE (試算)
  // ----------------------------------------------------------
  function addBackOfEnvelope() {
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO("back of envelope");

    topLabel(s, "02", "BACK OF ENVELOPE", null);
    bigHeadline(s, D.backOfEnvelopeHeadline || "手作業の、試算。");
    hRule(s, 2.5);

    const boe = D.backOfEnvelope || {
      factor1: { label: "PER TASK", value: "40", unit: "分" },
      factor2: { label: "WEEKLY",   value: "3",  unit: "回" },
      total:   { label: "MONTHLY",  value: "8",  unit: "時間", suffix: "の作業" },
      commentMain: [
        { text: "本来やりたい仕事の時間が、" },
        { text: "この作業", bold: true },
        { text: "に消えている。" },
      ],
      commentSub: "1ヶ月単位で見ると、無視できない量。",
    };

    const f1Val = String(boe.factor1.value);
    const f2Val = String(boe.factor2.value);
    const totalVal = String(boe.total.value);
    const factorSize = f1Val.length >= 4 ? 56 : (f1Val.length === 3 ? 72 : 92);
    const factor2Size = f2Val.length >= 4 ? 56 : (f2Val.length === 3 ? 72 : 92);
    const totalSize = totalVal.length >= 3 ? 56 : 72;
    const f1Width = f1Val.length * factorSize * 0.6 / 72;
    const f2Width = f2Val.length * factor2Size * 0.6 / 72;

    s.addText(boe.factor1.label, { x: 0.7, y: 2.9, w: 2.4, h: 0.3, fontSize: 10, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3, margin: 0 });
    s.addText(f1Val, { x: 0.7, y: 3.25, w: 2.0, h: 1.3, fontSize: factorSize, fontFace: F_NUM, color: C.ink, bold: true, margin: 0 });
    s.addText(boe.factor1.unit, { x: 0.7 + f1Width + 0.1, y: 4.1, w: 1.0, h: 0.45, fontSize: 14, fontFace: F_BODY, color: C.textSoft, valign: "middle", margin: 0 });

    s.addText("×", { x: 2.85, y: 3.25, w: 0.5, h: 1.3, fontSize: 38, fontFace: F_NUM, color: C.textMuted, align: "center", valign: "middle", margin: 0 });

    s.addText(boe.factor2.label, { x: 3.4, y: 2.9, w: 2.4, h: 0.3, fontSize: 10, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3, margin: 0 });
    s.addText(f2Val, { x: 3.4, y: 3.25, w: 2.0, h: 1.3, fontSize: factor2Size, fontFace: F_NUM, color: C.ink, bold: true, margin: 0 });
    s.addText(boe.factor2.unit, { x: 3.4 + f2Width + 0.1, y: 4.1, w: 1.0, h: 0.45, fontSize: 14, fontFace: F_BODY, color: C.textSoft, valign: "middle", margin: 0 });

    hRule(s, 4.9, 0.7, 5.5);

    s.addText(boe.total.label, { x: 0.7, y: 5.1, w: 1.4, h: 0.3, fontSize: 10, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3, margin: 0 });
    s.addText([
      { text: totalVal + " ", options: { fontSize: totalSize, color: C.ink, bold: true } },
      { text: (boe.total.unit || "") + " ", options: { fontSize: 16, color: C.textSoft } },
      { text: boe.total.suffix || "", options: { fontSize: totalSize - 12, color: C.red, bold: true } },
    ], {
      x: 0.7, y: 5.35, w: 5.5, h: 1.0,
      fontFace: F_NUM, valign: "top", margin: 0,
    });

    s.addShape(pres.shapes.LINE, {
      x: 7.3, y: 2.9, w: 0, h: 3.4,
      line: { color: C.text, width: 0.75 },
    });
    s.addText(boe.commentMain.map(seg => ({
      text: seg.text,
      options: {
        color: seg.bold ? C.ink : C.text,
        bold: !!seg.bold,
        fontSize: 16,
      },
    })), {
      x: 7.6, y: 3.0, w: 5.0, h: 1.6,
      fontFace: F_HEAD, valign: "top", margin: 0, lineSpacingMultiple: 1.5,
    });
    if (boe.commentSub) {
      s.addText(boe.commentSub, {
        x: 7.6, y: 5.0, w: 5.0, h: 1.0,
        fontSize: 12, fontFace: F_BODY, color: C.textSoft,
        valign: "top", margin: 0, lineSpacingMultiple: 1.5,
      });
    }

    s.addNotes(note("boe"));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // SLIDE 04: BEFORE / AFTER (新規)
  // ----------------------------------------------------------
  function addBeforeAfter() {
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO("before / after");

    topLabel(s, "03", "BEFORE / AFTER", null);
    const ba = D.beforeAfter || {};
    bigHeadline(s, ba.headline || "手作業を、AIで置き換えるとどうなるか。");
    hRule(s, 2.6);

    // 左カラム: BEFORE (黒)
    s.addText("BEFORE", {
      x: 0.7, y: 2.85, w: 5.7, h: 0.4,
      fontSize: 12, fontFace: F_HEAD, color: C.textSoft, charSpacing: 4,
      bold: true, margin: 0,
    });
    s.addShape(pres.shapes.RECTANGLE, {
      x: 0.7, y: 3.3, w: 5.7, h: 3.5,
      fill: { color: C.paper }, line: { color: C.rule, width: 0.75 },
    });
    const beforeItems = ba.before || ["手作業1", "手作業2", "手作業3"];
    beforeItems.forEach((item, i) => {
      const y = 3.55 + i * 0.85;
      redNumber(s, i + 1, 0.95, y, 18);
      s.addText(item, {
        x: 1.7, y: y - 0.05, w: 4.5, h: 0.5,
        fontSize: 14, fontFace: F_BODY, color: C.ink,
        valign: "middle", margin: 0,
      });
    });

    // 矢印
    s.addText("→", {
      x: 6.4, y: 4.7, w: 0.5, h: 0.7,
      fontSize: 36, fontFace: F_NUM, color: C.red, bold: true,
      align: "center", valign: "middle", margin: 0,
    });

    // 右カラム: AFTER (赤アクセント)
    s.addText("AFTER", {
      x: 6.9, y: 2.85, w: 5.7, h: 0.4,
      fontSize: 12, fontFace: F_HEAD, color: C.red, charSpacing: 4,
      bold: true, margin: 0,
    });
    s.addShape(pres.shapes.RECTANGLE, {
      x: 6.9, y: 3.3, w: 5.7, h: 3.5,
      fill: { color: C.cardBg }, line: { color: C.red, width: 1.0 },
    });
    const afterItems = ba.after || ["AI処理1", "AI処理2", "確認のみ"];
    afterItems.forEach((item, i) => {
      const y = 3.55 + i * 0.85;
      redNumber(s, i + 1, 7.15, y, 18);
      s.addText(item, {
        x: 7.9, y: y - 0.05, w: 4.5, h: 0.5,
        fontSize: 14, fontFace: F_BODY, color: C.ink, bold: true,
        valign: "middle", margin: 0,
      });
    });

    // 改善率 (右下に大きく)
    if (ba.improvement) {
      const imp = ba.improvement;
      const rate = imp.rate || `${Math.round((1 - imp.to / imp.from) * 100)}%`;
      s.addText([
        { text: `${imp.from}${imp.unit || "分"} `, options: { fontSize: 18, color: C.textSoft, bold: false } },
        { text: "→ ", options: { fontSize: 18, color: C.textMuted } },
        { text: `${imp.to}${imp.unit || "分"} `, options: { fontSize: 24, color: C.ink, bold: true } },
        { text: `(${rate}削減)`, options: { fontSize: 14, color: C.red, bold: true } },
      ], {
        x: 6.9, y: 6.45, w: 5.7, h: 0.4,
        fontFace: F_NUM, align: "right", valign: "middle", margin: 0,
      });
    }

    s.addNotes(note("ba"));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // SLIDE 05: GOAL (持ち帰る判断基準)
  // ----------------------------------------------------------
  function addGoal() {
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO("goal");

    topLabel(s, "04", "GOAL / 今日の持ち帰り", null);
    bigHeadline(s, D.goalHeadline || "今日のゴールは、判断軸を 3 つ持って帰ること。");
    hRule(s, 2.7);

    const judgments = D.judgments || [
      { label: "どこから自動化するか", tool: "STEP 01", reason: "最初にやることを明確に" },
      { label: "何を任せるか",         tool: "STEP 02", reason: "AIに任せる範囲を決める" },
      { label: "どう運用するか",       tool: "STEP 03", reason: "現場で続く形にする" },
    ];

    const cardW = 3.85;
    const gap = 0.2;
    const startX = (13.3 - (cardW * 3 + gap * 2)) / 2;

    judgments.slice(0, 3).forEach((j, i) => {
      const x = startX + i * (cardW + gap);
      const y = 3.0;
      s.addShape(pres.shapes.RECTANGLE, {
        x, y, w: cardW, h: 3.5,
        fill: { color: C.paper }, line: { color: C.rule, width: 0.75 },
      });
      // ラベル番号
      s.addText(`Q${i + 1}`, {
        x: x + 0.3, y: y + 0.25, w: 0.7, h: 0.4,
        fontSize: 14, fontFace: F_NUM, color: C.red, bold: true, margin: 0,
      });
      // 判断軸の質問
      s.addText(j.label, {
        x: x + 0.3, y: y + 0.75, w: cardW - 0.6, h: 1.0,
        fontSize: 18, fontFace: F_HEAD, color: C.ink, bold: true,
        valign: "top", margin: 0, lineSpacingMultiple: 1.3,
      });
      hRule(s, y + 1.95, x + 0.3, cardW - 0.6, C.rule, 0.5);
      // 答え (key tool / concept)
      s.addText("→", {
        x: x + 0.3, y: y + 2.1, w: 0.5, h: 0.4,
        fontSize: 16, fontFace: F_NUM, color: C.red, margin: 0,
      });
      s.addText(j.tool, {
        x: x + 0.7, y: y + 2.05, w: cardW - 1.0, h: 0.5,
        fontSize: 16, fontFace: F_HEAD, color: C.ink, bold: true,
        valign: "middle", margin: 0,
      });
      // 理由
      s.addText(j.reason, {
        x: x + 0.3, y: y + 2.65, w: cardW - 0.6, h: 0.7,
        fontSize: 11, fontFace: F_BODY, color: C.textSoft,
        valign: "top", margin: 0, lineSpacingMultiple: 1.5,
      });
    });

    s.addNotes(note("goal"));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // SLIDE 06: DEMO (見せ場)
  // ----------------------------------------------------------
  function addDemo() {
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO("demo");

    topLabel(s, "05", "DEMO / 完成形を先に見る", null);
    const demo = D.demo || {};
    bigHeadline(s, demo.headline || "完成形：3分で、レポート1本。");
    hRule(s, 2.7);

    // 左: スクショ枠 (実際のスクショがあれば addImage、なければ ASCII mockup)
    if (demo.screenshotPath && fs.existsSync(path.resolve(path.dirname(dataPath), demo.screenshotPath))) {
      s.addImage({
        path: path.resolve(path.dirname(dataPath), demo.screenshotPath),
        x: 0.7, y: 3.0, w: 6.5, h: 3.8,
      });
    } else {
      // mockup
      s.addText("FIG.02 / DEMO", {
        x: 0.7, y: 3.0, w: 6.5, h: 0.3,
        fontSize: 10, fontFace: F_HEAD, color: C.textMuted, charSpacing: 3, margin: 0,
      });
      s.addShape(pres.shapes.RECTANGLE, {
        x: 0.7, y: 3.4, w: 6.5, h: 3.4,
        fill: { color: C.paper }, line: { color: C.text, width: 0.75 },
      });
      // browser-like
      [0, 1, 2].forEach((i) => {
        s.addShape(pres.shapes.OVAL, {
          x: 0.85 + i * 0.18, y: 3.55, w: 0.08, h: 0.08,
          fill: { color: C.text }, line: { color: C.text, width: 0 },
        });
      });
      [0, 1, 2, 3].forEach((i) => {
        s.addShape(pres.shapes.RECTANGLE, {
          x: 0.95, y: 4.0 + i * 0.55, w: 5.5 - i * 0.3, h: 0.06,
          fill: { color: C.textMuted }, line: { color: C.textMuted, width: 0 },
        });
      });
      s.addShape(pres.shapes.RECTANGLE, {
        x: 0.95, y: 6.4, w: 1.4, h: 0.32,
        fill: { color: C.red }, line: { color: C.red, width: 0 },
      });
      s.addText("実行", {
        x: 0.95, y: 6.4, w: 1.4, h: 0.32,
        fontSize: 11, fontFace: F_HEAD, color: C.paper, bold: true,
        align: "center", valign: "middle", margin: 0,
      });
    }

    // 右: 注目ポイント 3 つ
    s.addText("注目ポイント", {
      x: 7.5, y: 3.0, w: 5.0, h: 0.4,
      fontSize: 11, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3,
      margin: 0,
    });
    const points = demo.points || [
      { shortLabel: "POINT 01", title: "操作はシンプル", body: "1クリックで処理開始" },
      { shortLabel: "POINT 02", title: "AIが自動整形", body: "形式を統一して出力" },
      { shortLabel: "POINT 03", title: "確認のみで完成", body: "あとは送るだけ" },
    ];
    points.slice(0, 3).forEach((p, i) => {
      const y = 3.5 + i * 1.1;
      s.addText(p.shortLabel || `POINT ${String(i + 1).padStart(2, "0")}`, {
        x: 7.5, y, w: 5.0, h: 0.3,
        fontSize: 9, fontFace: F_NUM, color: C.red, charSpacing: 3,
        margin: 0,
      });
      s.addText(p.title, {
        x: 7.5, y: y + 0.3, w: 5.0, h: 0.4,
        fontSize: 15, fontFace: F_HEAD, color: C.ink, bold: true,
        margin: 0,
      });
      s.addText(p.body, {
        x: 7.5, y: y + 0.7, w: 5.0, h: 0.4,
        fontSize: 11, fontFace: F_BODY, color: C.textSoft,
        valign: "top", margin: 0,
      });
    });

    s.addNotes(note("demo"));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // SLIDE 07: BLUEPRINT (2-5 ステップ可変)
  // ----------------------------------------------------------
  function addBlueprint3Step() {
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO("blueprint");

    const bp = D.blueprint || {};
    const stepsRaw = bp.steps || [
      { no: "01", title: "準備",   tool: "ChatGPT",  outcome: "下準備" },
      { no: "02", title: "処理",   tool: "AI実行",   outcome: "中間結果" },
      { no: "03", title: "共有",   tool: "Output",   outcome: "完成物" },
    ];
    const N = Math.max(2, Math.min(stepsRaw.length, 5)); // 2-5 ステップ
    const steps = stepsRaw.slice(0, N);

    topLabel(s, "06", `BLUEPRINT / ${N} ステップで完成`, null);
    bigHeadline(s, bp.headline || `${N}ステップで完成。`);
    hRule(s, 2.7);

    // ステップ数に応じてカード幅を調整
    const totalW = 12.0;
    const gap = N <= 3 ? 0.4 : 0.25;
    const cardW = (totalW - gap * (N - 1)) / N;
    const startX = (13.3 - (cardW * N + gap * (N - 1))) / 2;
    const cardY = 3.0;
    const cardH = 3.6;

    // フォントサイズを N に応じて調整
    const titleSize = N <= 3 ? 22 : (N === 4 ? 18 : 16);
    const toolSize = N <= 3 ? 14 : 12;
    const outcomeSize = N <= 3 ? 12 : 11;

    steps.forEach((step, i) => {
      const x = startX + i * (cardW + gap);

      s.addShape(pres.shapes.RECTANGLE, {
        x, y: cardY, w: cardW, h: cardH,
        fill: { color: C.paper }, line: { color: C.rule, width: 0.75 },
      });

      // STEP 番号 (大きく赤)
      s.addText(`STEP ${step.no || String(i + 1).padStart(2, "0")}`, {
        x: x + 0.3, y: cardY + 0.3, w: cardW - 0.6, h: 0.4,
        fontSize: 11, fontFace: F_HEAD, color: C.red, charSpacing: 3,
        bold: true, margin: 0,
      });

      // タイトル
      s.addText(step.title, {
        x: x + 0.3, y: cardY + 0.8, w: cardW - 0.6, h: 0.8,
        fontSize: titleSize, fontFace: F_HEAD, color: C.ink, bold: true,
        valign: "top", margin: 0, lineSpacingMultiple: 1.3,
      });

      hRule(s, cardY + 1.85, x + 0.3, cardW - 0.6, C.rule, 0.5);

      // ツール
      s.addText("USING", {
        x: x + 0.3, y: cardY + 2.05, w: cardW - 0.6, h: 0.25,
        fontSize: 9, fontFace: F_HEAD, color: C.textMuted, charSpacing: 3, margin: 0,
      });
      s.addText(step.tool, {
        x: x + 0.3, y: cardY + 2.35, w: cardW - 0.6, h: 0.4,
        fontSize: toolSize, fontFace: F_HEAD, color: C.ink, bold: true,
        valign: "top", margin: 0,
      });

      // 成果物
      s.addText("OUTCOME", {
        x: x + 0.3, y: cardY + 2.85, w: cardW - 0.6, h: 0.25,
        fontSize: 9, fontFace: F_HEAD, color: C.textMuted, charSpacing: 3, margin: 0,
      });
      s.addText(step.outcome, {
        x: x + 0.3, y: cardY + 3.15, w: cardW - 0.6, h: 0.4,
        fontSize: outcomeSize, fontFace: F_BODY, color: C.text,
        valign: "top", margin: 0,
      });

      // 矢印 (最後以外)
      if (i < N - 1) {
        const arrowX = x + cardW + 0.05;
        s.addText("→", {
          x: arrowX, y: cardY + cardH / 2 - 0.2, w: 0.3, h: 0.4,
          fontSize: 24, fontFace: F_NUM, color: C.red, bold: true,
          align: "center", valign: "middle", margin: 0,
        });
      }
    });

    s.addNotes(note("blueprint"));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // SLIDE 08-10: STEP DETAIL (新規 / 3 回呼ばれる)
  // ----------------------------------------------------------
  function addStepDetail(step, idx) {
    // step1/step2/step3 はループ内で割り当て
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO(`step ${idx + 1}`);

    topLabel(s, String(7 + idx).padStart(2, "0"), `STEP ${String(idx + 1).padStart(2, "0")} 詳細`, null);

    // ヘッドライン: 「STEP NN: タイトル」
    bigHeadline(s, `STEP ${String(idx + 1).padStart(2, "0")} — ${step.title || "設定"}`, 1.0, 32);
    hRule(s, 2.5);

    // 上部: 画面ラベル
    s.addText(`画面：${step.screenLabel || "設定画面"}`, {
      x: 0.7, y: 2.7, w: 11.9, h: 0.4,
      fontSize: 14, fontFace: F_HEAD, color: C.textSoft, bold: true,
      margin: 0,
    });

    // 左: 画面モック
    s.addShape(pres.shapes.RECTANGLE, {
      x: 0.7, y: 3.25, w: 6.0, h: 3.5,
      fill: { color: C.paper }, line: { color: C.text, width: 0.75 },
    });
    [0, 1, 2].forEach((i) => {
      s.addShape(pres.shapes.OVAL, {
        x: 0.85 + i * 0.18, y: 3.4, w: 0.08, h: 0.08,
        fill: { color: C.text }, line: { color: C.text, width: 0 },
      });
    });
    // mockup content lines
    [0, 1, 2, 3].forEach((i) => {
      s.addShape(pres.shapes.RECTANGLE, {
        x: 0.95, y: 3.85 + i * 0.5, w: 5.0 - i * 0.4, h: 0.06,
        fill: { color: C.textMuted }, line: { color: C.textMuted, width: 0 },
      });
    });
    // input field
    s.addShape(pres.shapes.RECTANGLE, {
      x: 0.95, y: 5.85, w: 5.5, h: 0.4,
      fill: { color: C.paper }, line: { color: C.textMuted, width: 0.5 },
    });
    s.addText(step.inputHint || "API キーを貼り付け", {
      x: 1.05, y: 5.85, w: 5.4, h: 0.4,
      fontSize: 11, fontFace: F_BODY, color: C.textMuted,
      valign: "middle", margin: 0,
    });
    // button
    s.addShape(pres.shapes.RECTANGLE, {
      x: 5.4, y: 6.4, w: 1.2, h: 0.3,
      fill: { color: C.red }, line: { color: C.red, width: 0 },
    });
    s.addText("実行", {
      x: 5.4, y: 6.4, w: 1.2, h: 0.3,
      fontSize: 10, fontFace: F_HEAD, color: C.paper, bold: true,
      align: "center", valign: "middle", margin: 0,
    });

    // 右: 操作・トーク・落とし穴
    const rightX = 7.1;

    // 操作
    s.addText("操作", {
      x: rightX, y: 3.25, w: 5.5, h: 0.3,
      fontSize: 9, fontFace: F_HEAD, color: C.red, charSpacing: 3, bold: true, margin: 0,
    });
    s.addText(step.operation || "1. 設定画面を開く\n2. 必要項目を入力\n3. 保存", {
      x: rightX, y: 3.55, w: 5.5, h: 1.1,
      fontSize: 12, fontFace: F_BODY, color: C.ink,
      valign: "top", margin: 0, lineSpacingMultiple: 1.5,
    });

    hRule(s, 4.75, rightX, 5.5, C.rule, 0.5);

    // トーク (動画ならセリフ全文、ライブならキーフレーズ)
    s.addText("トーク", {
      x: rightX, y: 4.85, w: 5.5, h: 0.3,
      fontSize: 9, fontFace: F_HEAD, color: C.red, charSpacing: 3, bold: true, margin: 0,
    });
    const talk = step.talk || "「ここで設定をします。一度きりの作業なので、最初だけ丁寧に。」";
    const talkHighlights = step.highlights || [];
    s.addText(buildHighlightedRichText(
      talk,
      talkHighlights.map(h => ({ text: h, mode: "highlight" })),
      { fontSize: 12, color: C.text, italic: true }
    ), {
      x: rightX, y: 5.15, w: 5.5, h: 1.0,
      fontFace: F_BODY, valign: "top", margin: 0, lineSpacingMultiple: 1.5,
    });

    // 落とし穴 (赤フチ小ボックス)
    if (step.trap) {
      s.addShape(pres.shapes.RECTANGLE, {
        x: rightX, y: 6.25, w: 5.5, h: 0.55,
        fill: { color: C.paper }, line: { color: C.red, width: 0.75 },
      });
      s.addText([
        { text: "TRAP / ", options: { fontSize: 9, color: C.red, bold: true, charSpacing: 2 } },
        { text: step.trap, options: { fontSize: 11, color: C.text } },
      ], {
        x: rightX + 0.15, y: 6.27, w: 5.2, h: 0.5,
        fontFace: F_BODY, valign: "middle", margin: 0,
      });
    }

    s.addNotes(note(`step${idx + 1}`));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // SLIDE 11: CAUTION (NG / OK)
  // ----------------------------------------------------------
  function addCaution() {
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO("caution");

    topLabel(s, "10", "CAUTION / 注意点", null);
    bigHeadline(s, D.cautionHeadline || "やってはいけない、を先に覚える。");
    hRule(s, 2.7);

    // NG ボックス (左)
    s.addShape(pres.shapes.RECTANGLE, {
      x: 0.7, y: 3.0, w: 5.7, h: 3.8,
      fill: { color: C.paper }, line: { color: C.red, width: 1.2 },
    });
    s.addText("NG", {
      x: 0.9, y: 3.15, w: 1.0, h: 0.5,
      fontSize: 22, fontFace: F_HEAD, color: C.red, bold: true,
      charSpacing: 4, margin: 0,
    });
    s.addText("これはやらない", {
      x: 0.9, y: 3.6, w: 5.3, h: 0.3,
      fontSize: 11, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3, margin: 0,
    });
    hRule(s, 3.95, 0.9, 5.3, C.rule, 0.5);
    const ngText = D.cautionNg || "確認なしに本番運用してしまう";
    const ngHighlights = (D.cautionNgEmphasis || []).map(t => ({ text: t, mode: "underline" }));
    s.addText(buildHighlightedRichText(ngText, ngHighlights, { fontSize: 16, color: C.ink, bold: true }), {
      x: 0.9, y: 4.15, w: 5.3, h: 2.5,
      fontFace: F_HEAD, valign: "top", margin: 0, lineSpacingMultiple: 1.6,
    });

    // OK ボックス (右)
    s.addShape(pres.shapes.RECTANGLE, {
      x: 6.9, y: 3.0, w: 5.7, h: 3.8,
      fill: { color: C.okBg }, line: { color: C.rule, width: 1.0 },
    });
    s.addText("OK", {
      x: 7.1, y: 3.15, w: 1.0, h: 0.5,
      fontSize: 22, fontFace: F_HEAD, color: C.ink, bold: true,
      charSpacing: 4, margin: 0,
    });
    s.addText("こうやれば安全", {
      x: 7.1, y: 3.6, w: 5.3, h: 0.3,
      fontSize: 11, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3, margin: 0,
    });
    hRule(s, 3.95, 7.1, 5.3, C.rule, 0.5);
    const oks = (D.cautionOks || ["まず小さい範囲で試す", "出力を必ず人間が確認", "ログを残して見える化"]).slice(0, 4);
    oks.forEach((ok, i) => {
      const y = 4.15 + i * 0.55;
      redNumber(s, i + 1, 7.1, y, 14);
      s.addText(ok, {
        x: 7.6, y: y - 0.05, w: 4.7, h: 0.5,
        fontSize: 13, fontFace: F_BODY, color: C.ink,
        valign: "middle", margin: 0,
      });
    });

    s.addNotes(note("caution"));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // SLIDE 12: USE SCENES (新規)
  // ----------------------------------------------------------
  function addUseScenes() {
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO("use scenes");

    topLabel(s, "11", "USE SCENES / 活用シーン", null);
    bigHeadline(s, D.useScenesHeadline || "他の場面でも、同じ仕組みで効く。");
    hRule(s, 2.7);

    const scenes = (D.useScenes || [
      { label: "週次定例", body: "議事録や ToDo の自動整理" },
      { label: "1on1",      body: "メモ係いらず、要点だけ残る" },
      { label: "ウェビナー後", body: "登壇内容→FAQ生成" },
    ]).slice(0, 3);

    const cardW = 3.85;
    const gap = 0.2;
    const startX = (13.3 - (cardW * 3 + gap * 2)) / 2;

    scenes.forEach((scene, i) => {
      const x = startX + i * (cardW + gap);
      const y = 3.0;
      s.addShape(pres.shapes.RECTANGLE, {
        x, y, w: cardW, h: 3.6,
        fill: { color: C.cardBg }, line: { color: C.rule, width: 0.75 },
      });
      // FIG label
      s.addText(`FIG.${String(i + 11).padStart(2, "0")} / ${(scene.label || "").toUpperCase()}`, {
        x: x + 0.3, y: y + 0.3, w: cardW - 0.6, h: 0.3,
        fontSize: 9, fontFace: F_HEAD, color: C.textMuted, charSpacing: 3, margin: 0,
      });
      // ラベル
      s.addText(scene.label, {
        x: x + 0.3, y: y + 0.75, w: cardW - 0.6, h: 0.7,
        fontSize: 22, fontFace: F_HEAD, color: C.ink, bold: true,
        valign: "top", margin: 0, lineSpacingMultiple: 1.3,
      });
      hRule(s, y + 1.65, x + 0.3, cardW - 0.6, C.red, 1.0);
      // 本文
      s.addText(scene.body, {
        x: x + 0.3, y: y + 1.85, w: cardW - 0.6, h: 1.5,
        fontSize: 13, fontFace: F_BODY, color: C.text,
        valign: "top", margin: 0, lineSpacingMultiple: 1.6,
      });
    });

    s.addNotes(note("useScenes"));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // SLIDE 13: WRAP UP / NEXT
  // ----------------------------------------------------------
  function addWrapUp() {
    const s = pres.addSlide();
    setBg(s);
    const info = PAGE_INFO("wrap up");

    topLabel(s, "12", "WRAP UP / 持ち帰り", null);
    bigHeadline(s, D.wrapHeadline || "明日の朝イチで、最初の1本を試す。");
    hRule(s, 2.7);

    // 左: 持ち帰り 3 つ
    s.addText("TAKEAWAY", {
      x: 0.7, y: 3.0, w: 7.0, h: 0.3,
      fontSize: 11, fontFace: F_HEAD, color: C.red, charSpacing: 3, bold: true, margin: 0,
    });
    const takeaways = (D.wrapTakeaways || ["STEP01 を試す", "出力を確認する", "1人にだけ共有する"]).slice(0, 3);
    takeaways.forEach((t, i) => {
      const y = 3.5 + i * 0.85;
      redNumber(s, i + 1, 0.7, y, 28);
      s.addText(t, {
        x: 1.5, y: y - 0.05, w: 6.2, h: 0.5,
        fontSize: 16, fontFace: F_HEAD, color: C.ink, bold: true,
        valign: "middle", margin: 0,
      });
    });

    // 縦罫
    s.addShape(pres.shapes.LINE, {
      x: 8.4, y: 3.0, w: 0, h: 3.5,
      line: { color: C.rule, width: 0.5 },
    });

    // 右: 次回予告
    if (D.nextEp) {
      const ne = D.nextEp;
      s.addText("NEXT VIDEO", {
        x: 8.7, y: 3.0, w: 4.0, h: 0.3,
        fontSize: 11, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3, margin: 0,
      });
      s.addText(`Video ${ne.num || "02"}`, {
        x: 8.7, y: 3.4, w: 4.0, h: 0.4,
        fontSize: 14, fontFace: F_NUM, color: C.red, bold: true, margin: 0,
      });
      s.addText(ne.title || "次回タイトル", {
        x: 8.7, y: 3.95, w: 4.0, h: 1.4,
        fontSize: 18, fontFace: F_HEAD, color: C.ink, bold: true,
        valign: "top", margin: 0, lineSpacingMultiple: 1.3,
      });
      hRule(s, 5.5, 8.7, 4.0, C.rule, 0.5);
      s.addText(ne.hook || "次回もお楽しみに。", {
        x: 8.7, y: 5.7, w: 4.0, h: 1.0,
        fontSize: 12, fontFace: F_BODY, color: C.textSoft, italic: true,
        valign: "top", margin: 0, lineSpacingMultiple: 1.5,
      });
    } else {
      s.addText("END OF VIDEO", {
        x: 8.7, y: 3.0, w: 4.0, h: 0.3,
        fontSize: 11, fontFace: F_HEAD, color: C.textSoft, charSpacing: 3, margin: 0,
      });
      s.addText("ありがとうございました。", {
        x: 8.7, y: 3.5, w: 4.0, h: 1.0,
        fontSize: 16, fontFace: F_HEAD, color: C.ink, bold: true,
        valign: "top", margin: 0,
      });
    }

    s.addNotes(note("wrap"));
    pageFooter(s, info.footer);
  }

  // ----------------------------------------------------------
  // ビルド実行 — slideOrder に従って動的に組み立て
  // ----------------------------------------------------------
  for (const token of slideOrder) {
    if (token.startsWith("step:")) {
      const idx = parseInt(token.slice(5), 10);
      const step = (D.stepDetails || [])[idx];
      if (step) addStepDetail(step, idx);
    } else {
      switch (token) {
        case "cover":     addCover(); break;
        case "opening":   addOpening(); break;
        case "boe":       addBackOfEnvelope(); break;
        case "ba":        addBeforeAfter(); break;
        case "goal":      addGoal(); break;
        case "demo":      addDemo(); break;
        case "blueprint": addBlueprint3Step(); break;
        case "caution":   addCaution(); break;
        case "useScenes": addUseScenes(); break;
        case "wrap":      addWrapUp(); break;
        default:
          console.warn(`[outline] unknown slide token: ${token} (skipped)`);
      }
    }
  }

  await pres.writeFile({ fileName: D.outputPath });
  console.log(`✓ Wrote: ${D.outputPath}  (${TOTAL_PAGES} slides + speaker notes)`);

  // ----------------------------------------------------------
  // 進行台本 (.script.md) を出力
  // 動画ならセリフ全文、ライブならトークの軸として読める形式
  // ----------------------------------------------------------
  const scriptPath = D.outputPath.replace(/\.pptx$/i, "") + ".script.md";
  const md = generateScriptMd(D);
  fs.writeFileSync(scriptPath, md, "utf8");
  console.log(`✓ Wrote: ${scriptPath}  (進行台本 / 7 セクション構成)`);
}

// ============================================================
// 進行台本 (Markdown) 生成 — 動画台本 / ライブ進行台本 共通
// ============================================================
function generateScriptMd(D) {
  const lines = [];
  const ba = D.beforeAfter || {};
  const boe = D.backOfEnvelope || {};
  const bp = D.blueprint || {};
  const dm = D.demo || {};

  lines.push(`# 進行台本: ${D.videoTitle || "(タイトル未設定)"}`);
  lines.push("");
  lines.push(`> このドキュメントは training-deck が pptx と同時に出力した進行台本です。`);
  lines.push(`> **動画**: そのまま読み上げるセリフ案として / **ライブ**: 講師の話の軸として / **自習教材**: 補足説明として活用できます。`);
  lines.push("");

  lines.push(`## メタ情報`);
  lines.push(`- コース: ${D.course || "—"}`);
  lines.push(`- セッション番号: ${D.videoNo || "—"}`);
  lines.push(`- 想定時間: ${D.duration || "—"} 分 (動画なら 5-10 分 / ライブなら 30-60 分が目安)`);
  if (D.target) lines.push(`- ターゲット: ${D.target}`);
  if (D.coverEditorial) lines.push(`- editorial サブタイトル: 「${D.coverEditorial}」`);
  lines.push("");
  lines.push("---");
  lines.push("");

  // ① 導入フレーズ
  lines.push(`## ① 導入フレーズ (現場の風景)`);
  lines.push("");
  lines.push(`**【画面：表紙 → 導入スライド】**`);
  lines.push("");
  if (D.openingHeadline) lines.push(`**問いかけ:** ${D.openingHeadline}`);
  lines.push("");
  lines.push(`**講師トーク:**`);
  lines.push("");
  if (D.openingStory && D.openingStory[0]) {
    lines.push(`「${D.openingStory[0]}」`);
    lines.push("");
  }
  (D.openingStory || []).slice(1).forEach((line) => {
    lines.push(line);
  });
  lines.push("");

  // ② Before/After
  lines.push(`## ② Before / After (改善イメージ)`);
  lines.push("");
  lines.push(`**【画面：Before/After スライド】**`);
  lines.push("");
  if (ba.headline) lines.push(`**見出し:** ${ba.headline}`);
  lines.push("");
  lines.push(`**Before (今):**`);
  (ba.before || []).forEach((it, i) => lines.push(`${i + 1}. ${it}`));
  lines.push("");
  lines.push(`**After (このセッション後):**`);
  (ba.after || []).forEach((it, i) => lines.push(`${i + 1}. ${it}`));
  lines.push("");
  if (ba.improvement) {
    const imp = ba.improvement;
    const rate = imp.rate || ((imp.from && imp.to) ? `${Math.round((1 - imp.to/imp.from)*100)}%削減` : "");
    lines.push(`**改善:** ${imp.from || ""}${imp.unit || ""} → ${imp.to || ""}${imp.unit || ""} (${rate})`);
  }
  lines.push("");

  // 試算 (BoE)
  if (D.backOfEnvelope) {
    lines.push(`### 補足: 数値の試算 (Back of Envelope)`);
    lines.push("");
    if (boe.factor1) lines.push(`- ${boe.factor1.label || "F1"}: ${boe.factor1.value}${boe.factor1.unit || ""}`);
    if (boe.factor2) lines.push(`- ${boe.factor2.label || "F2"}: ${boe.factor2.value}${boe.factor2.unit || ""}`);
    if (boe.total) lines.push(`- ${boe.total.label || "合計"}: ${boe.total.value}${boe.total.unit || ""}${boe.total.suffix || ""}`);
    if (boe.commentSub) lines.push(`\n> ${boe.commentSub}`);
    lines.push("");
  }

  // ③ デモ
  lines.push(`## ③ デモ (見せ場)`);
  lines.push("");
  lines.push(`**【画面：完成形のデモを 30 秒以内で見せる】**`);
  lines.push("");
  if (dm.headline) lines.push(`**見出し:** ${dm.headline}`);
  lines.push("");
  if (dm.points && dm.points.length) {
    lines.push(`**注目ポイント:**`);
    dm.points.forEach((p, i) => {
      lines.push(`${i + 1}. **${p.title}** ─ ${p.body}`);
    });
    lines.push("");
  }

  // ④ 構築手順 (3 STEP)
  lines.push(`## ④ 構築手順 (全体像)`);
  lines.push("");
  lines.push(`**【画面：Blueprint スライド (3 ステップ全体像)】**`);
  lines.push("");
  if (bp.headline) lines.push(`**見出し:** ${bp.headline}`);
  lines.push("");
  (bp.steps || []).forEach((s, i) => {
    lines.push(`- **STEP ${s.no || String(i + 1).padStart(2, "0")} ${s.title || ""}** — using ${s.tool || "?"} → ${s.outcome || "?"}`);
  });
  lines.push("");

  // ⑤ 設定実演 (3 STEP 詳細)
  lines.push(`## ⑤ 設定実演 (3 STEP 詳細)`);
  lines.push("");
  (D.stepDetails || []).forEach((sd, idx) => {
    lines.push(`### STEP ${String(idx + 1).padStart(2, "0")}: ${sd.title || ""}`);
    lines.push("");
    lines.push(`**【画面：${sd.screenLabel || "—"}】**`);
    lines.push("");
    if (sd.operation) {
      lines.push(`**操作:**`);
      lines.push("");
      lines.push("```");
      lines.push(sd.operation);
      lines.push("```");
      lines.push("");
    }
    if (sd.talk) {
      lines.push(`**講師トーク:**`);
      lines.push("");
      lines.push(`> ${sd.talk}`);
      lines.push("");
    }
    if (sd.trap) {
      lines.push(`> ⚠️ **TRAP / 落とし穴:** ${sd.trap}`);
      lines.push("");
    }
  });

  // ⑥ 注意点 + 活用シーン
  lines.push(`## ⑥ 注意点・活用ポイント`);
  lines.push("");
  lines.push(`**【画面：CAUTION スライド】**`);
  lines.push("");
  if (D.cautionHeadline) lines.push(`**見出し:** ${D.cautionHeadline}`);
  lines.push("");
  if (D.cautionNg) {
    lines.push(`**❌ NG:** ${D.cautionNg}`);
    lines.push("");
  }
  if (D.cautionOks && D.cautionOks.length) {
    lines.push(`**✓ OK 対策:**`);
    D.cautionOks.forEach((ok, i) => lines.push(`${i + 1}. ${ok}`));
    lines.push("");
  }
  if (D.useScenes && D.useScenes.length) {
    lines.push(`**【画面：USE SCENES スライド】**`);
    lines.push("");
    if (D.useScenesHeadline) lines.push(`**見出し:** ${D.useScenesHeadline}`);
    lines.push("");
    lines.push(`**活用シーン:**`);
    D.useScenes.forEach((sc) => {
      lines.push(`- **${sc.label}** ─ ${sc.body}`);
    });
    lines.push("");
  }

  // ⑦ まとめ・次回予告
  lines.push(`## ⑦ まとめ・次回予告`);
  lines.push("");
  lines.push(`**【画面：WRAP UP スライド】**`);
  lines.push("");
  if (D.wrapHeadline) lines.push(`**見出し:** ${D.wrapHeadline}`);
  lines.push("");
  if (D.wrapTakeaways && D.wrapTakeaways.length) {
    lines.push(`**持ち帰り:**`);
    D.wrapTakeaways.forEach((t, i) => lines.push(`${i + 1}. ${t}`));
    lines.push("");
  }
  if (D.nextEp) {
    lines.push(`**次回予告:**`);
    lines.push(`- セッション ${D.nextEp.num || "??"}: ${D.nextEp.title || ""}`);
    if (D.nextEp.hook) lines.push(`> 「${D.nextEp.hook}」`);
    lines.push("");
  }

  lines.push("---");
  lines.push("");
  lines.push(`*このドキュメントは training-deck (skills-set) によって自動生成されました。`);
  lines.push(`pptx 側のスピーカーノートにも同じ内容が埋め込まれています。*`);

  return lines.join("\n") + "\n";
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
