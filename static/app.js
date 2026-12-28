/* 宿舍小账本 · 前端（原生 JS，无框架）
 * 页面：成员 → 一句话记账(AI) → 表单(手动/确认) → 账本 → 余额与结算
 */
"use strict";

let state = { members: [], entries: [], balances: [], settlement: [], sum_cents: 0 };
let formMode = "manual";       // "manual" | "confirm"
let pendingAI = null;          // 最近一次 AI 解析的候选（仅用于提示；以表单为准）

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function yuan(cents) { return (cents / 100).toFixed(2); }

function todayStr() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate());
}

async function api(method, url, body) {
  const opts = { method: method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  let data = null;
  try { data = await res.json(); } catch (e) { /* ignore */ }
  if (!res.ok) {
    const err = new Error((data && data.error) || ("请求失败（HTTP " + res.status + "）"));
    err.status = res.status;
    throw err;
  }
  return data || {};
}

async function refresh() {
  state = await api("GET", "/api/state");
  render();
}

/* ---------------- 渲染 ---------------- */

function render() {
  renderMembers();
  renderMeSelect();
  renderOptionLists();
  renderShares();
  renderEntries();
  renderBalances();
  renderSettlement();
}

function renderMembers() {
  const box = $("#member-list");
  if (!state.members.length) {
    box.innerHTML = '<span class="empty">还没有成员，先添加室友吧（比如：小A、小B、小C、小D）</span>';
    return;
  }
  box.innerHTML = state.members.map((m) =>
    '<span class="chip">' + esc(m) +
    '<button type="button" data-del-member="' + esc(m) + '" title="删除成员">×</button></span>'
  ).join("");
}

function renderMeSelect() {
  const sel = $("#me-select");
  const prev = sel.value;
  if (!state.members.length) {
    sel.innerHTML = '<option value="">（先添加成员）</option>';
    return;
  }
  sel.innerHTML = state.members.map((m) =>
    '<option value="' + esc(m) + '">' + esc(m) + "</option>").join("");
  if (state.members.indexOf(prev) !== -1) sel.value = prev;
}

function renderOptionLists() {
  const pay = $("#payer-options");
  const part = $("#participant-options");
  if (!state.members.length) {
    pay.innerHTML = '<span class="empty">先添加成员</span>';
    part.innerHTML = '<span class="empty">先添加成员</span>';
    return;
  }
  pay.innerHTML = state.members.map((m) =>
    '<label class="chip"><input type="radio" name="payer" value="' + esc(m) + '"> ' + esc(m) + "</label>"
  ).join("");
  part.innerHTML = state.members.map((m) =>
    '<label class="chip"><input type="checkbox" class="participant-cb" value="' + esc(m) + '"> ' + esc(m) + "</label>"
  ).join("");
}

function renderShares() {
  const box = $("#share-inputs");
  box.innerHTML = state.members.map((m) =>
    '<label>' + esc(m) + ' <input type="number" min="0" step="0.01" data-share="' + esc(m) + '" placeholder="0.00"></label>'
  ).join("");
  const exact = document.querySelector('input[name="split"]:checked');
  box.hidden = !(exact && exact.value === "exact");
}

function renderEntries() {
  const box = $("#entries");
  if (!state.entries.length) {
    box.innerHTML = '<p class="empty">还没有账目。用上面的「一句话记账」或「手动记账」记第一笔。</p>';
    return;
  }
  box.innerHTML = state.entries.map((e) => {
    const shares = e.participants.map((p) =>
      esc(p) + " " + yuan(e.shares_cents[p] || 0)).join("，");
    const splitLabel = e.split === "equal" ? "均分" : "指定金额";
    return '<div class="entry"><div class="main">' +
      '<div class="title">' + esc(e.desc || "（无描述）") + '</div>' +
      '<div class="meta">' + esc(e.date) + " · 付款人 " + esc(e.payer) +
      " · ¥" + yuan(e.amount_cents) + " · " + splitLabel + "：" + shares + "</div>" +
      '</div><button type="button" class="del" data-del-entry="' + e.id + '">删除</button></div>';
  }).join("");
}

function renderBalances() {
  const box = $("#balances");
  if (!state.members.length) {
    box.innerHTML = '<p class="empty">还没有成员。</p>';
    return;
  }
  box.innerHTML = state.balances.map((b) => {
    let cls = "";
    let sign = "";
    if (b.cents > 0) { cls = "plus"; sign = "+"; }
    else if (b.cents < 0) { cls = "minus"; }
    return '<div class="bal ' + cls + '"><span>' + esc(b.name) + "</span><b>" +
      sign + esc(b.yuan) + "</b></div>";
  }).join("");
  $("#sum-note").textContent = "注：全体成员净余额之和 = " +
    yuan(state.sum_cents || 0) + " 元（恒为 0）。正数=别人欠他，负数=他欠别人。";
}

function renderSettlement() {
  const box = $("#settlement");
  if (state.members.length < 2) {
    box.innerHTML = '<p class="empty">至少需要 2 名成员才能结算。</p>';
    return;
  }
  if (!state.settlement.length) {
    box.innerHTML = '<p class="empty">全部结清，无需转账 🎉</p>';
    return;
  }
  box.innerHTML = state.settlement.map((t) =>
    '<span class="transfer">' + esc(t.from) + ' <span class="arrow">→</span> ' + esc(t.to) +
    ' <span class="amt">¥' + esc(t.amount) + "</span></span>"
  ).join("");
}

/* ---------------- 表单 ---------------- */

function showFormMsg(text, cls) {
  const m = $("#form-msg");
  m.textContent = text || "";
  m.className = "msg" + (cls ? " " + cls : "");
}

function resetForm() {
  formMode = "manual";
  pendingAI = null;
  $("#form-title").textContent = "手动记账";
  $("#submit-btn").textContent = "记一笔";
  $("#cancel-ai-btn").hidden = true;
  const f = $("#entry-form");
  if (f) f.reset();
  $("#f-date").value = todayStr();
  $$("#payer-options input, #participant-options input").forEach((i) => { i.checked = false; });
  $$('input[name="split"]').forEach((r) => { r.checked = (r.value === "equal"); });
  const box = $("#share-inputs");
  if (box) {
    box.hidden = true;
    $$("input", box).forEach((i) => { i.value = ""; });
  }
}

function fillFormFromCandidate(c) {
  formMode = "confirm";
  pendingAI = c;
  $("#form-title").textContent = "确认 AI 解析结果（可修改）";
  $("#submit-btn").textContent = "确认入账";
  $("#cancel-ai-btn").hidden = false;

  $("#f-date").value = c.date || todayStr();
  $("#f-amount").value = c.amount || "";
  $("#f-desc").value = c.desc || "";

  $$("#payer-options input[name=payer]").forEach((r) => { r.checked = (r.value === c.payer); });
  const set = new Set(c.participants || []);
  $$("#participant-options input.participant-cb").forEach((cb) => { cb.checked = set.has(cb.value); });

  const sp = (c.split === "exact") ? "exact" : "equal";
  $$('input[name="split"]').forEach((r) => { r.checked = (r.value === sp); });
  const box = $("#share-inputs");
  box.hidden = (sp !== "exact");
  if (sp === "exact" && c.shares) {
    $$("input", box).forEach((inp) => {
      const k = inp.getAttribute("data-share");
      if (c.shares[k] !== undefined) inp.value = c.shares[k];
    });
  }
  showFormMsg("解析结果已填入表单，请逐项核对（可修改），确认无误后点「确认入账」。", "ok");
}

/* ---------------- 事件 ---------------- */

$("#member-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const inp = $("#member-name");
  const name = inp.value;
  try {
    const data = await api("POST", "/api/members", { name: name });
    inp.value = "";
    state = data.state;
    render();
  } catch (err) {
    window.alert(err.message);
  }
});

