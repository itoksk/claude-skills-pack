// data.json validator for training-deck
// 厳格モード: 字数オーバー / 配列長違反 / 禁止表現混入 は ERROR (exit 1) で生成を阻止する。
// レイアウト警告 (改善率過大、推定はみ出し) も検出する。

const fs = require("fs");

const dataPath = process.argv[2];
if (!dataPath) {
  console.error("Usage: node validate_data.js <data.json>");
  process.exit(1);
}

const D = JSON.parse(fs.readFileSync(dataPath, "utf8"));
const errors = [];
const warnings = [];

// ============================================================
// ヘルパー
// ============================================================

function require_field(obj, key, label) {
  if (!obj || obj[key] === undefined || obj[key] === null || obj[key] === "") {
    errors.push(`必須項目が未設定: ${label} (${key})`);
  }
}

// 厳格な字数チェック (オーバーは ERROR)
function strict_len(text, max, label) {
  if (text === undefined || text === null) return;
  if (typeof text !== "string") {
    errors.push(`${label} は文字列でなければなりません (実際: ${typeof text})`);
    return;
  }
  if (text.length > max) {
    errors.push(`字数オーバー: ${label} は ${max} 字以内 (実際 ${text.length} 字)`);
  }
}

// 警告レベルの字数チェック
function soft_len(text, max, label) {
  if (text && typeof text === "string" && text.length > max) {
    warnings.push(`字数長め: ${label} (${text.length} 字 / 推奨 ${max} 字以内)`);
  }
}

// 厳格な配列長チェック (違反は ERROR)
function strict_array_len(arr, expected, label) {
  if (!Array.isArray(arr)) {
    errors.push(`${label} は配列でなければなりません`);
    return;
  }
  if (typeof expected === "number") {
    if (arr.length !== expected) {
      errors.push(`配列長エラー: ${label} は ${expected} 件必須 (実際 ${arr.length} 件)`);
    }
  } else if (Array.isArray(expected)) {
    const [min, max] = expected;
    if (arr.length < min || arr.length > max) {
      errors.push(`配列長エラー: ${label} は ${min}-${max} 件 (実際 ${arr.length} 件)`);
    }
  }
}

// ============================================================
// 必須キー
// ============================================================

require_field(D, "outputPath", "出力ファイルパス");
require_field(D, "videoTitle", "セッションタイトル");
require_field(D, "course", "コース名");

// ============================================================
// 字数 (見出し系) - 厳格に ERROR
// ============================================================

strict_len(D.videoTitle, 30, "videoTitle");
strict_len(D.coverEditorial, 36, "coverEditorial");
strict_len(D.openingHeadline, 32, "openingHeadline");
strict_len(D.backOfEnvelopeHeadline, 28, "backOfEnvelopeHeadline");
strict_len(D.goalHeadline, 32, "goalHeadline");
strict_len(D.cautionHeadline, 28, "cautionHeadline");
strict_len(D.useScenesHeadline, 30, "useScenesHeadline");
strict_len(D.wrapHeadline, 32, "wrapHeadline");

// openingStory の各行は 60 字を厳格に
if (Array.isArray(D.openingStory)) {
  D.openingStory.forEach((line, i) => strict_len(line, 60, `openingStory[${i}]`));
} else if (D.openingStory !== undefined) {
  errors.push("openingStory は配列でなければなりません");
}

// beforeAfter
if (D.beforeAfter) {
  strict_len(D.beforeAfter.headline, 32, "beforeAfter.headline");
  if (D.beforeAfter.before) {
    D.beforeAfter.before.forEach((it, i) => strict_len(it, 18, `beforeAfter.before[${i}]`));
  }
  if (D.beforeAfter.after) {
    D.beforeAfter.after.forEach((it, i) => strict_len(it, 18, `beforeAfter.after[${i}]`));
  }
}

// judgments — Q1/Q2/Q3 のラベル・回答・理由
if (Array.isArray(D.judgments)) {
  D.judgments.forEach((j, i) => {
    strict_len(j.label, 18, `judgments[${i}].label`);
    strict_len(j.tool, 16, `judgments[${i}].tool`);
    soft_len(j.reason, 30, `judgments[${i}].reason`);
  });
}

// blueprint.steps — 3 ステップそれぞれの title/tool/outcome
if (D.blueprint && Array.isArray(D.blueprint.steps)) {
  D.blueprint.steps.forEach((s, i) => {
    strict_len(s.title, 12, `blueprint.steps[${i}].title`);
    strict_len(s.tool, 14, `blueprint.steps[${i}].tool`);
    strict_len(s.outcome, 14, `blueprint.steps[${i}].outcome`);
  });
}

// stepDetails — 3 ページぶん
if (Array.isArray(D.stepDetails)) {
  D.stepDetails.forEach((sd, i) => {
    strict_len(sd.title, 16, `stepDetails[${i}].title`);
    strict_len(sd.screenLabel, 24, `stepDetails[${i}].screenLabel`);
    strict_len(sd.inputHint, 24, `stepDetails[${i}].inputHint`);
    soft_len(sd.operation, 120, `stepDetails[${i}].operation`);
    soft_len(sd.talk, 100, `stepDetails[${i}].talk`);
    strict_len(sd.trap, 36, `stepDetails[${i}].trap`);
  });
}

// caution
strict_len(D.cautionNg, 38, "cautionNg");
if (Array.isArray(D.cautionOks)) {
  D.cautionOks.forEach((ok, i) => strict_len(ok, 26, `cautionOks[${i}]`));
}

// useScenes
if (Array.isArray(D.useScenes)) {
  D.useScenes.forEach((sc, i) => {
    strict_len(sc.label, 14, `useScenes[${i}].label`);
    strict_len(sc.body, 28, `useScenes[${i}].body`);
  });
}

