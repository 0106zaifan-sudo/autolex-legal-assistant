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
type Case = { file?: File; text: string; extras: Upload[] };
type Message = {
  label: string;
  text: string;
  result?: Result;
  original?: string;
};
const emptyCase = (): Case => ({ text: "", extras: [] });
const welcomeKey = "autoclaim.welcomeSeen";

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [service, setService] = useState(-1);
  const [awaitingMaterial, setAwaitingMaterial] = useState(false);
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
    fetch("/api/settings")
      .then((r) => r.json())
      .then((s) => setCloud(s.cloud_available === true))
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
  async function send() {
    if (busy || (!draft.trim() && !uploads.length)) return;
    const prompt = draft.trim(),
      main = uploads.find((u) => u.role === "material");
    const extras = uploads.filter((u) => u.role !== "material");
    const requested =
      /^(?:请|麻烦|帮我|请帮我)?(?:对.{0,36}?(?:进行|做))?(?:全面|重点|重新|再)?(?:审核|审查|核验|核查|复核|检查)|(?:请|帮我|重新|全面)(?:.{0,16})(?:审核|核验|审查|复核)/s.test(
        prompt,
      );
    const continuation = awaitingMaterial && !!prompt && !/[？?]|为什么|依据是什么/.test(prompt);
    const request = requested || continuation;
    const supplied = continuation && !requested ? prompt : request
      ? prompt.match(/^[^：:\n]{0,70}[：:\n]\s*([\s\S]+)/)?.[1]?.trim()
      : "";
    const next: Case =
      main || supplied
        ? { file: main?.file, text: main ? "" : supplied || "", extras }
        : { ...active, extras: [...active.extras, ...extras] };
    if (next.extras.length > 6) {
      setError("产品资料与证明材料合计最多六份。");
      return;
    }
    setError("");
    setDraft("");
    setUploads([]);
    setActive(next);
    if (main || supplied || extras.length) setCurrent("");
    append(
      "你",
      [prompt, ...uploads.map((u) => u.file.name)].filter(Boolean).join("\n"),
    );
    if (!prompt) {
      append(
        "流程提示",
        "已收到材料。你希望全面审核、重点审查某句话，还是对照证明材料核验？",
      );
      return;
    }
    if (!request) {
      if (
        service === 0 &&
        !main &&
        !next.file &&
        !next.text &&
        !/[？?]|为什么|怎么|依据/.test(prompt)
      ) {
        setActive({ ...next, text: prompt });
        append("流程提示", "已收到宣传原文。希望审核哪些内容？");
        return;
      }
      append(
        "服务状态",
        "自由法律咨询暂不可用。可以发送明确的审核指令，使用本地审核服务。",
      );
      return;
    }
    if (!next.file && !next.text) {
      setAwaitingMaterial(true);
      append("流程提示", "请上传宣传材料，或输入“请审核：”并附上宣传原文。");
      return;
    }
    setAwaitingMaterial(false);
    setBusy(true);
    try {
      const body = new FormData();
      body.append(
        "settings",
        JSON.stringify({
          product_model: model,
          product_configuration: configuration,
          semantic: consent,
          ocr: consent && !!next.file && !/\.(txt|md)$/i.test(next.file.name),
          consent,
        }),
      );
      if (next.file) body.append("material", next.file);
      else body.append("text", next.text);
      next.extras.forEach(({ role, file }) => body.append(role, file));
      const response = await fetch("/api/review", {
        method: "POST",
        headers: { "X-AutoClaim-Review": "1" },
        body,
        signal: AbortSignal.timeout(150000),
      });
      if (!response.headers.get("Content-Type")?.includes("application/json"))
        throw Error("审核服务暂不可用。");
      const data = await response.json();
      if (!response.ok) throw Error(data.error || "审核失败。");
      const result: Result = data,
        report = result.report;
      const original =
        next.file && /\.(txt|md)$/i.test(next.file.name)
          ? await next.file.text()
          : next.text;
      const risks = report.claims.filter((c) => c.outcome !== "no_issue_found");
      const high = risks.filter((c) => c.risk === "high").length;
      setCurrent(report.report_id);
      setMessages((prev) => [
        ...prev,
        {
          label: "专业审核 · " + (consent ? "授权审核" : "本地规则"),
          text:
            "已审核 " +
            report.assessment.claim_count +
            " 项主张，" +
            risks.length +
            " 项需处理。" +
            (high
              ? "优先复核 " + high + " 项高优先级主张。"
              : risks.length
                ? "请先核对报告所列证据和原文。"
                : "请结合材料完整性复核。"),
          result,
          original,
        },
      ]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "审核失败，请重试。");
    } finally {
      setBusy(false);
      setConsent(false);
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
                <p>{m.text}</p>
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
            {busy && <p role="status">正在解析材料并核验主张…</p>}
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
              <summary>审核设置</summary>
              <div>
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
                  授权本次材料发送至百炼{!cloud && "（未连接）"}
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
      <dialog ref={welcome} aria-label="选择服务" className="welcome" onCancel={closeWelcome}>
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
