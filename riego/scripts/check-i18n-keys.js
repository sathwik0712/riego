#!/usr/bin/env node
/* eslint-disable @typescript-eslint/no-require-imports */
"use strict";

const fs = require("fs");
const path = require("path");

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

if (
  missingNamespaces.length > 0 ||
  missingKeys.length > 0 ||
  unknownInHi.length > 0 ||
  unknownInKn.length > 0
) {
  process.exit(1);
}
