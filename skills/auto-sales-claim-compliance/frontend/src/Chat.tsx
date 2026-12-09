import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  FileText,
  Menu,
  Plus,
  Paperclip,
  Settings2,
  ShieldCheck,
  X,
} from "lucide-react";
import { Report, type Result } from "./Report";

const services = [
  "宣传材料合规审核",
  "产品事实与证据核验",
  "汽车宣传法律问题咨询",
];
const guides = [
  "请发来宣传原文或文件，并告诉我希望审核的重点。",
  "请提供宣传材料及对应的产品资料，说明希望核验的主张。",
  "可以直接输入汽车宣传相关的法律问题。",
];
type Role = "material" | "product_fact_files" | "evidence_files";
type Upload = { file: File; role: Role };
type Case = {
  id?: string;
  token?: string;
  reportId?: string;
  file?: File;
  text: string;
  extras: Upload[];
};
type Message = {
  label: string;
  text: string;
  result?: Result;
  original?: string;
  answer?: Answer;
};
const emptyCase = (): Case => ({ text: "", extras: [] });
type HistoryItem = { role: "user" | "assistant"; content: string };
type SavedConversation = {
  id: string;
  title: string;
  messages: Message[];
  active: Case;
  history: HistoryItem[];
  service: number;
  model: string;
  configuration: string;
  awaitingMaterial: boolean;
};
type Answer = {
  observations: string[];
  analysis: string;
  question: string;
  legal_boundary: string;
  report_id: string | null;
  sources: { id: string; title: string; provision: string; url: string }[];
};
type Turn = {
  case_id: string | null;
  type: string;
  reply: string;
  model_status: string;
  diagnostic?: string;
  review?: Result;
  answer?: Answer;
  report_token?: string;
  report_card?: { report_id: string; supersedes_report_id: string | null };
};
const hints = ["review", "verify", "consultation"];
const inline =
  /^(?:(?:请|麻烦)\s*)?(?:帮我\s*)?(?:审核|审查|核验|复核)(?:以下|这段|这份)?(?:汽车)?(?:广告|宣传文案|文案|材料)?\s*[：:]\s*(\S[\s\S]*)$/;