$("#ai-text").addEventListener("keydown", (ev) => {
  if (ev.key === "Enter") { ev.preventDefault(); $("#ai-btn").click(); }
});

$("#ai-btn").addEventListener("click", async () => {
  const msg = $("#ai-msg");
  const text = $("#ai-text").value.trim();
  msg.textContent = "";
  msg.className = "msg";
  if (!text) {
    msg.textContent = "请先输入一句话，例如：小A垫了 86 块外卖，4 个人平分";
    msg.className = "msg err";
    return;
  }
  if (!state.members.length) {
    msg.textContent = "请先添加成员（至少 1 人）";
    msg.className = "msg err";
    return;
  }
  $("#ai-btn").disabled = true;
  msg.textContent = "解析中…（调用模型）";
  try {
    const data = await api("POST", "/api/parse", { text: text, me: $("#me-select").value });
    fillFormFromCandidate(data.candidate);
    msg.textContent = "解析成功 ✅ 已填入下面第 3 步的表单，请核对后点「确认入账」。";
    msg.className = "msg ok";
    $("#form-card").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    msg.textContent = "解析失败：" + err.message;
    msg.className = "msg err";
  } finally {
    $("#ai-btn").disabled = false;
  }
});

$$('input[name="split"]').forEach((r) => {
  r.addEventListener("change", () => {
    const exact = document.querySelector('input[name="split"]:checked');
    $("#share-inputs").hidden = !(exact && exact.value === "exact");
  });
});

