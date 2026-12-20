const $ = (id) => document.getElementById(id),
  token = location.hash.slice(1);
let state,
  profile,
  tab = 0,
  selected,
  imageURL,
  timer;
const names = ["发布工作台", "组合与账号", "AI 模型", "发布记录"],
  icons = ["◫", "◎", "✧", "◷"];
const labels = {
  draft: "待审核",
  scheduled: "已排期",
  reviewed: "已审核",
  running: "浏览器中",
  handoff: "待确认",
  unknown: "需核实",
  blocked: "已暂停",
  submitted: "已提交",
};
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (x) => "&#" + x.charCodeAt(0) + ";");
const btn = (op, title, idx = "", cls = "") =>
  '<button class="' +
  cls +
  '" data-op="' +
  op +
  '" data-i="' +
  esc(idx) +
  '">' +
  title +
  "</button>";
const opts = (items, current) =>
  items
    .map(
      (x) =>
        "<option " +
        (x === current ? "selected" : "") +
        ">" +
        esc(x) +
        "</option>",
    )
    .join("");
const status = (j) =>
  '<em class="' +
  (j.issues.length ? "warn" : j.state) +
  '">' +
  (j.issues.length ? "需调整" : labels[j.state]) +
  "</em>";
function notify(s) {
  clearTimeout(timer);
  $("toast").textContent = s;
  $("toast").hidden = false;
  timer = setTimeout(() => ($("toast").hidden = true), 6000);
}
async function api(op, q = {}) {
  const res = await fetch("/api", {
    method: "POST",
    headers: { "X-VPP": token },
    body: JSON.stringify({ op, ...q }),
  });
  if (res.status === 403) throw Error("请使用程序打开的窗口");
  if (!res.ok) throw Error((await res.json()).error);
  return op === "image" ? res.blob() : res.json();
}
const active = () => state.config.profiles.find((p) => p.id === profile);
const current = () => state.jobs.find((j) => j.id === selected);
async function load() {
  state = await api("state");
  if (!active()) profile = state.config.profiles[0]?.id;
  render();
}
function render() {
  const p = active(),
    cfg = state.config;
  $("nav").innerHTML = names
    .map((n, i) =>
      btn(
        "tab",
        "<span>" + icons[i] + "</span>" + n,
        i,
        i === tab ? "active" : "",
      ),
    )
    .join("");
  $("brands").innerHTML = cfg.profiles
    .map((b) =>
      btn(
        "brand",
        "<span>◇</span>" + esc(b.name),
        b.id,
        b === p ? "active" : "",
      ),
    )
    .join("");
  $("crumb").textContent =
    "VideoPostPilot　/　" + (p?.name || "AI视频发布助手");
  $("heading").textContent = names[tab];
  let v = $("view");
  if (tab === 2) {
    v.innerHTML =
      '<section><h3>审核方式</h3><label>模型来源</label><select id="mode">' +
      opts(["external", "local", "cloud"], cfg.mode) +
      '</select><p>external　由外部 AI 通过 CLI 或 MCP 审核。</p><p>local　使用 Ollama 或 LM Studio 的本机兼容接口。</p><p>cloud　使用 VPP_API_BASE 指定的云端模型。密钥从 VPP_API_KEY 读取。</p><label>API Base</label><input id="url" placeholder="http://localhost:11434/v1" value="' +
      esc(cfg.url) +
      '"><label>模型名称</label><input id="model" value="' +
      esc(cfg.model) +
      '">' +
      '<label class="vision"><input id="vision" type="checkbox" ' +
      (cfg.vision ? "checked" : "") +
      '>允许视觉模型识别不明确的标题和描述控件</label><p class="muted">每次允许将最多 6 张标签或空输入框的局部图交给选定的模型或外部助手。图片可能包含网页内容。需要支持图片输入的模型。</p>' +
      btn("model", "保存设置", "", "primary") +
      "</section>";
    return;
  }
  if (!p) {
    v.innerHTML =
      '<section class="empty"><h2>创建你的第一个发布组合</h2><p>将同一内容品牌下的多个平台账号放在一起，分别设置语言和文案限制。</p>' +
      btn("add", "＋ 新建组合", "", "primary") +
      "</section>";
    return;
  }
  if (tab === 1) {
    v.innerHTML =
      '<section><div class="line"><h3>' +
      esc(p.name) +
      "</h3>" +
      btn("target", "＋ 添加账号") +
      '</div><p class="muted">账号填写上传页可见的唯一账号名。标题与描述限制填 0 表示未知。保存后再登录，登录完成后关闭账号窗口。</p><div class="target muted"><span>??</span><span>??</span><span>??</span><span>????</span><span>????</span><span>??</span><span>??</span></div><div id="targets">' +
      p.targets.map(targetRow).join("") +
      "</div><hr>" +
      btn("saveTargets", "保存组合", "", "primary") +
      "</section>";
    return;
  }
  const all = state.jobs.filter((j) => j.profile === profile),
    list = all.filter((j) =>
      tab === 3 ? j.state === "submitted" : j.state !== "submitted",
    );
  const stats = [
    ["全部任务", all.length],
    ["待审核", all.filter((j) => j.state === "draft").length],
    ["AI 已审核", all.filter((j) => j.state === "reviewed").length],
    ["已提交", all.filter((j) => j.state === "submitted").length],
  ];

  v.innerHTML =
    '<div class="stats">' +
    stats
      .map(
        ([s, n]) =>
          '<div class="card">' +
          s +
          "<b>" +
          String(n).padStart(2, "0") +
          "</b></div>",
      )
      .join("") +
    "</div>";
  if (!list.length) {
    v.innerHTML +=
      '<section class="empty"><h3>' +
      (tab === 3
        ? "还没有提交记录"
        : p.targets.length
          ? "导入视频或整个作品文件夹"
          : "先绑定平台账号") +
      "</h3><p>本地保存 · 各组合独立管理</p>" +
      btn(
        p.targets.length ? "import" : "tab",
        p.targets.length ? "导入作品" : "管理账号",
        1,
        "primary",
      ) +
      "</section>";
    return;
  }
  if (!list.some((j) => j.id === selected)) selected = list[0].id;
  const j = current(),
    t = j.target,
    editable = ["draft", "reviewed", "blocked"].includes(j.state);
  v.innerHTML +=
    '<div class="layout"><section class="queue"><div class="line"><h3>' +
    (tab === 3 ? "发布记录" : "发布队列") +
    "</h3><small>" +
    list.length +
    " 个目标</small></div><hr>" +
    list
      .map((x) =>
        btn(
          "select",
          '<span class="avatar s' +
            Object.keys(state.sites).indexOf(x.target.site) +
            '">' +
            esc(x.target.site[0]) +
            "</span><div>" +
            esc(x.target.site) +
            "<small>" +
            esc(x.target.account) +
            "</small></div>" +
            status(x),
          x.id,
          x.id === selected ? "active" : "",
        ),
      )
      .join("") +
    '</section><article><div class="line"><h3>' +
    esc(t.site) +
    '　<span class="muted">' +
    esc(t.account) +
    "</span></h3>" +
    status(j) +
    '</div><div class="media"><img id="preview" alt="视频首帧"><div><b>' +
    esc(j.video.split(/[\\/]/).pop()) +
    '</b><p class="muted">' +
    (t.lang === "zh" ? "中文" : "英文") +
    "　·　视频首帧</p>" +
    btn("folder", "定位封面文件 ↗") +
    '</div></div><label class="line">发布标题<small id="tc"></small></label><input id="title" value="' +
    esc(j.title) +
    '"><label class="line">视频描述<small id="bc"></small></label><textarea id="body">' +
    esc(j.body) +
    '</textarea><div id="notes"></div><div class="row actions">' +
    (editable
      ? btn("edit", "保存草稿") +
        btn("review", "✧　AI 审核") +
        (j.state === "reviewed"
          ? btn("plan", "定时发布") +
            btn("launch", "打开并上传 ↗", "", "primary")
          : "")
      : j.state === "scheduled"
        ? btn("cancel", "取消排期")
        : ["unknown", "handoff"].includes(j.state)
          ? btn("draft", "确认未提交，重置") +
            btn("submitted", "确认已提交", "", "primary")
          : btn("refresh", "刷新状态")) +
    "</div></article></div>";
  const count = () => {
    for (const [k, el, max] of [
      ["title", "tc", t.titleMax],
      ["body", "bc", t.descMax],
    ]) {
      $(el).textContent =
        Array.from($(k).value).length + (max ? " / " + max : " 字符");
      $(el).className =
        max && Array.from($(k).value).length > max ? "warn" : "";
    }
  };
  for (const k of ["title", "body"]) {
    $(k).disabled = !editable;
    $(k).oninput = count;
  }
  count();
  let note =
    j.issues.join(" · ") ||
    j.note ||
    "保存文案后进行 AI 审核。首帧和可见性需在网页上核对。";
  $("notes").innerHTML =
    '<div class="hint ' +
    (j.issues.length ? "warn" : "ok") +
    '">' +
    esc(note) +
    "</div>" +
    (j.steps?.length
      ? "<details><summary>浏览器执行记录</summary><ol>" +
        j.steps.map((s) => "<li>" + esc(s) + "</li>").join("") +
        "</ol></details>"
      : "");
  api("image", { id: j.id })
    .then((blob) => {
      if (selected === j.id && $("preview")) {
        URL.revokeObjectURL(imageURL);
        imageURL = URL.createObjectURL(blob);
        $("preview").src = imageURL;
      }
    })
    .catch((e) => notify(e.message));
}
function targetRow(t, i) {
  return (
    '<div class="target"><select aria-label="平台">' +
    opts(Object.keys(state.sites), t.site) +
    '</select><input placeholder="账号名" value="' +
    esc(t.account) +
    '"><select>' +
    opts(["zh", "en"], t.lang) +
    '</select><input type="number" min="0" placeholder="标题" title="标题上限" value="' +
    (t.titleMax || 0) +
    '"><input type="number" min="0" title="描述上限" value="' +
    (t.descMax || 0) +
    '">' +
    btn("login", "登录", i) +
    btn("remove", "移除") +
    "</div>"
  );
}
function dialog(html) {
  $("modal").innerHTML =
    html + "<hr>" + btn("close", "取消") + '　<span id="error"></span>';
  $("modal").showModal();
}
async function configure(profiles) {
  await api("config", { config: { ...state.config, profiles } });
  await load();
  notify("已保存");
}
async function act(op, i, b) {
  const cfg = state.config,
    p = active(),
    j = current(),
    ref = j ? { id: j.id, rev: j.rev } : {};
  switch (op) {
    case "close":
      return $("modal").close();
    case "refresh":
      return load();
    case "tab":
      tab = Number(i);
      return render();
    case "select":
      selected = i;
      return render();
    case "brand":
      profile = i;
      tab = 0;
      return render();
    case "add":
      return dialog(
        '<h3>新建发布组合</h3><input id="name" placeholder="例如 IT 科技视频">' +
          btn("create", "创建组合", "", "primary"),
      );
    case "create": {
      let name = $("name").value.trim();
      if (!name || cfg.profiles.some((p) => p.name === name))
        throw Error("请填写唯一名称");
      profile = crypto.randomUUID();
      tab = 1;
      await configure([...cfg.profiles, { name, id: profile, targets: [] }]);
      $("modal").close();
      return;
    }
    case "target":
      return $("targets").insertAdjacentHTML("beforeend", targetRow({}, -1));
    case "remove":
      return b.parentNode.remove();
    case "login": {
      const t = p.targets[i];
      if (
        !t ||
        b.parentNode.children[1].value !== t.account ||
        b.parentNode.children[0].value !== t.site
      )
        throw Error("请先保存组合");
      await api("login", { target: t });
      return notify("正在打开独立登录窗口");
    }
    case "saveTargets": {
      const targets = Array.from($("targets").children, (r) => {
        let [s, a, l, x, y] = r.children;
        return {
          site: s.value,
          account: a.value.trim(),
          lang: l.value,
          titleMax: +x.value,
          descMax: +y.value,
        };
      });
      return configure(
        cfg.profiles.map((x) => (x === p ? { ...p, targets } : x)),
      );
    }
    case "rehearse": {
      dialog(
        '<h3>离线发布演练</h3><p>在隔离的浏览器中测试引导弹窗、控件变化、表单重绘和回执。使用模拟模型，不访问视频平台。</p><div id="report">正在检查…</div>',
      );
      const result = await api("rehearse");
      if ($("report"))
        $("report").innerHTML =
          "<ol>" +
          result.steps.map((s) => "<li>" + esc(s) + "</li>").join("") +
          "</ol><strong>演练通过 · 模拟提交 1 次</strong>";
      return;
    }
    case "model":
      if (
        $("vision").checked &&
        (!cfg.vision ||
          cfg.url !== $("url").value ||
          cfg.mode !== $("mode").value ||
          cfg.model !== $("model").value) &&
        !confirm("允许当前选择的模型或外部 AI 接收发布页的控件局部截图？")
      )
        return;
      await api("config", {
        config: {
          ...cfg,
          url: $("url").value,
          model: $("model").value,
          mode: $("mode").value,
          vision: $("vision").checked,
        },
      });
      await load();
      return notify("模型设置已保存");
    case "import":
      if (!p?.targets.length) {
        tab = 1;
        render();
        return notify("请先创建组合并保存账号");
      }
      return dialog(
        "<h3>导入到 " +
          esc(p.name) +
          "</h3><p>选择本机视频或作品目录，原文件保留在原处。</p>" +
          btn("pick", "选择文件夹", "dir") +
          " " +
          btn("pick", "选择视频", "file") +
          '<input id="path" placeholder="或粘贴本机完整路径"><div id="choices"></div>' +
          btn("scan", "识别成片", "", "primary"),
      );
    case "pick":
      $("path").value = await api("pick", { kind: i });
      return;
    case "scan": {
      if (!$("path").value.trim()) throw Error("请选择路径");
      let groups = await api("discover", { path: $("path").value });
      $("choices").innerHTML =
        Object.entries(groups)
          .map(
            ([lang, files]) =>
              "<label>" +
              lang +
              "</label>" +
              (files.length
                ? '<select id="' +
                  lang +
                  '">' +
                  opts(files.length > 1 ? ["", ...files] : files, "") +
                  "</select>"
                : "未找到，跳过对应账号"),
          )
          .join("") +
        "<p>" +
        btn("prepare", "生成草稿", "", "primary") +
        "</p>";
      return;
    }
    case "prepare": {
      const rows = await api("prepare", {
        profile,
        path: $("path").value,
        choices: { zh: $("zh")?.value, en: $("en")?.value },
      });
      selected = rows[0].id;
      tab = 0;
      $("modal").close();
      return load();
    }
    case "edit":
      await api("edit", {
        ...ref,
        title: $("title").value,
        body: $("body").value,
      });
      return load();
    case "plan":
      if ($("title").value !== j.title || $("body").value !== j.body)
        throw Error("请先保存修改并重新审核");
      return dialog(
        "<h3>定时自动发布</h3><p>" +
          esc(j.target.site) +
          " · " +
          esc(j.target.account) +
          '</p><p>本地时间。需要本机已配置发布规则，保持电脑唤醒并运行工作台或 vpp worker。超时 15 分钟暂停。</p><input id="when" type="datetime-local">' +
          btn("schedule", "授权到时上传并提交", "", "primary"),
      );
    case "schedule":
      await api("schedule", {
        ...ref,
        when: new Date($("when").value).toISOString(),
      });
      $("modal").close();
      return load();
    case "cancel":
      await api("cancel", ref);
      return load();
    case "review":
    case "launch":
      if ($("title").value !== j.title || $("body").value !== j.body)
        throw Error("请先保存修改");
      if (
        op === "launch" &&
        !confirm(
          "将向 " +
            j.target.site +
            " 的 " +
            j.target.account +
            " 上传视频。确认已核对账号、文件和文案？",
        )
      )
        return;
      if (op === "review" && cfg.mode === "external")
        return dialog(
          "<h3>外部 AI 审核</h3><p>将以下任务交给已连接的 AI 助手。完成后刷新工作台。</p><code>vpp brief " +
            j.id +
            "</code><p>使用 MCP review_draft 或 vpp review " +
            j.id +
            " --rev " +
            j.rev +
            " --external 写回。</p>",
        );
      await api(op, ref);
      return load();
    case "draft":
    case "submitted":
      if (confirm("已在平台核对本条作品的提交状态？")) {
        await api(op, ref);
        return load();
      }
      return;
    case "folder":
      return api(op, ref);
  }
}
document.addEventListener("click", async (ev) => {
  const b = ev.target.closest("button");
  if (!b) return;
  b.disabled = true;
  try {
    await act(b.dataset.op, b.dataset.i, b);
  } catch (e) {
    if ($("modal").open) $("error").textContent = e.message;
    else notify(e.message);
  } finally {
    b.disabled = false;
  }
});
load().catch((e) => notify(e.message));