// wrap
if (Array.isArray(D.wrapTakeaways)) {
  D.wrapTakeaways.forEach((t, i) => strict_len(t, 22, `wrapTakeaways[${i}]`));
}
if (D.nextEp) {
  strict_len(D.nextEp.title, 28, "nextEp.title");
  soft_len(D.nextEp.hook, 36, "nextEp.hook");
}

// ============================================================
// 配列長 - 厳格に ERROR
// ============================================================

if (D.beforeAfter) {
  strict_array_len(D.beforeAfter.before, [2, 4], "beforeAfter.before");
  strict_array_len(D.beforeAfter.after, [2, 4], "beforeAfter.after");
}
if (D.judgments) strict_array_len(D.judgments, [2, 3], "judgments");
// blueprint.steps は 2-5 ステップを許容 (内容に応じて柔軟に)
if (D.blueprint) strict_array_len(D.blueprint.steps, [2, 5], "blueprint.steps (2-5 件)");
// stepDetails は blueprint.steps と同数推奨 (一致しないと警告)
if (D.stepDetails) strict_array_len(D.stepDetails, [2, 8], "stepDetails (2-8 件)");
if (D.blueprint && D.stepDetails) {
  if (D.blueprint.steps.length !== D.stepDetails.length) {
    warnings.push(
      `blueprint.steps (${D.blueprint.steps.length} 件) と stepDetails (${D.stepDetails.length} 件) の数が不一致。`
      + ` BLUEPRINT スライドは最初の ${Math.min(D.blueprint.steps.length, 5)} ステップを表示し、`
      + ` 各 STEP DETAIL スライドは stepDetails から展開されます。`
    );
  }
}
if (D.cautionOks) strict_array_len(D.cautionOks, [2, 4], "cautionOks");
if (D.useScenes) strict_array_len(D.useScenes, [2, 3], "useScenes");
if (D.wrapTakeaways) strict_array_len(D.wrapTakeaways, [2, 3], "wrapTakeaways");
if (D.demo && D.demo.points) strict_array_len(D.demo.points, [2, 3], "demo.points");

// ============================================================
// 改善率の現実性 (warning レベル)
// ============================================================

if (D.beforeAfter && D.beforeAfter.improvement) {
  const imp = D.beforeAfter.improvement;
  if (imp.from && imp.to) {
    const rate = (1 - imp.to / imp.from) * 100;
    if (rate > 50) {
      warnings.push(
        `改善率 ${rate.toFixed(0)}% は現実離れの可能性 (本スキルのガイドライン: 20-30% 目安)。`
        + `「${imp.from}${imp.unit||""} → ${imp.to}${imp.unit||""}」が現実的か確認してください。`
      );
    }
  }
}

// ============================================================
// 禁止表現 — 厳格に ERROR
// ============================================================

const forbidden = ["革命的", "完全自動化", "95%削減", "95% 削減", "100%", "誰でも簡単に"];
const allText = JSON.stringify(D);
forbidden.forEach((word) => {
  if (allText.includes(word)) {
    errors.push(`禁止表現が含まれています: "${word}" (本スキルのガイドライン違反)`);
  }
});

// ============================================================
// レイアウト警告: 重なり / はみ出し対策
// ============================================================

// stepDetails の operation と talk が長すぎると右ペインに収まらない
if (Array.isArray(D.stepDetails)) {
  D.stepDetails.forEach((sd, i) => {
    if (sd.operation && sd.operation.length > 110) {
      warnings.push(
        `stepDetails[${i}].operation が長め (${sd.operation.length} 字)。`
        + `スライド右ペインからはみ出す可能性。改行を 3-4 行以内に圧縮を推奨`
      );
    }
    if (sd.talk && sd.talk.length > 90) {
      warnings.push(
        `stepDetails[${i}].talk が長め (${sd.talk.length} 字)。`
        + `スライド右ペインからはみ出す可能性。キーフレーズに絞ってください`
      );
    }
  });
}

// commentMain の合計字数チェック (BACK OF ENVELOPE 右コメント)
if (D.backOfEnvelope && Array.isArray(D.backOfEnvelope.commentMain)) {
  const total = D.backOfEnvelope.commentMain.reduce((sum, seg) => sum + (seg.text || "").length, 0);
  if (total > 50) {
    warnings.push(
      `backOfEnvelope.commentMain が長め (合計 ${total} 字)。`
      + `右コメント枠 (5 inch) からはみ出す可能性。50 字以内を推奨`
    );
  }
}

// commentSub
if (D.backOfEnvelope && D.backOfEnvelope.commentSub) {
  if (D.backOfEnvelope.commentSub.length > 60) {
    warnings.push(
      `backOfEnvelope.commentSub が長め (${D.backOfEnvelope.commentSub.length} 字)。`
      + `60 字以内を推奨`
    );
  }
}

// ============================================================
// 結果出力
// ============================================================

console.log(`Validation report: ${dataPath}`);
console.log("=".repeat(60));

if (errors.length > 0) {
  console.log(`\n❌ ERRORS (${errors.length}) — 解消するまで生成できません:`);
  errors.forEach((e) => console.log(`  - ${e}`));
}
if (warnings.length > 0) {
  console.log(`\n⚠️  WARNINGS (${warnings.length}):`);
  warnings.forEach((w) => console.log(`  - ${w}`));
}
if (errors.length === 0 && warnings.length === 0) {
  console.log("\n✅ All checks passed. data.json is valid for generation.");
}
console.log();

process.exit(errors.length > 0 ? 1 : 0);
