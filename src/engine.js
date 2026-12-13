"use strict";
/*
* 瀬戸内の澪標 ADVエンジン
* シーン・会話・コマンドは data/scenario.json に分離されている。
* エンジンはフラグ・持ち物・シーン遷移・コマンド選択だけを担う汎用部品。
*
* scenario.json の形式:
* {
* "startScene": "ferry",
* "items": { "ticket": { "name": "フェリーの半券", "desc": "..."}},
* "scenes": {
* "<sceneId>": {
* "chapter": "第1章...",
* "place": "潮見島・港",
* "theme": { "sky": ["#...", "#..."], "sea": ["#...", "#..."]},
* "image": "img/scene/port.png",  // 情景画（省略時はthemeのグラデーション）
* "bgm": "explore",              // 場面の曲ID（musicのキー。省略時は前の曲を継続）
* "speaker": "okabe",            // シーン入場時に表示するキャラ画
* "lines": ["シーン入場時のテキスト",...],
* "commands": [
* { "label": "はなす：岡部船長", "lines": [...], "speaker": "okabe", "bgm": "tension",
* "setFlag": "heard_captain", "giveItem": "ticket",
* "goto": "port",
* "requiresFlag": "...", "requiresItem": "...", "hideIfFlag": "..."}
*]
*}
*}
*}
*/

const state = {
data: null,
sceneId: null,
flags: new Set(),
items: [],
selected: 0,
visibleCommands: [],
};

const el = {
chapter: document.getElementById("chapter-label"),
sky: document.getElementById("scene-sky"),
sea: document.getElementById("scene-sea"),
sceneImage: document.getElementById("scene-image"),
portraitBox: document.getElementById("portrait-box"),
portrait: document.getElementById("portrait"),
portraitName: document.getElementById("portrait-name"),
place: document.getElementById("place-label"),
text: document.getElementById("text-window"),
menu: document.getElementById("command-menu"),
overlay: document.getElementById("start-overlay"),
startButton: document.getElementById("start-button"),
muteButton: document.getElementById("mute-button"),
volumeSlider: document.getElementById("volume-slider"),
};

/* ---- 音楽（BGM） ----
* 曲の対応は data/scenario.json の music（ID→{name, src}）。
* シーン／コマンドの bgm で切り替え、同じ曲なら再生し直さない。
* ブラウザ制約のため、開始オーバーレイのクリック後に再生を始める。
* 音量・ミュートは localStorage に保存する。 */
const AUDIO_KEY = "setouchi-miotsukushi-audio";
const bgm = {
player: new Audio(),
current: null,   // 再生中（または再生予定）の曲ID
desired: null,   // 場面が要求している曲ID
started: false,  // ユーザー操作で再生解禁済みか
volume: 0.8,
muted: false,
fadeTimer: null,
};
bgm.player.loop = true;
bgm.player.preload = "auto";
try {
const saved = JSON.parse(localStorage.getItem(AUDIO_KEY) || "{}");
if (typeof saved.volume === "number") bgm.volume = saved.volume;
if (typeof saved.muted === "boolean") bgm.muted = saved.muted;
} catch (err) { /* 保存が壊れていても既定値で進む */ }

function saveAudioSettings() {
try {
localStorage.setItem(AUDIO_KEY,
JSON.stringify({ volume: bgm.volume, muted: bgm.muted }));
} catch (err) { /* 保存できなくても再生は続ける */ }
}

function applyVolume() {
clearInterval(bgm.fadeTimer); // 進行中のフェードに上書きされないように
bgm.player.volume = bgm.muted ? 0 : bgm.volume;
el.muteButton.textContent = bgm.muted ? "✕" : "♪";
el.muteButton.classList.toggle("muted", bgm.muted);
el.volumeSlider.value = String(Math.round(bgm.volume * 100));
}

function fadeTo(target, done) {
clearInterval(bgm.fadeTimer);
const from = bgm.player.volume;
const steps = 12;
let i = 0;
bgm.fadeTimer = setInterval(() => {
i += 1;
bgm.player.volume = from + (target - from) * (i / steps);
if (i >= steps) {
clearInterval(bgm.fadeTimer);
if (done) done();
}
}, 50);
}

function playBgm(id) {
if (!id || id === bgm.current) return;
const def = state.data && state.data.music && state.data.music[id];
if (!def || !def.src) return;
bgm.current = id;
const start = () => {
bgm.player.src = def.src;
bgm.player.volume = 0;
const p = bgm.player.play();
if (p && p.catch) p.catch(() => { /* 再生拒否時は次の操作で再試行 */ });
fadeTo(bgm.muted ? 0 : bgm.volume);
};
if (bgm.player.src && !bgm.player.paused) {
fadeTo(0, start);
} else {
start();
}
}

function requestBgm(id) {
if (!id) return;
bgm.desired = id;
if (bgm.started) playBgm(id);
}

el.muteButton.addEventListener("click", () => {
bgm.muted = !bgm.muted;
saveAudioSettings();
applyVolume();
});
el.volumeSlider.addEventListener("input", () => {
bgm.volume = Number(el.volumeSlider.value) / 100;
if (bgm.volume > 0) bgm.muted = false;
saveAudioSettings();
applyVolume();
});
applyVolume();
// 検証・デバッグ用に現在の再生状態を公開する
window.__bgmState = () => ({
current: bgm.current,
desired: bgm.desired,
src: bgm.player.currentSrc || bgm.player.src,
paused: bgm.player.paused,
muted: bgm.muted,
volume: bgm.volume,
playerVolume: bgm.player.volume,
});

