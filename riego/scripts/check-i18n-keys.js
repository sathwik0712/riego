#!/usr/bin/env node
/* eslint-disable @typescript-eslint/no-require-imports */
"use strict";

const fs = require("fs");
const path = require("path");
const { IntlMessageFormat } = require("intl-messageformat");

const ROOT = path.resolve(__dirname, "..");
const enPath = path.join(ROOT, "messages", "en.json");
const hiPath = path.join(ROOT, "messages", "hi.json");
const knPath = path.join(ROOT, "messages", "kn.json");

const en = JSON.parse(fs.readFileSync(enPath, "utf8"));
const hi = JSON.parse(fs.readFileSync(hiPath, "utf8"));
const kn = JSON.parse(fs.readFileSync(knPath, "utf8"));

function getByDot(obj, dotKey) {
  if (!dotKey) return obj;
  return dotKey
    .split(".")
    .reduce((acc, k) => (acc && typeof acc === "object" ? acc[k] : undefined), obj);
}

function collectLeafKeys(obj, prefix = "", out = new Set()) {
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
    if (prefix) out.add(prefix);
    return out;
  }
  for (const [k, v] of Object.entries(obj)) {
    const next = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v)) {
      collectLeafKeys(v, next, out);
    } else {
      out.add(next);
    }
  }
  return out;
}

function walk(dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, out);
    else if (/\.(ts|tsx)$/.test(entry.name)) out.push(full);
  }
  return out;
}

const files = [
  ...walk(path.join(ROOT, "app")),
  ...walk(path.join(ROOT, "components")),
  ...walk(path.join(ROOT, "lib")),
].sort();

const missingNamespaces = [];
const missingKeys = [];
const dynamicCalls = [];
let staticCallsChecked = 0;

