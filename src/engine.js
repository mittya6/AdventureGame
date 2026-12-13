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
* "speaker": "okabe",            // シーン入場時に表示するキャラ画
* "lines": ["シーン入場時のテキスト",...],
* "commands": [
* { "label": "はなす：岡部船長", "lines": [...], "speaker": "okabe",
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
};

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
renderMenu();
}

document.addEventListener("keydown", (ev) => {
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
}

boot();