function showPortrait(speakerId) {
const def = speakerId && state.data.characters
? state.data.characters[speakerId]
: null;
if (!def || !def.image) {
el.portraitBox.hidden = true;
return;
}
el.portrait.src = def.image;
el.portrait.alt = def.name || "";
el.portraitName.textContent = def.name || "";
el.portraitBox.hidden = false;
}

function showLines(lines) {
el.text.textContent = (lines || []).join("\n");
}

function commandVisible(cmd) {
if (cmd.requiresFlag &&!state.flags.has(cmd.requiresFlag)) return false;
if (cmd.requiresItem &&!state.items.includes(cmd.requiresItem)) return false;
if (cmd.hideIfFlag && state.flags.has(cmd.hideIfFlag)) return false;
return true;
}

function itemsCommand() {
return {
label: "もちもの",
action() {
if (state.items.length === 0) {
showLines(["持ち物はない。"]);
return;
}
const lines = state.items.map((id) => {
const def = state.data.items[id] || { name: id, desc: ""};
return `${def.desc}`;
});
showLines(lines);
},
};
}

function renderMenu() {
const scene = state.data.scenes[state.sceneId];
state.visibleCommands = (scene.commands || []).filter(commandVisible);
state.visibleCommands.push(itemsCommand());
if (state.selected >= state.visibleCommands.length) state.selected = 0;

el.menu.innerHTML = "";
state.visibleCommands.forEach((cmd, i) => {
const btn = document.createElement("button");
btn.type = "button";
btn.textContent = cmd.label;
if (i === state.selected) btn.classList.add("selected");
btn.addEventListener("mouseenter", () => {
state.selected = i;
renderMenuSelection();
});
btn.addEventListener("click", () => executeCommand(i));
el.menu.appendChild(btn);
});
}

function renderMenuSelection() {
[...el.menu.children].forEach((btn, i) => {
btn.classList.toggle("selected", i === state.selected);
});
}

function enterScene(sceneId) {
const scene = state.data.scenes[sceneId];
if (!scene) {
showLines([`（シーン「${sceneId}」が見つからない）`]);
return;
}
state.sceneId = sceneId;
state.selected = 0;
el.chapter.textContent = scene.chapter || "";
el.place.textContent = scene.place || "";
if (scene.theme) {
if (scene.theme.sky) {
el.sky.style.background =
`linear-gradient(${scene.theme.sky[0]}, ${scene.theme.sky[1]})`;
}
if (scene.theme.sea) {
el.sea.style.background =
`linear-gradient(${scene.theme.sea[0]}, ${scene.theme.sea[1]})`;
}
}
if (scene.image) {
el.sceneImage.src = scene.image;
el.sceneImage.hidden = false;
} else {
el.sceneImage.hidden = true;
el.sceneImage.removeAttribute("src");
}
showPortrait(scene.speaker);
showLines(scene.lines);
requestBgm(scene.bgm);
renderMenu();
}

function executeCommand(index) {
const cmd = state.visibleCommands[index];
if (!cmd) return;
if (cmd.action) {
cmd.action();
return;
}
if (cmd.setFlag) state.flags.add(cmd.setFlag);
if (cmd.giveItem &&!state.items.includes(cmd.giveItem)) {
state.items.push(cmd.giveItem);
}
if (cmd.goto) {
const next = state.data.scenes[cmd.goto];
enterScene(cmd.goto);
if (cmd.speaker) showPortrait(cmd.speaker);
// 移動コマンド自体のテキストがある場合は、移動先の導入文の前に差し込む
if (cmd.lines && cmd.lines.length && next) {
showLines([...cmd.lines, "",...(next.lines || [])]);
}
return;
}
showPortrait(cmd.speaker);
showLines(cmd.lines);
requestBgm(cmd.bgm);
renderMenu();
}

document.addEventListener("keydown", (ev) => {
if (!el.overlay.hidden) return; // 開始オーバーレイ表示中はコマンド操作を受けない
if (ev.key === "ArrowDown" || ev.key === "ArrowRight") {
ev.preventDefault();
state.selected =
(state.selected + 1) % Math.max(state.visibleCommands.length, 1);
renderMenuSelection();
} else if (ev.key === "ArrowUp" || ev.key === "ArrowLeft") {
ev.preventDefault();
const n = Math.max(state.visibleCommands.length, 1);
state.selected = (state.selected - 1 + n) % n;
renderMenuSelection();
} else if (ev.key === "Enter") {
ev.preventDefault();
executeCommand(state.selected);
}
});

async function boot() {
try {
const res = await fetch("data/scenario.json");
if (!res.ok) throw new Error(`HTTP ${res.status}`);
state.data = await res.json();
} catch (err) {
showLines([
"シナリオデータ（data/scenario.json）を読み込めなかった。",
"ローカルサーバー経由で開いているか確認してほしい（README参照）。",
String(err),
]);
return;
}
enterScene(state.data.startScene);
el.startButton.focus();
}

el.startButton.addEventListener("click", () => {
bgm.started = true;
el.overlay.hidden = true;
playBgm(bgm.desired);
});

boot();