for (const file of files) {
  const src = fs.readFileSync(file, "utf8");
  const rel = path.relative(ROOT, file);

  const bindings = new Map();
  const bindRe =
    /\b(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:await\s+)?(?:useTranslations|getTranslations)\s*\(\s*(?:(["'`])([^"'`]*)\2)?\s*\)/g;
  let m;
  while ((m = bindRe.exec(src)) !== null) {
    const varName = m[1];
    const ns = m[3] ?? "";
    const lineNum = src.slice(0, m.index).split("\n").length;
    bindings.set(varName, { ns, line: lineNum });
    if (ns && getByDot(en, ns) === undefined) {
      missingNamespaces.push({ file: rel, line: lineNum, varName, ns });
    }
  }

  // Also check properties named labelKey or hintKey (e.g. in lib/sampleData.ts)
  const propKeyRe = /\b(?:labelKey|hintKey)\s*:\s*(['"])([^'"]+)\1/g;
  let pm;
  while ((pm = propKeyRe.exec(src)) !== null) {
    staticCallsChecked++;
    const fullKey = pm[2];
    const lineNum = src.slice(0, pm.index).split("\n").length;
    if (getByDot(en, fullKey) === undefined) {
      missingKeys.push({
        file: rel,
        line: lineNum,
        varName: "property",
        ns: "(root)",
        key: fullKey,
        fullKey,
      });
    }
  }

  // Also check OPTION_VALUE_TO_KEY mapping values in lib/optionLabels.ts
  if (rel === path.join("lib", "optionLabels.ts")) {
    const mapKeyRe = /:\s*(['"])(options\.[^'"]+)\1/g;
    let mm;
    while ((mm = mapKeyRe.exec(src)) !== null) {
      staticCallsChecked++;
      const fullKey = mm[2];
      const lineNum = src.slice(0, mm.index).split("\n").length;
      if (getByDot(en, fullKey) === undefined) {
        missingKeys.push({
          file: rel,
          line: lineNum,
          varName: "OPTION_VALUE_TO_KEY",
          ns: "(root)",
          key: fullKey,
          fullKey,
        });
      }
    }
  }

  // Also check tClient("literal") calls (e.g. in lib/api.ts)
  const clientRe = /\btClient\s*\(\s*([^,\)]+)/g;
  let tc;
  while ((tc = clientRe.exec(src)) !== null) {
    const arg = tc[1].trim();
    const lineNum = src.slice(0, tc.index).split("\n").length;
    const litMatch = arg.match(/^(['"])([^'"]+)\1$/);
    if (litMatch) {
      staticCallsChecked++;
      const fullKey = litMatch[2];
      if (getByDot(en, fullKey) === undefined) {
        missingKeys.push({
          file: rel,
          line: lineNum,
          varName: "tClient",
          ns: "(root)",
          key: fullKey,
          fullKey,
        });
      }
    } else {
      dynamicCalls.push({
        file: rel,
        line: lineNum,
        varName: "tClient",
        ns: "(root)",
        expr: arg,
      });
    }
  }

  if (bindings.size === 0) continue;

  for (const [varName, { ns }] of bindings.entries()) {
    const callRe = new RegExp(
      `\\b${varName}(?:\\.(?:rich|raw|has))?\\s*\\(\\s*([^,\\)]+)`,
      "g"
    );
    let cm;
    while ((cm = callRe.exec(src)) !== null) {
      const arg = cm[1].trim();
      const lineNum = src.slice(0, cm.index).split("\n").length;
      const litMatch = arg.match(/^(['"])([^'"]+)\1$/);
      if (litMatch) {
        staticCallsChecked++;
        const key = litMatch[2];
        const fullKey = ns ? `${ns}.${key}` : key;
        if (getByDot(en, fullKey) === undefined) {
          missingKeys.push({
            file: rel,
            line: lineNum,
            varName,
            ns: ns || "(root)",
            key,
            fullKey,
          });
        }
      } else {
        dynamicCalls.push({
          file: rel,
          line: lineNum,
          varName,
          ns: ns || "(root)",
          expr: arg,
        });
      }
    }
  }
}

const enKeys = collectLeafKeys(en);
const hiKeys = collectLeafKeys(hi);
const knKeys = collectLeafKeys(kn);

const missingInHi = [...enKeys].filter((k) => !hiKeys.has(k));
const missingInKn = [...enKeys].filter((k) => !knKeys.has(k));
const unknownInHi = [...hiKeys].filter((k) => !enKeys.has(k));
const unknownInKn = [...knKeys].filter((k) => !enKeys.has(k));

// --- A. Dynamic key verification (reading real values from source files) ---
const dynamicChecked = [];
const dynamicMissing = [];

function checkDynamicKey(sourceLabel, fullKey) {
  dynamicChecked.push({ source: sourceLabel, fullKey });
  const missingLocales = [];
  if (getByDot(en, fullKey) === undefined) missingLocales.push("en");
  if (getByDot(hi, fullKey) === undefined) missingLocales.push("hi");
  if (getByDot(kn, fullKey) === undefined) missingLocales.push("kn");
  if (missingLocales.length > 0) {
    dynamicMissing.push({ source: sourceLabel, fullKey, missingLocales });
  }
}

function readRel(relPath) {
  return fs.readFileSync(path.join(ROOT, relPath), "utf8");
}

function extractMatches(text, re, groupIdx = 1) {
  const out = new Set();
  let match;
  while ((match = re.exec(text)) !== null) {
    out.add(match[groupIdx]);
  }
  return [...out];
}

// 1. app/(app)/alerts/page.tsx -> SEVERITY_STYLE severityKey -> alerts.severity.<key>
{
  const src = readRel(path.join("app", "(app)", "alerts", "page.tsx"));
  const block = src.match(/const SEVERITY_STYLE[\s\S]*?\n\};/);
  const keys = block ? extractMatches(block[0], /\bseverityKey\s*:\s*(['"])([^'"]+)\1/g, 2) : [];
  if (keys.length === 0) {
    dynamicMissing.push({ source: "app/(app)/alerts/page.tsx (SEVERITY_STYLE)", fullKey: "(none extracted)", missingLocales: ["en", "hi", "kn"] });
  }
  for (const k of keys) checkDynamicKey("app/(app)/alerts/page.tsx", `alerts.severity.${k}`);
}

// 2. components/RecentAlerts.tsx -> SEVERITY_CONFIG severityKey -> alerts.severity.<key>
{
  const src = readRel(path.join("components", "RecentAlerts.tsx"));
  const block = src.match(/const SEVERITY_CONFIG[\s\S]*?\n\};/);
  const keys = block ? extractMatches(block[0], /\bseverityKey\s*:\s*(['"])([^'"]+)\1/g, 2) : [];
  if (keys.length === 0) {
    dynamicMissing.push({ source: "components/RecentAlerts.tsx (SEVERITY_CONFIG)", fullKey: "(none extracted)", missingLocales: ["en", "hi", "kn"] });
  }
  for (const k of keys) checkDynamicKey("components/RecentAlerts.tsx", `alerts.severity.${k}`);
}

// 3. components/HelpModal.tsx -> TIP_KEYS -> helpModal.tips.<key>
{
  const src = readRel(path.join("components", "HelpModal.tsx"));
  const block = src.match(/const TIP_KEYS\s*=\s*\[([^\]]+)\]/);
  const keys = block ? extractMatches(block[1], /(['"])([^'"]+)\1/g, 2) : [];
  if (keys.length === 0) {
    dynamicMissing.push({ source: "components/HelpModal.tsx (TIP_KEYS)", fullKey: "(none extracted)", missingLocales: ["en", "hi", "kn"] });
  }
  for (const k of keys) checkDynamicKey("components/HelpModal.tsx", `helpModal.tips.${k}`);
}

// 4. components/MoistureChart.tsx -> FIELD_STYLES styleKey -> moistureChart.<key>
{
  const src = readRel(path.join("components", "MoistureChart.tsx"));
  const block = src.match(/const FIELD_STYLES\s*=\s*\[[\s\S]*?\];/);
  const keys = block ? extractMatches(block[0], /\bstyleKey\s*:\s*(['"])([^'"]+)\1/g, 2) : [];
  if (keys.length === 0) {
    dynamicMissing.push({ source: "components/MoistureChart.tsx (FIELD_STYLES)", fullKey: "(none extracted)", missingLocales: ["en", "hi", "kn"] });
  }
  for (const k of keys) checkDynamicKey("components/MoistureChart.tsx", `moistureChart.${k}`);
}

// 5. components/TopBar.tsx -> getGreetingKey -> topBar.<key>
{
  const src = readRel(path.join("components", "TopBar.tsx"));
  const block = src.match(/function getGreetingKey[\s\S]*?\n\}/);
  const keys = block ? extractMatches(block[0], /\breturn\s+(['"])([^'"]+)\1/g, 2) : [];
  if (keys.length === 0) {
    dynamicMissing.push({ source: "components/TopBar.tsx (getGreetingKey)", fullKey: "(none extracted)", missingLocales: ["en", "hi", "kn"] });
  }
  for (const k of keys) checkDynamicKey("components/TopBar.tsx", `topBar.${k}`);
}

// 6. lib/sampleData.ts (used by FieldRegistrationForm labelKey/hintKey) -> root keys
{
  const src = readRel(path.join("lib", "sampleData.ts"));
  const keys = extractMatches(src, /\b(?:labelKey|hintKey)\s*:\s*(['"])([^'"]+)\1/g, 2);
  if (keys.length === 0) {
    dynamicMissing.push({ source: "lib/sampleData.ts (labelKey/hintKey)", fullKey: "(none extracted)", missingLocales: ["en", "hi", "kn"] });
  }
  for (const k of keys) checkDynamicKey("lib/sampleData.ts", k);
}

// 7. lib/clientMessages.ts tClient(key) callers (excluding function declaration)
{
  let tClientCallers = 0;
  for (const file of files) {
    const rel = path.relative(ROOT, file);
    if (rel === path.join("lib", "clientMessages.ts")) continue;
    const src = fs.readFileSync(file, "utf8");
    const callRe = /\btClient\s*\(\s*([^,\)]+)/g;
    let tc;
    while ((tc = callRe.exec(src)) !== null) {
      tClientCallers++;
      const arg = tc[1].trim();
      const litMatch = arg.match(/^(['"])([^'"]+)\1$/);
      if (!litMatch) {
        dynamicMissing.push({
          source: `${rel} (tClient)`,
          fullKey: arg,
          missingLocales: ["non-literal"],
        });
      } else {
        checkDynamicKey(`${rel} (tClient)`, litMatch[2]);
      }
    }
  }
  if (tClientCallers === 0) {
    dynamicMissing.push({ source: "tClient callers", fullKey: "(none found)", missingLocales: ["en", "hi", "kn"] });
  }
}

// --- B. Translation text quality (placeholders, <bold> tags, ICU syntax, plural one/other) ---
const textProblems = [];

function inspectIcu(text, locale) {
  const ast = new IntlMessageFormat(text, locale).getAst();
  const placeholders = new Set();
  let boldCount = 0;
  const missingPluralBranches = [];

  function walkAst(nodes) {
    for (const node of nodes) {
      if (node.type >= 1 && node.type <= 6 && node.value) {
        placeholders.add(node.value);
      }
      if (node.type === 8) {
        if (node.value === "bold") boldCount++;
        if (Array.isArray(node.children)) walkAst(node.children);
      }
      if (node.type === 5 && node.options) {
        for (const opt of Object.values(node.options)) {
          if (opt && Array.isArray(opt.value)) walkAst(opt.value);
        }
      }
      if (node.type === 6 && node.options) {
        if (!Object.prototype.hasOwnProperty.call(node.options, "one")) {
          missingPluralBranches.push(`${node.value}:missing_one`);
        }
        if (!Object.prototype.hasOwnProperty.call(node.options, "other")) {
          missingPluralBranches.push(`${node.value}:missing_other`);
        }
        for (const opt of Object.values(node.options)) {
          if (opt && Array.isArray(opt.value)) walkAst(opt.value);
        }
      }
    }
  }

  walkAst(ast);
  return { placeholders, boldCount, missingPluralBranches };
}

function setsEqual(a, b) {
  if (a.size !== b.size) return false;
  for (const v of a) {
    if (!b.has(v)) return false;
  }
  return true;
}

for (const key of enKeys) {
  const enVal = getByDot(en, key);
  if (typeof enVal !== "string") continue;

  let enInfo;
  try {
    enInfo = inspectIcu(enVal, "en");
  } catch (err) {
    textProblems.push({ key, lang: "en", reason: `ICU parse error: ${err.message}` });
    continue;
  }
  if (enInfo.missingPluralBranches.length > 0) {
    textProblems.push({ key, lang: "en", reason: `plural missing branch (${enInfo.missingPluralBranches.join(", ")})` });
  }

  for (const [lang, dict] of [["hi", hi], ["kn", kn]]) {
    const val = getByDot(dict, key);
    if (typeof val !== "string") continue;

    let info;
    try {
      info = inspectIcu(val, lang);
    } catch (err) {
      textProblems.push({ key, lang, reason: `ICU parse error: ${err.message}` });
      continue;
    }

    if (!setsEqual(enInfo.placeholders, info.placeholders)) {
      textProblems.push({
        key,
        lang,
        reason: `placeholders differ (en: [${[...enInfo.placeholders].sort().join(", ")}], ${lang}: [${[...info.placeholders].sort().join(", ")}])`,
      });
    }
    if (enInfo.boldCount !== info.boldCount) {
      textProblems.push({
        key,
        lang,
        reason: `<bold> tag count differs (en: ${enInfo.boldCount}, ${lang}: ${info.boldCount})`,
      });
    }
    if (info.missingPluralBranches.length > 0) {
      textProblems.push({
        key,
        lang,
        reason: `plural missing branch (${info.missingPluralBranches.join(", ")})`,
      });
    }
  }
}

console.log(`Files scanned: ${files.length}`);
console.log(`Static calls checked: ${staticCallsChecked}`);
console.log(`Missing namespaces (${missingNamespaces.length}):`);
for (const item of missingNamespaces) {
  console.log(`  - ${item.file}:${item.line} | ${item.varName} = useTranslations("${item.ns}")`);
}
console.log(`Missing static keys (${missingKeys.length}):`);
for (const item of missingKeys) {
  console.log(`  - ${item.file}:${item.line} | ${item.varName}("${item.key}") -> ${item.fullKey}`);
}
console.log(`Dynamic calls for manual review (${dynamicCalls.length}):`);
for (const item of dynamicCalls) {
  console.log(`  - ${item.file}:${item.line} | ${item.varName}(${item.expr}) [ns: ${item.ns}]`);
}
console.log(`Locale coverage (info): ${enKeys.size} keys in en.json | missing in hi.json: ${missingInHi.length} | missing in kn.json: ${missingInKn.length}`);
console.log(`Unknown keys in hi.json (${unknownInHi.length}):`);
for (const k of unknownInHi) console.log(`  - ${k}`);
console.log(`Unknown keys in kn.json (${unknownInKn.length}):`);
for (const k of unknownInKn) console.log(`  - ${k}`);
console.log(`Dynamic keys verified (${dynamicChecked.length})`);
console.log(`Dynamic keys missing (${dynamicMissing.length}):`);
for (const item of dynamicMissing) {
  console.log(`  - ${item.source} -> ${item.fullKey} (missing in: ${item.missingLocales.join(", ")})`);
}
console.log(`Placeholder/ICU problems (${textProblems.length}):`);
for (const p of textProblems) {
  console.log(`  - ${p.key} [${p.lang}]: ${p.reason}`);
}

if (
  missingNamespaces.length > 0 ||
  missingKeys.length > 0 ||
  unknownInHi.length > 0 ||
  unknownInKn.length > 0 ||
  dynamicMissing.length > 0 ||
  textProblems.length > 0
) {
  process.exit(1);
}
