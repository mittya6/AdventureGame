#!/usr/bin/env node
/* テキスト固定高さ＋ページ送り（ADR-0013）の検証:
 * - 文章量によらずテキスト枠の高さとコマンドUIの位置が一定
 * - 長文がページ分割され、▼表示→クリックで次ページへ進む
 * - タイプライター表示中クリックはそのページの全文表示、次クリックで次ページ
 * - Enter／スペースでもページ送りできる
 * - バックログには全文が残り、セーブ／ロードでページ位置も復元される
 * - スマホ幅でも固定高さで崩れない
 * 実行: NODE_PATH=/tmp/setouchi-verify/node_modules node tools/verify-text-paging.js
 * （playwright-core と chromium_headless_shell が必要） */
"use strict";
const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright-core");

const ROOT = path.dirname(__dirname);
const EXE = process.env.CHROMIUM_EXE ||
  path.join(process.env.HOME,
    ".cache/ms-playwright/chromium_headless_shell-1259/" +
    "chrome-headless-shell-linux64/chrome-headless-shell");
const MIME = { ".html": "text/html", ".js": "text/javascript",
  ".css": "text/css", ".json": "application/json", ".png": "image/png",
  ".ogg": "audio/ogg", ".mid": "audio/midi" };

let pass = 0, fail = 0;
function check(name, ok, extra) {
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${extra ? " " + extra : ""}`);
  if (ok) pass += 1; else fail += 1;
}

async function main() {
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split("?")[0]);
    const file = path.join(ROOT, url === "/" ? "index.html" : url);
    fs.readFile(file, (err, data) => {
      if (err) { res.writeHead(404); res.end(); return; }
      res.writeHead(200, {
        "Content-Type": MIME[path.extname(file)] || "application/octet-stream",
        "Cache-Control": "no-store",
      });
      res.end(data);
    });
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const url = `http://127.0.0.1:${server.address().port}/`;

  const browser = await chromium.launch({
    executablePath: EXE,
    args: ["--autoplay-policy=no-user-gesture-required"],
  });
  const context = await browser.newContext({ viewport: { width: 900, height: 980 } });
  // テキスト速度「一瞬」で開始し、ページ分割そのものを観測する
  await context.addInitScript(() => {
    localStorage.setItem("setouchi-miotsukushi-settings",
      JSON.stringify({ textSpeed: 0 }));
  });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  const bad = [];
  page.on("response", (r) => { if (r.status() >= 400) bad.push(r.url()); });

  const game = () => page.evaluate(() => window.__gameState());
  const layout = () => page.evaluate(() => {
    const text = document.getElementById("text-window").getBoundingClientRect();
    const menu = document.getElementById("command-menu").getBoundingClientRect();
    const body = document.getElementById("text-body");
    return {
      textHeight: Math.round(text.height),
      textBottom: Math.round(text.bottom),
      menuY: Math.round(menu.y),
      bodyScrollH: body.scrollHeight,
      bodyClientH: body.clientHeight,
    };
  });
  const clickCmd = async (labelPart) => {
    const btns = page.locator("#command-menu button");
    for (let i = 0; i < await btns.count(); i += 1) {
      if ((await btns.nth(i).textContent()).includes(labelPart)) {
        await btns.nth(i).click();
        await page.waitForTimeout(250);
        return true;
      }
    }
    return false;
  };

  await page.goto(url);
  await page.waitForTimeout(500);
  await page.click("#start-button");
  await page.waitForTimeout(300);

  // 短文（導入文）での枠の高さ・コマンド位置
  const shortLayout = await layout();
  let s = await game();
  check("導入文は1ページで▼なし",
    s.pageCount === 1 && !s.hasNextPage && !s.pageIndicatorVisible,
    JSON.stringify({ pages: s.pageCount }));

  // 長文（和子からの手紙）はページ分割される
  check("手紙コマンド", await clickCmd("和子からの手紙"));
  s = await game();
  const longLayout = await layout();
  check("長文が複数ページに分割される",
    s.pageCount >= 2 && s.pageIndex === 0 && s.hasNextPage,
    JSON.stringify({ pages: s.pageCount, shown: s.textShown.length,
      full: s.textFull.length }));
  check("続きがあるとき▼が表示される", s.pageIndicatorVisible === true);
  check("枠の高さとコマンド位置が文章量で変わらない",
    longLayout.textHeight === shortLayout.textHeight &&
    longLayout.menuY === shortLayout.menuY,
    JSON.stringify({ shortLayout, longLayout }));
  check("ページ本文が枠からはみ出さない",
    longLayout.bodyScrollH <= longLayout.bodyClientH + 1,
    JSON.stringify(longLayout));
  await page.screenshot({ path: path.join(ROOT, "verify/29-text-paging.png") });

  // クリックで次ページへ。ページを連結すると全文になる（改行除く）
  const pageTexts = [s.textShown];
  while ((await game()).hasNextPage) {
    await page.click("#text-window");
    await page.waitForTimeout(150);
    pageTexts.push((await game()).textShown);
  }
  s = await game();
  const joined = pageTexts.join("").replace(/\n/g, "");
  check("クリックで最後のページまで進み▼が消える",
    !s.hasNextPage && !s.pageIndicatorVisible &&
    s.pageIndex === s.pageCount - 1,
    JSON.stringify({ index: s.pageIndex, pages: s.pageCount }));
  check("全ページを連結すると全文になる",
    joined === s.textFull.replace(/\n/g, ""),
    `${joined.length}/${s.textFull.replace(/\n/g, "").length}`);
  const endLayout = await layout();
  check("ページ送り後も枠の高さ・コマンド位置が一定",
    endLayout.textHeight === shortLayout.textHeight &&
    endLayout.menuY === shortLayout.menuY,
    JSON.stringify(endLayout));

  // バックログには全文が残る
  await page.click("#backlog-button");
  await page.waitForTimeout(250);
  const backlogText = await page.locator("#panel-body").textContent();
  check("バックログに手紙の全文が残る",
    backlogText.includes("手紙には、こう書かれていた。") &&
    backlogText.includes("娘の澪が帰省中に姿を消しました") &&
    backlogText.includes("（家出か、事件か。島に着けば分かる）"),
    backlogText.slice(0, 100));
  await page.click("#panel-close");

  // セーブ／ロードでページ位置も復元される（現在は手紙の最終ページ）
  const savedPage = s.pageIndex;
  await page.click("#save-button");
  await page.waitForTimeout(200);
  check("別のコマンドへ移動", await clickCmd("海と島々"));
  await page.click("#load-button");
  await page.waitForTimeout(300);
  s = await game();
  check("ロードでページ位置も復元される",
    s.pageIndex === savedPage && s.textShown === s.textPageFull &&
    s.textFull.includes("手紙には"),
    JSON.stringify({ index: s.pageIndex, savedPage }));

  // タイプライター: 表示中クリック=そのページ全文、次クリック=次ページ
  check("手紙を読み直す", await clickCmd("和子からの手紙"));
  await page.click("#settings-button");
  await page.waitForTimeout(200);
  await page.selectOption("#settings-text-speed", "60"); // ゆっくり
  await page.click("#panel-close");
  await page.waitForTimeout(300);
  s = await game();
  check("ゆっくり設定で1ページ目が表示途中",
    s.pageIndex === 0 && s.textShown.length > 0 &&
    s.textShown.length < s.textPageFull.length && !s.pageIndicatorVisible,
    `${s.textShown.length}/${s.textPageFull.length}`);
  await page.click("#text-window");
  await page.waitForTimeout(150);
  s = await game();
  check("表示中クリックでそのページの全文表示（まだ1ページ目）",
    s.pageIndex === 0 && s.textShown === s.textPageFull &&
    s.pageIndicatorVisible,
    JSON.stringify({ index: s.pageIndex }));
  await page.click("#text-window");
  await page.waitForTimeout(150);
  s = await game();
  check("全文表示後のクリックで次ページへ",
    s.pageIndex === 1, JSON.stringify({ index: s.pageIndex }));

  // Enter／スペースでも送れる（表示途中→全文、全文→次ページ or 終了）
  await page.evaluate(() => document.getElementById("text-window").focus());
  await page.keyboard.press(" ");
  await page.waitForTimeout(150);
  s = await game();
  check("スペースで現在ページの全文表示",
    s.textShown === s.textPageFull,
    `${s.textShown.length}/${s.textPageFull.length}`);
  if (s.hasNextPage) {
    await page.keyboard.press("Enter");
    await page.waitForTimeout(150);
    s = await game();
    check("Enterで次ページへ", s.pageIndex === 2,
      JSON.stringify({ index: s.pageIndex }));
  }

  // スマホ幅: 固定高さ・ページ分割・横スクロールなし
  const mobile = await context.newPage();
  await mobile.setViewportSize({ width: 390, height: 844 });
  await mobile.goto(url);
  await mobile.waitForTimeout(500);
  await mobile.click("#start-button");
  await mobile.waitForTimeout(300);
  const mLayout1 = await mobile.evaluate(() => {
    const text = document.getElementById("text-window").getBoundingClientRect();
    const menu = document.getElementById("command-menu").getBoundingClientRect();
    return {
      textHeight: Math.round(text.height), menuY: Math.round(menu.y),
      scrollW: document.documentElement.scrollWidth,
      innerW: window.innerWidth,
      state: window.__gameState(),
    };
  });
  check("スマホ幅でも導入文がページ分割される",
    mLayout1.state.pageCount >= 2 && mLayout1.state.pageIndicatorVisible,
    JSON.stringify({ pages: mLayout1.state.pageCount }));
  await mobile.click("#text-window");
  await mobile.waitForTimeout(200);
  const mLayout2 = await mobile.evaluate(() => {
    const text = document.getElementById("text-window").getBoundingClientRect();
    const menu = document.getElementById("command-menu").getBoundingClientRect();
    const body = document.getElementById("text-body");
    return {
      textHeight: Math.round(text.height), menuY: Math.round(menu.y),
      bodyScrollH: body.scrollHeight, bodyClientH: body.clientHeight,
      state: window.__gameState(),
    };
  });
  check("スマホ幅でも枠の高さ・コマンド位置が一定",
    mLayout2.textHeight === mLayout1.textHeight &&
    mLayout2.menuY === mLayout1.menuY &&
    mLayout1.scrollW <= mLayout1.innerW,
    JSON.stringify({ mLayout1: { h: mLayout1.textHeight, y: mLayout1.menuY },
      mLayout2: { h: mLayout2.textHeight, y: mLayout2.menuY } }));
  check("スマホ幅でもページ本文が枠からはみ出さない",
    mLayout2.bodyScrollH <= mLayout2.bodyClientH + 1,
    JSON.stringify(mLayout2));
  await mobile.screenshot({
    path: path.join(ROOT, "verify/30-text-paging-mobile.png") });

  check("JSエラーなし", errors.length === 0, errors.join(" | "));
  check("HTTPエラーなし", bad.length === 0, bad.join(" | "));

  await browser.close();
  server.close();
  console.log(`\nPASS ${pass} / FAIL ${fail}`);
  process.exit(fail ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(1); });
