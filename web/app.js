"use strict";

const $ = id => document.getElementById(id);
const pages = {practice:"词汇练习", mistakes:"错题集", library:"词库管理", reference:"速查表"};
const labels = {category:"题目类型", direction:"练习方向", level:"词汇等级（估计）", tense:"动词时态", person:"动词人称", noun_mode:"名词专项"};
let state, page = "practice", revision = 0, session, feedback = "", review = null;
let section, cardTerm = "", cardCategory = "", offset = 0, modalSave;
const view = $("view");

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function fail(error) {
  $("notice").textContent = error.message || String(error);
  $("notice").hidden = false;
}
function guard(fn) {
  return async (...args) => { try { await fn(...args); } catch (error) { fail(error); } };
}
function button(text, fn, cls) {
  const b = el("button", text, cls);
  b.type = "button";
  b.onclick = guard(fn);
  return b;
}
function select(items, value, change) {
  const node = el("select");
  for (const item of items) {
    const [key, title] = Array.isArray(item) ? item : [item, item];
    node.add(new Option(title, key));
  }
  node.value = value;
  if (change) node.onchange = guard(() => change(node.value));
  return node;
}
function field(title, input) {
  const label = el("label", title, "field");
  label.append(input);
  return label;
}
function input(value = "", type = "text") {
  const node = el("input");
  node.type = type; node.value = value;
  return node;
}
async function request(url, body, json = true) {
  const headers = {"X-Trainer":"web"};
  if (json) headers["Content-Type"] = "application/json";
  const response = await fetch(url, {method:"POST", headers, body:json ? JSON.stringify(body) : body});
  if (response.status === 401) { location.replace("/login"); throw Error("请登录"); }
  const payload = await response.json();
  if (!response.ok) throw Error(payload.error || "请求失败，请刷新后重试。");
  return payload;
}
function api(key, data = {}) {
  return request("/api/" + key, {library:state?.library, ...data});
}
function applyState(next) {
  state = next;
  const admin = !state.shared || state.admin;
  $("create").hidden = !admin || state.cloud;
  document.querySelector('[data-page="library"]').hidden = !admin;
  $("invite").hidden = !(state.shared && state.admin);
  $("resetPassword").hidden = $("invite").hidden;
  $("nickname").hidden = !state.shared;
  if (state.shared) {
    $("nickname").textContent = state.nickname || state.username;
    $("quit").textContent = "退出登录";
  }
  const lib = $("libraries");
  lib.replaceChildren(...state.libraries.map(([id, name]) => new Option(name, id)));
  lib.value = state.library;
  applyTheme(state.theme);
  metrics(state.stats);
}
function applyTheme(value) {
  document.documentElement.dataset.theme = value;
  $("theme").textContent = value === "dark" ? "切换浅色" : "切换深色";
}
function metrics(stats) {
  state.stats = stats;
  const rate = stats.today ? Math.round(100 * stats.correct / stats.today) + "%" : "—";
  $("metrics").replaceChildren(...[["今日答题",stats.today],["今日正确率",rate],["待复习错题",stats.pending]].map(([k,v]) => {
    const item = el("div", undefined, "metric");
    item.append(el("span",k),el("strong",String(v)));
    return item;
  }));
}
function clearList() {cardTerm = ""; cardCategory = ""; offset = 0;}
function navigate(key) {
  page = key; review = null; feedback = "";
  return render();
}
async function render() {
  const rev = ++revision;
  session = null;
  $("notice").hidden = true;
  $("title").textContent = review ? "错题重练" : pages[page];
  $("metrics").hidden = !["practice","mistakes"].includes(page);
  document.querySelectorAll("[data-page]").forEach(b => {
    if (b.dataset.page === page) b.setAttribute("aria-current","page"); else b.removeAttribute("aria-current");
  });
  view.replaceChildren();
  if (page === "practice") await practice(rev);
  if (page === "mistakes") await mistakes(rev);
  if (page === "library") await library(rev);
  if (page === "reference") await reference(rev);
}
function table(headings, rows) {
  const wrap = el("div", undefined, "tablebox");
  wrap.tabIndex = 0;
  const grid = el("table"), head = grid.createTHead().insertRow(), body = grid.createTBody();
  for (const title of headings) head.append(el("th",title));
  for (const values of rows) {
    const row = body.insertRow();
    for (const value of values) {
      const cell = row.insertCell();
      if (value instanceof Node) cell.append(value); else cell.textContent = value ?? "";
    }
  }
  wrap.append(grid);
  return wrap;
}
function blank(text) {return el("p",text,"empty");}
function modal(title, nodes, save, confirm = "保存") {
  $("dialogTitle").textContent = title;
  $("fields").replaceChildren(...nodes);
  $("dialogError").textContent = ""; $("confirm").textContent = confirm;
  modalSave = save; $("dialog").showModal();
}
$("cancel").onclick = () => $("dialog").close();
$("dialogForm").onsubmit = async event => {
  event.preventDefault();
  if ($("confirm").disabled) return;
  $("confirm").disabled = true;
  try {await modalSave(); $("dialog").close();}
  catch (error) {$("dialogError").textContent = error.message;}
  finally {$("confirm").disabled = false;}
};

