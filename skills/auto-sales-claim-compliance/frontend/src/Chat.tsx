import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  FileText,
  Menu,
  Plus,
  Paperclip,
  ChevronDown,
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
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [historyTrimmed, setHistoryTrimmed] = useState(false);
  const sequence = useRef(0);
  const sending = useRef(false);
  const [draft, setDraft] = useState("");
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [active, setActive] = useState<Case>(emptyCase);
  const [current, setCurrent] = useState("");
  const [opened, setOpened] = useState<Message>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [cloud, setCloud] = useState(false);
  const [dragging, setDragging] = useState(false);
  const dragDepth = useRef(0);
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
  }, [messages, busy]);
  function append(label: string, text: string) {
    setMessages((prev) => [...prev, { label, text }]);
  }
  function selectService(index: number) {
    if (sending.current) return;
    setService(index);
    setSidebarOpen(false);
    requestAnimationFrame(() => input.current?.focus());
  }

  // The first file is the advertising material; later files are compared
  // against the same case. Users never have to classify evidence manually.
  function attach(files: FileList | null) {
    if (!files?.length) return;
    const batch = Array.from(files);
    const accepted = /\.(?:txt|md|csv|json|pdf|png|jpe?g|webp)$/i;
    if (batch.some((file) => !file.size || !accepted.test(file.name) || file.size > 12 * 1024 ** 2)) {
      setError("仅支持 TXT、PDF、图片等常见材料，每份文件不超过 12 MB。");
      return;
    }
    setError("");
    setUploads((previous) => {
      const alreadyMain = !!(active.file || active.text || previous.some((x) => x.role === "material"));
      const primary = alreadyMain ? -1 : Math.max(0, batch.findIndex((file) =>
        /宣传|海报|广告|上市|销售话术|文案/.test(file.name)));
      const additions: Upload[] = batch.map((file, index) => ({
        file,
        role: index === primary ? "material" : (
          /产品|参数|配置|功能|技术|规格|手册|说明书/i.test(file.name)
            ? "product_fact_files" : "evidence_files"),
      }));
      const combined = [...previous, ...additions].filter((entry, index, list) =>
        list.findIndex((other) => other.file.name === entry.file.name
          && other.file.size === entry.file.size) === index);
      if (combined.filter((entry) => entry.role !== "material").length
          + active.extras.length > 6) {
        setError("本次最多添加 6 份参考资料。");
        return previous;
      }
      return combined;
    });
  }

  function handleDrop(event: React.DragEvent<HTMLFieldSetElement>) {
    event.preventDefault();
    dragDepth.current = 0;
    setDragging(false);
    if (!busy) attach(event.dataTransfer.files);
  }
  function currentSnapshot(): SavedConversation {
    return {
      id: active.id || crypto.randomUUID(),
      title: messages.find((item) => item.label === "你")?.text.split("\n")[0]?.slice(0, 32) || "未命名审核",
      messages, active, history, service, awaitingMaterial,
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
    setService(-1);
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
    setDraft("");
    setUploads([]);
    setError("");
    setCurrent(item.active.reportId || "");
    setService(item.service);
    setSidebarOpen(false);
  }

  async function send() {
    if (sending.current || (!draft.trim() && !uploads.length)) return;
    const prompt = draft.trim();
    const freshReview = /^(?:请|帮我|麻烦)?(?:开始|开启|新建)(?:一个|一次)?新(?:的)?(?:广告|宣传|材料)(?:合规)?审核[。！!\s]*$/.test(prompt);
    if (freshReview && !uploads.length) {
      newCase();
      append("你", prompt);
      append("流程提示", "请提交新广告的原文或文件。");
      setAwaitingMaterial(true);
      return;
    }
    const main = uploads.find((u) => u.role === "material")
      || (freshReview ? uploads.find((u) => /宣传|海报|广告/.test(u.file.name)) || uploads[0] : undefined);
    const extras = uploads.filter((u) => u !== main);
    const pasted = prompt.match(inline)?.[1];
    const continuation =
      awaitingMaterial &&
      !main &&
      !pasted &&
      !!prompt &&
      !/[？?]|为什么|如何|依据|^(?:请|帮我|审核|核验)/.test(prompt);
    // Pasted marketing copy can start a review without a command prefix.
    const plainAd = !active.file && !active.text && !main && !pasted
      && prompt.length > 55
      && /续航|售价|万元|L2|驾驶辅助|购车|充电|终身|全国销量|公里|智能驾驶/.test(prompt)
      && !/^(请问|什么是|为什么|如何|根据|能不能|是否|怎么)/.test(prompt);
    const supplied = pasted || (continuation || plainAd ? prompt : "");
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
      : continuation || plainAd
        ? "请审核"
        : prompt || ((next.file || next.text)
          ? (next.token ? "根据补充材料重新核验" : "请审核")
          : "");
    if ([...command].length > 4000) {
      setError("问题最多 4,000 字。粘贴长广告时请以“请审核：”开头。");
      return;
    }
    // Report context is sent to the model only after an explicit action.
    const reportQuestion = !!next.token && /报告|依据|为什么|为何|哪条|主张|结论|解释|C-\d{3,}/i.test(command);
    const contextGranted = chatAvailable && !!next.token
      && reportQuestion && window.confirm("将本次报告摘要发送给云端模型用于回答，是否继续？");
    const promptOcr = cloud && !!next.file && /\.(pdf|png|jpe?g|webp)$/i.test(next.file.name);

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
    body.set("settings", JSON.stringify({ prompt_ocr: promptOcr }));
    if (next.file) body.set("material", next.file);
    else if (next.text) body.set("text", next.text);
    next.extras.forEach(({ role, file }) => body.append(role, file));
    const turn = ++sequence.current;
    sending.current = true;
    setBusy(true);
    setWaitingIndex(0);
    setError("");
    try {
      const submit = () => fetch("/api/chat", {
        method: "POST",
        headers: { "X-AutoClaim-Chat": "1" },
        body,
        signal: AbortSignal.timeout(150000),
      });
      let response = await submit();
      let data: Turn & { error?: { code: string; message: string } } = await response.json();
      if (turn !== sequence.current) return;
      if (promptOcr && data.error?.code === "ocr_consent_required") {
        const approved = window.confirm(data.error.message);
        body.set("settings", JSON.stringify({ prompt_ocr: approved, ocr: approved, consent: approved }));
        response = await submit();
        data = await response.json();
      }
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
        data.type === "clarification" && /请提交当前广告|请提交宣传材料/.test(data.reply),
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
      if (freshReview && existingMaterial) {
        saveCurrent();
        setMessages([]);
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
    }
  }
  return (
    <>
      <header className="topbar">
        <div className="top-inner">
          <button className="mobile-menu" type="button" aria-label="打开侧边栏"
            onClick={() => setSidebarOpen(true)}><Menu size={22}/></button>
          <a href="#workspace" className="brand">
            <span className="logo"><ShieldCheck size={24}/></span>
            AutoClaim <strong>Review</strong>
          </a>
        </div>
      </header>
      <main id="workspace" className="chat-shell">
        <aside className={"workspace-sidebar" + (sidebarOpen ? " is-open" : "")}
          aria-label="工作台导航">
          <div className="sidebar-head">
            <strong>AutoClaim</strong>
            <button type="button" aria-label="关闭侧边栏"
              onClick={() => setSidebarOpen(false)}><X size={18}/></button>
          </div>
          <button type="button" className="new-chat" onClick={newCase}>
            <Plus size={18}/>新对话
          </button>
          <div className="sidebar-section history-list">
            <span>近期对话</span>
            {saved.map((item) => (
              <button key={item.id} type="button" onClick={() => restoreConversation(item)}
                title={item.title}>{item.title}</button>
            ))}
          </div>
          <div className="sidebar-bottom">
            <label htmlFor="service-choice">模式</label>
            <div className="mode-picker">
              <select id="service-choice" aria-label="工作模式"
                value={service} onChange={(event) => selectService(Number(event.target.value))}>
                <option value={-1}>自动识别</option>
                {services.map((name, index) => (
                  <option key={name} value={index}>{name}</option>
                ))}
              </select>
              <ChevronDown size={16} aria-hidden="true"/>
            </div>
          </div>
        </aside>
        {sidebarOpen && <button className="sidebar-scrim" type="button"
          aria-label="关闭导航" onClick={() => setSidebarOpen(false)}/>}
        <div className="chat-scroll">
          <div className="chat-column">
            {messages.map((m, i) => (
              <article key={i} className={"turn " + (m.label === "你" ? "mine" : "")}>
                <p>{m.answer ? m.answer.analysis : m.text}</p>
                {m.answer && <>
                  {m.answer.question && <p className="chat-followup">{m.answer.question}</p>}
                  {m.answer.sources.length > 0 && (
                    <details className="chat-sources">
                      <summary>查看法规依据（{m.answer.sources.length}）</summary>
                      <ul>{m.answer.sources.map((law) => (
                        <li key={law.id}><a href={law.url} target="_blank"
                          rel="noreferrer">{law.title} · {law.provision}</a></li>
                      ))}</ul>
                    </details>
                  )}
                </>}
                {m.result && (
                  <button type="button" className="report-card" onClick={() => setOpened(m)}>
                    <FileText size={21}/>
                    <strong>宣传合规审核报告</strong>
                    <ArrowUpRight size={19}/>
                  </button>
                )}
              </article>
            ))}
            {messages.length === 0 && (
              <section className="empty-state">
                <h1>需要审查什么内容？</h1>
                <p>上传汽车宣传材料，或直接输入需要审查的内容。</p>
              </section>
            )}
            {busy && <p role="status" className="waiting-copy">{waitingCopy[waitingIndex]}…</p>}
            <div ref={end}/>
          </div>
        </div>
        <fieldset className={"composer" + (dragging ? " drag-active" : "")}
          disabled={busy}
          onDragEnter={(event) => {
            event.preventDefault(); dragDepth.current++; setDragging(true);
          }}
          onDragLeave={(event) => {
            event.preventDefault(); dragDepth.current--;
            if (dragDepth.current <= 0) { dragDepth.current = 0; setDragging(false); }
          }}
          onDragOver={(event) => event.preventDefault()}
          onDrop={handleDrop}
        >
          {dragging && <div className="drop-indicator" role="status">松开即可添加文件</div>}
          {error && <p role="alert">{error}</p>}
          {(active.file || active.text) && uploads.length > 0 && (
            <div className="active-material">当前材料：{active.file?.name || "已提交的宣传文案"}</div>
          )}
          {uploads.length > 0 && (
            <div className="attachment-cards" aria-label="已添加材料">
              {uploads.map((u, i) => (
                <div className="attachment-card" key={i}>
                  <FileText size={16}/>
                  <span><strong>{u.file.name}</strong><small>{u.role === "material" ? "宣传材料" : "参考资料"}</small></span>
                  <button type="button" aria-label={`删除 ${u.file.name}`}
                    onClick={() => setUploads((prev) => prev.filter((_, j) => j !== i))}>
                    <X size={16}/>
                  </button>
                </div>
              ))}
            </div>
          )}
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
          <div className="composer-tools">
            <button type="button" className="upload-icon" aria-label="上传文件"
              title="上传文件" onClick={() => picker.current?.click()}>
              <Paperclip size={21}/>
            </button>
            <input hidden ref={picker} type="file" multiple
              aria-label="文件选择"
              accept=".txt,.md,.csv,.json,.pdf,.png,.jpg,.jpeg,.webp"
              onChange={(event) => {
                attach(event.target.files);
                event.target.value = "";
              }}
            />
            <button type="button" className="send" aria-label="发送"
              disabled={!draft.trim() && !uploads.length} onClick={send}>
              <ArrowUp size={20}/>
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
