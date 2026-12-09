import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  FileText,
  Paperclip,
  ShieldCheck,
  X,
} from "lucide-react";
import { Report, type Result } from "./Report";
import carSketch from "./car-sketch.svg";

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
  review?: Result;
  answer?: Answer;
  report_token?: string;
  report_card?: { report_id: string; supersedes_report_id: string | null };
};
const hints = ["review", "verify", "consultation"];
const inline =
  /^(?:(?:请|麻烦)\s*)?(?:帮我\s*)?(?:审核|审查|核验|复核)(?:以下|这段|这份)?(?:汽车)?(?:广告|宣传文案|文案|材料)?\s*[：:]\s*(\S[\s\S]*)$/;
const welcomeKey = "autoclaim.welcomeSeen";

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [service, setService] = useState(-1);
  const [awaitingMaterial, setAwaitingMaterial] = useState(false);
  const [chatAvailable, setChatAvailable] = useState(false);
  const [chatConsent, setChatConsent] = useState(false);
  const [caseConsent, setCaseConsent] = useState(false);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [historyTrimmed, setHistoryTrimmed] = useState(false);
  const sequence = useRef(0);
  const sending = useRef(false);
  const [choice, setChoice] = useState(-1);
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
  const welcome = useRef<HTMLDialogElement>(null),
    panel = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLTextAreaElement>(null),
    picker = useRef<HTMLInputElement>(null),
    end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    try {
      if (!localStorage.getItem(welcomeKey)) welcome.current?.showModal();
    } catch {
      welcome.current?.showModal();
    }
    fetch("/api/chat/settings")
      .then((r) => r.json())
      .then((s) => {
        setCloud(s.cloud_review_available === true);
        setChatAvailable(s.legal_chat_configured === true);
      })
      .catch(() => {});
  }, []);
  useEffect(() => {
    if (opened) panel.current?.showModal();
  }, [opened]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [messages, busy]);
  function append(label: string, text: string) {
    setMessages((prev) => [...prev, { label, text }]);
  }
  function closeWelcome() {
    welcome.current?.close();
    try {
      localStorage.setItem(welcomeKey, "1");
    } catch {}
    input.current?.focus();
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
  function newCase() {
    sequence.current++;
    setActive(emptyCase());
    setCurrent("");
    setHistory([]);
    setHistoryTrimmed(false);
    setUploads([]);
    setDraft("");
    setError("");
    setAwaitingMaterial(false);
    setChatConsent(false);
    setCaseConsent(false);
    setConsent(false);
    setModel("");
    setConfiguration("");
    input.current?.focus();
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
    const contextGranted = chatConsent && caseConsent && !!next.token;
    const prior = replacing || (next.id && !contextGranted) ? [] : history;
    const metadata = {
      message: command,
      history: chatConsent ? prior : [],
      service_hint: hints[service],
      case_id: next.id,
      report_token: next.token,
      consent: { chat: chatConsent, case_context: contextGranted },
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
        { label, text: data.reply, result, original, answer: data.answer },
      ]);
      // Keep only answered turns with the same authorization scope and report version.
      if (
        data.answer &&
        chatConsent &&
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
      setChatConsent(false);
      setCaseConsent(false);
    }
  }
  return (
    <>
      <header className="topbar">
        <div className="top-inner">
          <a href="#workspace" className="brand">
            <span className="logo">
              <ShieldCheck size={24} />
            </span>
            AutoClaim <strong>Review</strong>
          </a>
          <button
            onClick={() => {
              setChoice(service);
              welcome.current?.showModal();
            }}
          >
            选择服务
          </button>
        </div>
      </header>
      <main id="workspace" className="chat-shell">
        <div className="chat-scroll">
          <div className="chat-column">
            {!messages.length && (
              <section className="chat-intro">
                <img src={carSketch} alt="" />
                <h1>汽车宣传合规助手</h1>
                <p>发来一句宣传语、一张海报，或直接提问。</p>
              </section>
            )}
            {messages.map((m, i) => (
              <article
                key={i}
                className={"turn " + (m.label === "你" ? "mine" : "")}
              >
                <small>{m.label}</small>
                <p>{m.answer ? m.answer.analysis : m.text}</p>
                {m.answer && (
                  <>
                    {m.answer.observations.length > 0 && (
                      <ul>
                        {m.answer.observations.map((item, i) => (
                          <li key={i}>{item}</li>
                        ))}
                      </ul>
                    )}
                    {m.answer.question && <p>{m.answer.question}</p>}
                    {m.answer.report_id && (
                      <small>关联报告 {m.answer.report_id}</small>
                    )}
                    {m.answer.sources.length > 0 && (
                      <ul>
                        {m.answer.sources.map((law) => (
                          <li key={law.id}>
                            <a href={law.url} target="_blank" rel="noreferrer">
                              {law.title} · {law.provision}
                            </a>
                          </li>
                        ))}
                      </ul>
                    )}
                    <small>{m.answer.legal_boundary}</small>
                  </>
                )}
                {m.result && (
                  <button className="report-card" onClick={() => setOpened(m)}>
                    <FileText />
                    <span>
                      <strong>宣传合规审核报告</strong>
                      <small>
                        {m.result.report.report_id === current
                          ? "当前报告"
                          : "历史结果"}{" "}
                        · {m.result.report.report_id}
                      </small>
                    </span>
                    <ArrowUpRight />
                  </button>
                )}
              </article>
            ))}
            {busy && <p role="status">正在处理本轮请求…</p>}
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
          {uploads.map((u, i) => (
            <button
              key={i}
              onClick={() =>
                setUploads((prev) => prev.filter((_, j) => j !== i))
              }
            >
              {u.file.name} ×
            </button>
          ))}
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
          {active.id && (
            <button type="button" onClick={newCase}>
              开启新案件或独立咨询
            </button>
          )}
          <div className="composer-tools">
            <select
              aria-label="附件用途"
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              <option value="material">宣传主材料</option>
              <option value="product_fact_files">产品资料</option>
              <option value="evidence_files">证明材料</option>
            </select>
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
            <button
              aria-label="添加附件"
              onClick={() => picker.current?.click()}
            >
              <Paperclip size={20} />
            </button>
            <details>
              <summary>设置</summary>
              <div>
                <label>
                  <input
                    type="checkbox"
                    disabled={!chatAvailable}
                    checked={chatConsent}
                    onChange={(e) => {
                      setChatConsent(e.target.checked);
                      if (!e.target.checked) setCaseConsent(false);
                    }}
                  />
                  授权本轮问题及可用咨询历史发送至百炼
                  {!chatAvailable && "（咨询模型未连接）"}
                </label>
                {active.token && (
                  <label>
                    <input
                      type="checkbox"
                      disabled={!chatConsent}
                      checked={caseConsent}
                      onChange={(e) => setCaseConsent(e.target.checked)}
                    />
                    授权发送当前报告摘要（可能包含主张与证据数值）
                  </label>
                )}
                {historyTrimmed && (
                  <small>部分较早或过长的咨询内容已超出模型上下文范围。</small>
                )}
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
                <label>
                  <input
                    type="checkbox"
                    disabled={!cloud}
                    checked={consent}
                    onChange={(e) => setConsent(e.target.checked)}
                  />
                  授权本次广告主材料使用百炼提取或 OCR{!cloud && "（未连接）"}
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
        ref={welcome}
        aria-label="选择服务"
        className="welcome"
        onCancel={closeWelcome}
      >
        <button
          className="dismiss"
          aria-label="关闭欢迎引导"
          onClick={closeWelcome}
        >
          <X />
        </button>
        <img src={carSketch} alt="" />
        <h2>欢迎使用 AutoClaim Review</h2>
        <p>您希望我协助什么？</p>
        <fieldset>
          {services.map((s, i) => (
            <label key={s}>
              <input
                type="radio"
                name="service"
                checked={choice === i}
                onChange={() => setChoice(i)}
              />
              {s}
            </label>
          ))}
        </fieldset>
        <footer>
          <button onClick={closeWelcome}>跳过</button>
          <button
            disabled={choice < 0}
            onClick={() => {
              setService(choice);
              append("服务指引", guides[choice]);
              closeWelcome();
            }}
          >
            进入对话
          </button>
        </footer>
      </dialog>
      <dialog
        ref={panel}
        className="report-panel"
        aria-label="专业报告"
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