async function practice(rev) {
  const filters = state.filters;
  const grammar = filters.direction === "德语词形";
  if (grammar) {
    filters.category = "名词";
    if (filters.noun_mode === "正常题型") filters.noun_mode = "全部题型";
  }
  if (!review) {
    const controls = el("div", undefined, "controls");
    for (const [key, title] of Object.entries(labels)) {
      if (!state.options[key]) continue;
      if (["tense","person"].includes(key) && filters.category !== "动词") continue;
      if (key === "noun_mode" && (filters.category !== "名词" || filters.direction === "德语 → 英语")) continue;
      let options = state.options[key];
      if (grammar && key === "noun_mode") options = options.filter(x => x !== "正常题型");
      const node = select(options, filters[key], async v => {filters[key] = v; feedback = ""; await render();});
      node.disabled = (grammar && key === "category") || (["tense","person"].includes(key) && filters.direction !== "英语 → 德语");
      const label = el("label",title); label.append(node); controls.append(label);
    }
    view.append(controls);
  }
  const pack = await api("round", review ? {review} : {filters});
  if (rev !== revision) return;
  session = {...pack, busy:false, waiting:false, review};
  drawQuestion();
}
function drawQuestion() {
  const s = session, q = s.question;
  view.querySelector(".sheet")?.remove();
  const sheet = el("article", undefined, "sheet");
  view.append(sheet);
  if (!q) {
    sheet.append(el("h2", s.total ? "这一轮练完了" : "当前条件下没有题目"));
    if (feedback) sheet.append(el("p",feedback,"status"));
    sheet.append(button(review ? "返回错题集" : "重新抽题", () => navigate(review ? "mistakes" : "practice")));
    return;
  }
  const meta = el("div",undefined,"meta");
  meta.append(el("span",q.kind + " · " + q.direction), el("span",(q.index+1) + " / " + s.total));
  sheet.append(meta,el("h2",q.cue,"cue"),el("p",q.prompt,"prompt"));
  const form = el("form"); form.id = "answerForm";
  const status = el("p",feedback || (q.options.length ? "点击选项提交" : "输入后按 Enter 提交"),"status");
  status.setAttribute("role","status");
  async function submit(value) {
    if (s !== session || s.busy || s.waiting || !value.trim()) return;
    s.busy = true;
    try {
      const result = await api("answer",{round:s.round,index:q.index,response:value});
      if (s !== session) return;
      metrics(result.stats);
      s.question = result.next;
      if (result.correct) {
        feedback = "上一题答对了 · " + result.answer; drawQuestion();
      } else {
        feedback = ""; s.waiting = true;
        form.querySelectorAll("input,button").forEach(n => n.disabled = true);
        status.textContent = "参考答案：" + result.answer + "　·　已加入错题集";
        status.classList.add("error");
        next.focus({preventScroll:true});
      }
    } finally {s.busy = false;}
  }
  if (q.options.length) {
    form.className = "choices";
    for (const choice of q.options) form.append(button(choice, () => submit(choice)));
  } else {
    const entry = input(); entry.id = "answer"; entry.className = "answer"; entry.placeholder = "输入答案";
    entry.setAttribute("aria-label","你的答案"); entry.autocomplete = "off"; entry.spellcheck = false;
    form.append(entry);
    form.onsubmit = guard(event => {event.preventDefault(); return submit(entry.value);});
  }
  const next = button("下一题", async () => {
    if (s.busy || s !== session) return;
    if (s.waiting) {advance(); return;}
    s.busy = true; next.disabled = true;
    try {
      const result = await api("skip",{round:s.round,index:q.index});
      if (s !== session) return;
      s.question = result.next; feedback = ""; drawQuestion();
    } finally {s.busy=false; next.disabled=false;}
  });
  const actions = el("div",undefined,"practice-actions");
  if (!q.options.length) {
    const send = button("提交答案",() => submit(form.querySelector("input").value),"primary");
    actions.append(send);
  }
  actions.append(next);
  sheet.append(form,status,actions);
  if (!matchMedia("(pointer: coarse)").matches) form.querySelector("input")?.focus({preventScroll:true});
}
function advance() {if (session?.waiting) {session.waiting = false; drawQuestion();}}
document.addEventListener("keydown", e => {
  if (e.key !== "Enter" || e.isComposing || $("dialog").open) return;
  if (e.repeat) {if (page === "practice") e.preventDefault(); return;}
  if (session?.waiting && view.contains(e.target)) {e.preventDefault(); advance();}
});
async function mistakes(rev) {
  const rows = await api("mistakes");
  if (rev !== revision) return;
  if (!rows.length) {view.append(blank("暂无待复习的错题。")); return;}
  function retry(target) {page = "practice"; review = target; feedback = ""; return render();}
  const bar = el("div",undefined,"bar");
  bar.append(button("重练全部",() => retry("all"),"primary"));
  view.append(bar,table(["词条","方向","上次作答","参考答案","累计答错","操作"], rows.map(r =>
    [r.german,state.directions[r.direction],r.response,r.direction === "de-en" ? r.english : (r.answer || r.german).split("|").join(" / "),
     r.errors,button("重练",() => retry([r.id,r.direction]))])));
}

