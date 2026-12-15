#!/usr/bin/env node
/* 文章途中の演出切替（ADR-0014）の検証:
 * 第1章「はなす：和子（半券を見せる）」で、会話中は民宿みやけ＋和子表示、
 * 「篠原は窓の外を見た。」のページで夕日に染まる海＋人物なしへ切り替わること。
 * セーブ／ロードで切替前後の背景が復元されることも確認する。
 * スクリーンショットは verify/31〜32。
 * 実行: NODE_PATH=/tmp/setouchi-verify/node_modules node tools/verify-staged-background.js */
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
      res.writeHead(200, { "Content-Type": MIME[path.extname(file)] || "application/octet-stream" });
      res.end(data);
    });
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const url = `http://127.0.0.1:${server.address().port}/`;

  const browser = await chromium.launch({
    executablePath: EXE,
    args: ["--autoplay-policy=no-user-gesture-required"],
  });
  const page = await (await browser.newContext(
    { viewport: { width: 900, height: 980 } })).newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  const bad = [];
  page.on("response", (r) => { if (r.status() >= 400) bad.push(r.url()); });

  const game = () => page.evaluate(() => window.__gameState());
  const bgm = () => page.evaluate(() => window.__bgmState());
  const view = () => page.evaluate(() => ({
    scene: document.getElementById("scene-image").getAttribute("src"),
    place: document.getElementById("place-label").textContent,
    portraitHidden: document.getElementById("portrait-box").hidden,
    portrait: document.getElementById("portrait").getAttribute("src"),
  }));
  const clickCmd = async (labelPart) => {
    const btns = page.locator("#command-menu button");
    for (let i = 0; i < await btns.count(); i += 1) {
      if ((await btns.nth(i).textContent()).includes(labelPart)) {
        await btns.nth(i).click();
        await page.waitForTimeout(350);
        return true;
      }
    }
    return false;
  };
  // 現在ページの全文表示まで待つ（ページ送りはしない）
  const waitPage = () => page.waitForFunction(() => {
    const s = window.__gameState();
    return !s.pendingImage && s.textShown === s.textPageFull;
  }, null, { timeout: 20000 });
  const shot = (name) => page.screenshot({ path: path.join(ROOT, "verify", name) });

  await page.goto(url);
  await page.waitForTimeout(600);
  await page.click("#start-button");
  await page.waitForTimeout(400);

  check("ferry->port", await clickCmd("潮見島に到着する"));
  check("port->minshuku", await clickCmd("民宿「みやけ」へ"));
  check("talk kazuko", await clickCmd("はなす：和子"));
  check("room ticket", await clickCmd("澪の部屋"));
  check("show ticket", await clickCmd("半券を見せる"));
  await waitPage();

  // 会話の冒頭: 民宿みやけ背景＋和子表示、場所ラベルも民宿
  let v = await view();
  let s = await game();
  check("minshuku background during talk",
    (v.scene || "").includes("minshuku.png"), v.scene);
  check("kazuko visible during talk",
    !v.portraitHidden && (v.portrait || "").includes("kazuko"), v.portrait);
  check("place is minshuku", v.place.includes("民宿"), v.place);
  check("speaker kazuko", s.speaker === "kazuko", s.speaker);
  check("bgm still explore", (await bgm()).desired === "explore");
  await shot("31-staged-minshuku.png");

  // セーブして、切替前ページの復元も後で確認する
  await page.click("#save-button");
  await page.waitForTimeout(200);

  // ページを送り、「窓の外」のページに着くまでは民宿のままであること
  let sawWindowPage = false;
  for (let i = 0; i < 10 && !sawWindowPage; i += 1) {
    s = await game();
    if (s.textPageFull.includes("窓の外")) { sawWindowPage = true; break; }
    v = await view();
    check(`minshuku kept before window page ${i}`,
      (v.scene || "").includes("minshuku.png"), v.scene);
    if (!s.hasNextPage) break;
    await page.click("#text-window");
    await page.waitForTimeout(150);
    await waitPage();
  }
  check("reached window page", sawWindowPage);

  // 「篠原は窓の外を見た。」のページ: 夕日の海＋人物なし＋夕景ラベル＋ending曲
  v = await view();
  s = await game();
  check("sunset background at window page",
    (v.scene || "").includes("sunset.png"), v.scene);
  check("portrait hidden at window page", v.portraitHidden);
  check("place is sunset", v.place.includes("夕景"), v.place);
  check("speaker cleared", s.speaker === null, String(s.speaker));
  check("bgm ending at window page", (await bgm()).desired === "ending");
  await shot("32-staged-sunset.png");

  // 最後まで送ると第1章終了文に到達し、背景は夕景のまま
  for (let i = 0; i < 10; i += 1) {
    s = await game();
    if (!s.hasNextPage) break;
    await page.click("#text-window");
    await page.waitForTimeout(150);
    await waitPage();
  }
  s = await game();
  v = await view();
  check("at chapter1_end", s.sceneId === "chapter1_end", s.sceneId);
  check("sunset kept at chapter end", (v.scene || "").includes("sunset.png"));

  // ロードで切替前の民宿背景＋和子表示に戻る
  await page.click("#load-button");
  await page.waitForTimeout(400);
  await waitPage();
  v = await view();
  check("load restores minshuku", (v.scene || "").includes("minshuku.png"), v.scene);
  check("load restores kazuko", !v.portraitHidden &&
    (v.portrait || "").includes("kazuko"), v.portrait);
  check("load restores place", v.place.includes("民宿"), v.place);

  check("no JS errors", errors.length === 0, errors.join(" | "));
  check("no HTTP errors", bad.length === 0, bad.join(" | "));

  console.log(`\nPASS ${pass} / FAIL ${fail}`);
  await browser.close();
  server.close();
  process.exit(fail ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(1); });