$("#entry-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const date = $("#f-date").value;
  const amount = $("#f-amount").value.trim();
  const desc = $("#f-desc").value;
  const payerEl = document.querySelector('#payer-options input[name="payer"]:checked');
  const payer = payerEl ? payerEl.value : "";
  const participants = $$("#participant-options input.participant-cb:checked").map((cb) => cb.value);
  const splitEl = document.querySelector('input[name="split"]:checked');
  const split = splitEl ? splitEl.value : "equal";

  if (!amount) { showFormMsg("请填写金额", "err"); return; }
  if (!payer) { showFormMsg("请选择付款人", "err"); return; }
  if (!participants.length) { showFormMsg("请选择参与人（至少一个）", "err"); return; }

  const payload = { date: date, amount: amount, desc: desc, payer: payer, participants: participants, split: split };
  if (split === "exact") {
    payload.shares = {};
    $$("#share-inputs input").forEach((inp) => {
      if (inp.value !== "") payload.shares[inp.getAttribute("data-share")] = inp.value;
    });
  }

  const wasConfirm = (formMode === "confirm");
  try {
    const data = await api("POST", "/api/entries", payload);
    state = data.state;
    render();
    resetForm();
    showFormMsg(wasConfirm ? "已确认入账 ✅" : "已记一笔 ✅", "ok");
  } catch (err) {
    showFormMsg("入账失败：" + err.message, "err");
  }
});

$("#cancel-ai-btn").addEventListener("click", () => {
  resetForm();
  showFormMsg("已取消，没有入账。", "ok");
});

document.addEventListener("click", async (ev) => {
  const delM = ev.target.closest ? ev.target.closest("[data-del-member]") : null;
  if (delM) {
    const name = delM.getAttribute("data-del-member");
    if (!window.confirm("删除成员「" + name + "」？（已有账目的成员不能删）")) return;
    try {
      const data = await api("DELETE", "/api/members/" + encodeURIComponent(name));
      state = data.state;
      render();
    } catch (err) {
      window.alert(err.message);
    }
    return;
  }
  const delE = ev.target.closest ? ev.target.closest("[data-del-entry]") : null;
  if (delE) {
    const id = delE.getAttribute("data-del-entry");
    if (!window.confirm("删除这笔账？删除后余额与结算会重算。")) return;
    try {
      const data = await api("DELETE", "/api/entries/" + id);
      state = data.state;
      render();
    } catch (err) {
      window.alert(err.message);
    }
  }
});

/* ---------------- 启动 ---------------- */
(async function init() {
  try {
    await refresh();
    resetForm();
  } catch (err) {
    window.alert("加载失败：" + err.message);
  }
})();