function editCard(row = {}) {
  const fields = {}, nodes = [];
  for (const [key,title] of Object.entries({category:"类型",english:"英语释义",german:"德语词条",prompt:"题目要求",answer:"可接受答案（多个用 | 分隔）"})) {
    const node = key === "category" ? select(Object.entries(state.categories), row.category || "noun") :
      key === "prompt" ? el("textarea") : input();
    if (key !== "category") node.value = row[key] || "";
    fields[key] = node; nodes.push(field(title,node));
  }
  modal(row.id ? "编辑词条" : "新增词条",nodes,async () => {
    const card = Object.fromEntries(Object.entries(fields).map(([k,v]) => [k,v.value.trim()]));
    if (row.id) card.id = row.id;
    await api("save-card",{card}); await render();
  });
}
function fileButton(title, kind, handle) {
  const file = input("","file"); file.accept = "." + kind; file.hidden = true;
  file.onchange = guard(async () => {if (file.files[0]) await handle(file.files[0]); file.value = "";});
  const wrap = el("span"); wrap.append(file,button(title,() => file.click())); return wrap;
}
function upload(kind, file, sec = "") {
  const args = new URLSearchParams({kind, library:state.library, section:sec, name:file.name});
  return request("/upload?" + args, file, false);
}
async function previewCsv(file) {
  const rev = revision, plan = await upload("csv",file);
  if (rev !== revision) return;
  const summary = "新增 " + plan.inserts + " 条，更新 " + plan.updates + " 条，相同 " + plan.unchanged + " 条。";
  modal("预览 CSV 导入",[el("p",summary),el("p",plan.samples.map(r => r.english + " → " + r.german).join("\n"),"preview")],
    async () => {await api("import",{token:plan.token}); await render();},"确认导入");
}
async function library(rev) {
  const bar = el("div",undefined,"bar"), controls = el("div",undefined,"actions"), output = el("div");
  const search = input(cardTerm,"search"); search.placeholder = "搜索德语、英语或题干"; search.setAttribute("aria-label","搜索词条");
  const filter = select([["","全部类型"],...Object.entries(state.categories)],cardCategory,v => {cardCategory=v;offset=0;return load();});
  filter.setAttribute("aria-label","筛选题目类型");
  bar.append(search,filter);
  controls.append(button("新增词条",() => editCard(),"primary"));
  if (!state.cloud) controls.append(fileButton("导入 CSV","csv",previewCsv));
  if (state.library !== "default") controls.append(button("删除当前词库", () => {
    const name = $("libraries").selectedOptions[0].text;
    modal("删除词库",[el("p","将永久删除「" + name + "」及其答题记录和错题。")],async () => {
      applyState(await api("delete-library")); clearList(); await navigate("library");
    },"确认删除");
  },"danger push"));
  view.append(bar,controls,output);
  let sequence = 0, timer;
  async function load() {
    const seq = ++sequence;
    const pack = await api("cards",{term:cardTerm,category:cardCategory,offset});
    if (rev !== revision || seq !== sequence) return;
    offset = pack.offset; output.replaceChildren();
    if (pack.rows.length) {
      const english = pack.rows.some(r => r.english);
      const headings = ["类型",...(english ? ["英语释义"] : []),"德语词条","题目要求","参考答案","操作"];
      const rows = pack.rows.map(r => {
        const actions = el("div",undefined,"tools");
        actions.append(button("编辑",() => editCard(r)),button("删除",() => {
          modal("删除词条",[el("p","删除「" + r.german + "」这道题？")],async () => {await api("delete-card",{id:r.id});await load();},"确认删除");
        }));
        return [state.categories[r.category],...(english ? [r.english] : []),r.german,r.prompt,(r.answer || r.german).split("|").join(" / "),actions];
      });
      output.append(table(headings,rows));
    } else output.append(blank("没有匹配的词条。"));
    const foot = el("footer"), prev = button("上一页",() => {offset-=100;return load();}),
      next = button("下一页",() => {offset+=100;return load();});
    prev.disabled = offset === 0; next.disabled = offset+pack.rows.length >= pack.count;
    foot.append(el("span",pack.count ? (offset+1)+"–"+(offset+pack.rows.length)+" / "+pack.count : "0 条","muted"),prev,next);
    output.append(foot);
  }
  search.oninput = () => {cardTerm=search.value;offset=0;sequence++;clearTimeout(timer);timer=setTimeout(guard(load),160);};
  await load();
}
async function reference(rev) {
  section ||= state.sections[0];
  const tabs = el("div",undefined,"tabs");
  state.sections.forEach(s => tabs.append(button(s,() => {section=s;return render();},s===section ? "active" : "")));
  view.append(tabs);
  const data = await api("reference",{section});
  if (rev !== revision) return;
  const bar = el("div",undefined,"bar"), pdfs = el("div",undefined,"pdfs"), output = el("div");
  const search = input("","search"); search.placeholder = "在本表中查找";search.setAttribute("aria-label","检索速查表");
  bar.append(search);
  if (!state.cloud && (!state.shared || state.admin)) bar.append(fileButton("导入 PDF","pdf",async file => {
    await upload("pdf",file,section); if (rev === revision) await render();
  }));
  for (const [digest,name] of data.books) {
    const link = el("a",name); link.href="/pdf/"+digest; link.target="_blank";link.rel="noopener";
    pdfs.append(link);
    if (!state.shared || state.admin) pdfs.append(button("移除",() => modal("移除 PDF",[el("p","从当前栏目移除「"+name+"」？")],async () => {
      await api("delete-pdf",{section,digest});await render();
    },"确认移除"),"link"));
  }
  const [headings,rows] = data.table;
  function update() {
    const term=search.value.trim().toLocaleLowerCase();
    const found=rows.filter(r => r.join(" ").toLocaleLowerCase().includes(term));
    output.replaceChildren(found.length ? table(headings,found) : blank("未找到匹配项。"));
  }
  view.append(bar,pdfs,output); search.oninput=update;update();
}