const waitingCopy = [
  "正在核对驾驶辅助的表述边界",
  "正在匹配原文与法条",
  "正在比对续航和适用工况",
  "法务雷达正在扫描夸张措辞",
];

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [saved, setSaved] = useState<SavedConversation[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [service, setService] = useState(-1);
  const [awaitingMaterial, setAwaitingMaterial] = useState(false);
  const [chatAvailable, setChatAvailable] = useState(false);
  const [caseConsent, setCaseConsent] = useState(false);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [historyTrimmed, setHistoryTrimmed] = useState(false);
  const sequence = useRef(0);
  const sending = useRef(false);
  const [showServices, setShowServices] = useState(true);
  const [draft, setDraft] = useState("");
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [role, setRole] = useState<Role>("material");
  const [active, setActive] = useState<Case>(emptyCase);
  const [current, setCurrent] = useState("");
  const [opened, setOpened] = useState<Message>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [model, setModel] = useState("");
  const [configuration, setConfiguration] = useState("");
  const [cloud, setCloud] = useState(false);
  const [consent, setConsent] = useState(false);
  const [waitingIndex, setWaitingIndex] = useState(0);
  const panel = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLTextAreaElement>(null),
    picker = useRef<HTMLInputElement>(null),
    end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    fetch("/api/chat/settings")
      .then((r) => r.json())
      .then((s) => {
        setCloud(s.cloud_review_available === true);
        setChatAvailable(s.legal_chat_configured === true);
      })
      .catch(() => {});
  }, []);
  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(() => setWaitingIndex((value) => (value + 1) % waitingCopy.length), 2600);
    return () => window.clearInterval(timer);
  }, [busy]);
  useEffect(() => {
    if (opened) panel.current?.showModal();
  }, [opened]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [messages, busy, showServices]);
  function append(label: string, text: string) {
    setMessages((prev) => [...prev, { label, text }]);
  }
  function selectService(index: number) {
    if (sending.current) return;
    setService(index);
    setShowServices(false);
    setMessages((prev) => [
      ...prev.filter((item) => item.label !== "AutoClaim · 服务指引"),
      { label: "AutoClaim · 服务指引", text: guides[index] },
    ]);
    requestAnimationFrame(() => input.current?.focus());
    setSidebarOpen(false);
  }
  function attach(files: FileList | null) {
    if (!files) return;
    const batch = Array.from(files);
    const main = role === "material";
    const pattern = main
      ? /\.(txt|md|pdf|png|jpe?g|webp)$/i
      : /\.(txt|csv|json|pdf|md)$/i;
    if (
      batch.some(
        (f) =>
          !f.size ||
          !pattern.test(f.name) ||
          f.size > (main ? 12 : 4) * 1024 ** 2,
      )
    ) {
      setError("文件类型或大小不符合要求，请重新选择。");
      return;
    }
    if (main && batch.length !== 1) {
      setError("每次请选择一份宣传主材料。");
      return;
    }
    setError("");
    setConsent(false);
    setUploads((prev) => [
      ...(main ? prev.filter((u) => u.role !== "material") : prev),
      ...batch.map((file) => ({ file, role })),
    ]);
  }
  function currentSnapshot(): SavedConversation {
    return {
      id: active.id || crypto.randomUUID(),
      title: messages.find((item) => item.label === "你")?.text.split("\n")[0]?.slice(0, 32) || "未命名审核",
      messages, active, history, service, model, configuration, awaitingMaterial,
    };
  }

  function saveCurrent() {
    if (!active.id && !messages.some((item) => item.label === "你")) return;
    const snapshot = currentSnapshot();
    setSaved((items) => [
      snapshot, ...items.filter((item) => item.id !== snapshot.id),
    ].slice(0, 12));
  }

  function newCase() {
    saveCurrent();
    sequence.current++;
    setMessages([]);
    setActive(emptyCase());
    setCurrent("");
    setHistory([]);
    setHistoryTrimmed(false);
    setUploads([]);
    setOpened(undefined);
    setDraft("");
    setError("");
    setAwaitingMaterial(false);
    setCaseConsent(false);
    setConsent(false);
    setService(-1);
    setShowServices(true);
    setModel("");
    setConfiguration("");
    input.current?.focus();
    setSidebarOpen(false);
  }

  function restoreConversation(item: SavedConversation) {
    // Never reuse a pending request or model authorization from another case.
    saveCurrent();
    sequence.current++;
    setOpened(undefined);
    setMessages(item.messages);
    setActive(item.active);
    setHistory(item.history);
    setHistoryTrimmed(false);
    setAwaitingMaterial(item.awaitingMaterial);
    setModel(item.model);
    setConfiguration(item.configuration);
    setDraft("");
    setUploads([]);
    setError("");
    setCaseConsent(false);
    setConsent(false);
    setCurrent(item.active.reportId || "");
    setService(item.service);
    setShowServices(item.service < 0);
    setSidebarOpen(false);
  }

  async function send() {
    if (sending.current || (!draft.trim() && !uploads.length)) return;
    const prompt = draft.trim();
    const main = uploads.find((u) => u.role === "material");
    const extras = uploads.filter((u) => u.role !== "material");
    const pasted = prompt.match(inline)?.[1];
    const continuation =
      awaitingMaterial &&
      !main &&
      !pasted &&
      !!prompt &&
      !/[？?]|为什么|如何|依据|^(?:请|帮我|审核|核验)/.test(prompt);
    const supplied = pasted || (continuation ? prompt : "");
    if (main && supplied) {
      setError("请在正文和文件中选择一份广告主材料。");
      return;
    }
    const replacing = !!(main || supplied);
    const existingMaterial = !!(active.file || active.text);
    const next: Case = replacing
      ? {
          id: existingMaterial
            ? crypto.randomUUID()
            : (active.id ?? crypto.randomUUID()),
          file: main?.file,
          text: supplied,
          extras: existingMaterial ? extras : [...active.extras, ...extras],
        }
      : { ...active, extras: [...active.extras, ...extras] };
    if (!next.id && next.extras.length) next.id = crypto.randomUUID();
    if (next.extras.length > 6) {
      setError("产品资料与证明材料合计最多六份。");
      return;
    }
    const command = pasted
      ? prompt.slice(0, prompt.length - pasted.length).replace(/[：:\s]+$/, "")
      : continuation
        ? "请审核"
        : prompt;
    if ([...command].length > 4000) {
      setError("问题最多 4,000 字。粘贴长广告时请以“请审核：”开头。");
      return;
    }
    const contextGranted = chatAvailable && caseConsent && !!next.token;
    const prior = replacing || (next.id && !contextGranted) ? [] : history;
    const metadata = {
      message: command,
      history: chatAvailable ? prior : [],
      service_hint: hints[service],
      case_id: next.id,
      report_token: next.token,
      consent: { chat: chatAvailable, case_context: contextGranted },
    };
    const body = new FormData();
    body.set("chat", JSON.stringify(metadata));
    body.set(
      "settings",
      JSON.stringify({
        product_model: model,
        product_configuration: configuration,
        semantic: consent,
        ocr: consent && !!next.file && !/\.(txt|md)$/i.test(next.file.name),
        consent,
      }),
    );
    if (next.file) body.set("material", next.file);
    else if (next.text) body.set("text", next.text);
    next.extras.forEach(({ role, file }) => body.append(role, file));
    const turn = ++sequence.current;
    sending.current = true;
    setBusy(true);
      setWaitingIndex(0);
    setError("");
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "X-AutoClaim-Chat": "1" },
        body,
        signal: AbortSignal.timeout(150000),
      });
      const data: Turn & { error?: { message: string } } =
        await response.json();
      if (!response.ok)
        throw Error(data.error?.message || "对话请求失败，请重试。");
      if (turn !== sequence.current) return;
      if (data.case_id !== (next.id ?? null))
        throw Error("服务返回了其他案件的结果，请重试。");
      const result = data.review;
      if (
        data.type === "review" &&
        (!result ||
          !data.report_token ||
          data.report_card?.report_id !== result.report.report_id ||
          data.report_card?.supersedes_report_id !== (next.reportId ?? null) ||
          result.report.report_id === next.reportId)
      ) {
        throw Error("报告版本校验失败，请重试。");
      }
      if (data.answer?.report_id && data.answer.report_id !== next.reportId)
        throw Error("回答关联的报告已变化，请重试。");
      const original =
        next.file && /\.(txt|md)$/i.test(next.file.name)
          ? await next.file.text()
          : next.text;
      if (turn !== sequence.current) return;
      setDraft("");
      setUploads([]);
      setAwaitingMaterial(
        data.type === "clarification" && /请提交当前广告/.test(data.reply),
      );
      if (replacing || next.id !== active.id) {
        setCurrent("");
        setHistory([]);
        setHistoryTrimmed(false);
      }
      if (result) {
        setHistory([]);
        setHistoryTrimmed(false);
        next.token = data.report_token;
        next.reportId = result.report.report_id;
        setCurrent(result.report.report_id);
      }
      setActive(next);
      append(
        "你",
        [prompt, ...uploads.map((u) => u.file.name)].filter(Boolean).join("\n"),
      );
      const label = result
        ? "专业审核 · 审核 Skill"
        : data.answer
          ? "法律咨询 · 云端模型"
          : data.type === "unavailable"
            ? "服务状态"
            : "流程提示";
      setMessages((prev) => [
        ...prev,
        {
          label,
          text: data.reply + (data.type === "unavailable" && data.diagnostic
            ? "\n诊断：" + ({
                incomplete_output: "模型回复未完成",
                answer_content_guard: "法规引用或回答安全校验未通过",
                answer_validation: "模型回答字段不符合要求",
                analysis_too_long: "法律分析超出长度限制",
                question_too_long: "追问内容超出长度限制",
                observation_too_long: "事实观察内容超出长度限制",
                empty_answer: "模型未给出有效法律分析",
                too_many_sources: "引用的法源数量超出目录范围",
                response_structure: "模型返回格式不符合要求",
              }[data.diagnostic] ?? "模型输出需要进一步校验")
            : ""),
          result,
          original,
          answer: data.answer,
        },
      ]);
      // Keep only answered turns with the same authorization scope and report version.
      if (
        data.answer &&
        chatAvailable &&
        (!next.id || (contextGranted && data.answer.report_id))
      ) {
        const pair: HistoryItem[] = [
          { role: "user", content: prompt },
          { role: "assistant", content: data.answer.analysis },
        ];
        let trimmed = false;
        const bounded = [...prior, ...pair].map((item) => {
          const chars = [...item.content];
          if (chars.length <= 2000) return item;
          trimmed = true;
          return { ...item, content: chars.slice(0, 2000).join("") };
        });
        while (
          bounded.length > 12 ||
          bounded.reduce((n, item) => n + [...item.content].length, 0) > 12000
        ) {
          bounded.splice(0, 2);
          trimmed = true;
        }
        setHistory(bounded);
        if (trimmed) setHistoryTrimmed(true);
      }
    } catch (e) {
      if (turn === sequence.current)
        setError(
          e instanceof Error && !(e instanceof SyntaxError)
            ? e.message
            : "对话服务暂不可用，请重试。",
        );
    } finally {
      sending.current = false;
      setBusy(false);
      setConsent(false);
      setCaseConsent(false);
    }
  }
  return (
    <>
      <header className="topbar">
        <div className="top-inner">
          <button className="mobile-menu" type="button" aria-label="打开工作台" onClick={() => setSidebarOpen(true)}><Menu size={22}/></button>
          <a href="#workspace" className="brand">
            <span className="logo">
              <ShieldCheck size={24} />
            </span>
            AutoClaim <strong>Review</strong>
          </a>
          <button type="button" className="top-service" onClick={() => setShowServices(true)}>切换服务</button>
        </div>
      </header>
      <main id="workspace" className="chat-shell">
        <aside className={"workspace-sidebar" + (sidebarOpen ? " is-open" : "")} aria-label="工作台导航">
          <div className="sidebar-head"><strong>工作台</strong><button type="button" aria-label="关闭工作台" onClick={() => setSidebarOpen(false)}><X size={18}/></button></div>
          <button type="button" className="new-chat" onClick={newCase}><Plus size={18}/>新对话</button>
          <div className="sidebar-section"><span>服务</span>{services.map((name, index) => <button key={name} type="button" className={service === index ? "selected" : ""} onClick={() => selectService(index)}>{name}</button>)}</div>
          <div className="sidebar-section history-list"><span>近期会话</span>{saved.length ? saved.map((item) => <button key={item.id} type="button" onClick={() => restoreConversation(item)}>{item.title}</button>) : <small>本次浏览器会话内显示</small>}</div>
          <details className="sidebar-settings"><summary><Settings2 size={16}/>设置</summary><p>车型与配置只在需要时填写，材料和会话不会自动共享。</p></details>
        </aside>
        {sidebarOpen && <button className="sidebar-scrim" aria-label="关闭导航" onClick={() => setSidebarOpen(false)}/>}
        <div className="chat-scroll">
          <div className="chat-column">
            {messages.map((m, i) => (
              <article
                key={i}
                className={"turn " + (m.label === "你" ? "mine" : "")}
              >
                <small>{m.label}</small>
                <p>{m.answer ? m.answer.analysis : m.text}</p>
                {m.answer && (
                  <>
                    {m.answer.question && <p className="chat-followup">{m.answer.question}</p>}
                    {m.answer.sources.length > 0 && (
                      <details className="chat-sources">
                        <summary>查看法规依据（{m.answer.sources.length}）</summary>
                        <ul>
                          {m.answer.sources.map((law) => (
                            <li key={law.id}>
                              <a href={law.url} target="_blank" rel="noreferrer">
                                {law.title} · {law.provision}
                              </a>
                            </li>
                          ))}
                        </ul>
                        <p>{m.answer.legal_boundary}</p>
                      </details>
                    )}
                  </>
                )}
                {m.result && (
                  <button className="report-card" onClick={() => setOpened(m)}>
                    <FileText />
                    <span>
                      <strong>宣传合规审核报告</strong>
                      <small>{m.result.report.report_id === current ? "查看审核意见" : "查看历史意见"}</small>
                    </span>
                    <ArrowUpRight />
                  </button>
                )}
              </article>
            ))}
            {showServices && (
              <section className="service-message" aria-label="选择服务">
                <h1>你想处理什么？</h1>
                <div className="service-options">
                  {services.map((name, index) => (
                    <button
                      type="button"
                      key={name}
                      onClick={() => selectService(index)}
                      disabled={busy}
                    >
                      <span>{name}</span>
                      <ArrowUpRight size={18} aria-hidden="true" />
                    </button>
                  ))}
                </div>
              </section>
            )}
            {busy && <p role="status" className="waiting-copy">{waitingCopy[waitingIndex]}…</p>}
            <div ref={end} />
          </div>
        </div>
        <fieldset
          className="composer"
          disabled={busy}
          onDrop={(e) => {
            e.preventDefault();
            if (!busy) attach(e.dataTransfer.files);
          }}
          onDragOver={(e) => e.preventDefault()}
        >
          {error && <p role="alert">{error}</p>}
          {uploads.length > 0 && <div className="attachment-cards" aria-label="已添加材料">{uploads.map((u, i) => <div className="attachment-card" key={i}><FileText size={16}/><span><strong>{u.file.name}</strong><small>{u.role === "material" ? "宣传主材料" : u.role === "product_fact_files" ? "产品资料" : "证明材料"}</small></span><button type="button" aria-label={`删除 ${u.file.name}`} onClick={() => setUploads((prev) => prev.filter((_, j) => j !== i))}><X size={15}/></button></div>)}</div>}
          <textarea
            ref={input}
            aria-label="对话输入"
            value={draft}
            maxLength={50000}
            placeholder="输入问题或审核要求…"
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                void send();
              }
            }}
          />
          <div className="composer-consents">
            {active.token && chatAvailable && /报告|依据|为什么|哪条|主张|结论/.test(draft) && (
              <label className="context-consent">
                <input
                  type="checkbox"
                  checked={caseConsent}
                  onChange={(e) => setCaseConsent(e.target.checked)}
                />
                使用当前报告回答
              </label>
            )}
            {cloud && uploads.some((item) => item.role === "material" && !/\.(txt|md)$/i.test(item.file.name)) && (
              <label className="cloud-review-consent">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                />
                允许云端识别本次材料
              </label>
            )}
          </div>
          {active.id && <button type="button" className="start-case" onClick={newCase}>开启新案件或独立咨询</button>}
          <div className="composer-tools">
            <button type="button" className="upload-main" onClick={() => { setRole("material"); picker.current?.click(); }}><Paperclip size={18}/>上传宣传材料</button>
            <button type="button" className="upload-secondary" onClick={() => { setRole("product_fact_files"); picker.current?.click(); }}>添加产品资料</button>
            <button type="button" className="upload-secondary" onClick={() => { setRole("evidence_files"); picker.current?.click(); }}>添加证明材料</button>
            <input
              hidden
              ref={picker}
              aria-label="上传文件"
              type="file"
              multiple={role !== "material"}
              onChange={(e) => {
                attach(e.target.files);
                e.target.value = "";
              }}
            />
            <details>
              <summary><Settings2 size={16}/>高级设置</summary>
              <div>
                {historyTrimmed && <p>较早的对话已自动精简</p>}
                <p>法律咨询将本轮问题及相关历史发送至百炼；当前报告和附件仅在你另行授权时传输。</p>
                <label>
                  车型
                  <input
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                  />
                </label>
                <label>
                  配置
                  <input
                    value={configuration}
                    onChange={(e) => setConfiguration(e.target.value)}
                  />
                </label>
              </div>
            </details>
            <button
              className="send"
              aria-label="发送"
              disabled={!draft.trim() && !uploads.length}
              onClick={send}
            >
              <ArrowUp />
            </button>
          </div>
        </fieldset>
      </main>
      <dialog
        ref={panel}
        className="report-panel"
        aria-label="审核报告"
        onClose={() => setOpened(undefined)}
      >
        <button className="back" onClick={() => panel.current?.close()}>
          返回对话 <X size={17} />
        </button>
        {opened?.result && (
          <Report
            key={opened.result.report.report_id}
            result={opened.result}
            sourceText={opened.original || ""}
            current={opened.result.report.report_id === current}
          />
        )}
      </dialog>
    </>
  );
}