document.querySelectorAll("[data-page]").forEach(b => b.onclick = guard(() => navigate(b.dataset.page)));
$("libraries").onchange = guard(async () => {
  try {applyState(await api("switch",{id:$("libraries").value}));}
  catch(error) {$("libraries").value=state.library;throw error;}
  clearList(); await navigate(page);
});
$("create").onclick = () => {
  const name=input();name.required=true;
  const mode=select([["empty","空词库"],["base","复制内置基础题库"]],"empty");
  modal("新建词库",[field("词库名称",name),field("初始内容",mode)],async () => {
    applyState(await api("create",{name:name.value,seed:mode.value==="base"}));clearList();await navigate("library");
  },"创建并切换");
};
$("theme").onclick = guard(async () => {
  const theme = state.theme==="dark" ? "light" : "dark";
  await api("theme",{theme}); state.theme=theme;applyTheme(theme);
});
$("nickname").onclick = () => {
  const name = input(state.nickname || "");
  name.placeholder = state.username;
  modal("修改昵称", [field("昵称（最多 24 个字符）",name), el("p","登录账号：" + state.username + "。留空时显示账号名。","muted")], async () => {
    const result = await api("nickname",{nickname:name.value});
    state.nickname = result.nickname;
    $("nickname").textContent = state.nickname || state.username;
  });
};
$("invite").onclick = () => studentPasswordDialog(false);
$("resetPassword").onclick = () => studentPasswordDialog(true);
function studentPasswordDialog(reset) {
  const name=input(); name.required=true;
  const fields=[field("登录账号名",name)];
  if (reset) fields.push(el("p","确认后，该学员的旧密码立即失效，已登录的设备需要重新登录。学习记录会保留。","muted"));
  modal(reset ? "重置学员密码" : "创建学员账号",fields,async () => {
    const user=await api(reset ? "reset-password" : "invite",{name:name.value});
    setTimeout(() => modal("请私下转交给学员",[el("p","账号："+user.name),el("p","一次性密码："+user.temporary)],async()=>{},"完成"),0);
  },reset ? "确认重置" : "创建");
}
$("quit").onclick = guard(async () => {
  if (state.shared) {await api("logout");location.replace("/login");return;}
  modal("退出应用",[el("p","结束本机 Web 服务并保存学习进度。")],async () => {
  await api("quit"); ++revision;session=null;document.body.replaceChildren(blank("词间已退出，可以关闭此标签页。"));
},"退出");
});
guard(async () => {applyState(await api("state"));await render();})();
setInterval(guard(async () => {
  if (!state || !document.getElementById("metrics") || document.hidden) return;
  const lib=state.library, stats=await api("stats");if (lib===state.library) metrics(stats);
}),60000);
