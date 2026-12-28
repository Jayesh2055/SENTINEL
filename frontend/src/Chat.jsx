import { useEffect, useRef, useState } from "react";
import {
  RotateCcw,
  Copy,
  Check,
  Plus,
  ArrowUp,
  Square,
  FileText,
  Image,
  CodeXml,
  PenLine,
  ChevronDown,
  BookOpen,
  X,
  ScanText,
  Paperclip,
} from "lucide-react";
import { Icon, Mark } from "./Workspace";
import { isDeck, suggestion, taskHint } from "./intent.cjs";

import SplitText from "./SplitText";

function handleAnimationComplete() {
  console.log("All letters have animated!");
}

// Render a small Markdown subset as React text. No HTML, links, or remote images.
function inline(text) {
  return text.split(/(\*\*[^*\n]+\*\*|\x60[^\x60\n]+\x60)/g).map((s, i) =>
    i % 2 === 0 ? s : s.startsWith("**")
      ? <strong key={i}>{s.slice(2, -2)}</strong>
      : <code key={i}>{s.slice(1, -1)}</code>
  );
}
function cells(line) {
  return line.trim().replace(/^\||\|$/g, "").split("|").map(value => value.trim());
}
function Prose({ text }) {
  const lines = text.split(/\r?\n/);
  const blocks = [];
  const bullet = /^\s*[-*•]\s+(.+)/;
  for (let i = 0; i < lines.length;) {
    const key = i, line = lines[i++].trim();
    if (!line) continue;
    const heading = line.match(/^(#{1,6})\s+(.+)/);
    if (heading) {
      const Tag = heading[1].length < 3 ? "h2" : "h3";
      blocks.push(<Tag key={key}>{inline(heading[2])}</Tag>);
      continue;
    }
    if (line.includes("|") && lines[i]?.includes("|")) {
      const headers = cells(line), divider = cells(lines[i]);
      if (headers.length > 1 && divider.length === headers.length &&
          divider.every(cell => /^:?-{2,}:?$/.test(cell))) {
        i++;
        const rows = [];
        while (lines[i]?.includes("|")) {
          const row = cells(lines[i]);
          if (row.length !== headers.length) break;
          rows.push(row);
          i++;
        }
        blocks.push(
          <div key={key} className="table-scroll">
            <table>
              <thead><tr>{headers.map((s, j) => <th key={j} scope="col">{inline(s)}</th>)}</tr></thead>
              <tbody>{rows.map((row, r) =>
                <tr key={r}>{row.map((s, j) => <td key={j}>{inline(s)}</td>)}</tr>
              )}</tbody>
            </table>
          </div>
        );
        continue;
      }
    }
    if (bullet.test(line)) {
      const items = [line.match(bullet)[1]];
      while (i < lines.length && bullet.test(lines[i])) items.push(lines[i++].match(bullet)[1]);
      blocks.push(<ul key={key}>{items.map((s, j) => <li key={j}>{inline(s)}</li>)}</ul>);
      continue;
    }
    blocks.push(<p key={key}>{inline(line)}</p>);
  }
  return blocks;
}
function Answer({ text }) {
  return (
    <div className="answer rich">
      {text.split(String.fromCharCode(96).repeat(3)).map((part, i) =>
        i % 2 ? (
          <pre key={i}>
            <code>{part.replace(/^[a-z0-9+#.-]*\n/i, "")}</code>
          </pre>
        ) : <Prose key={i} text={part} />
      )}
    </div>
  );
}
function Response({ message, retry }) {
  const [label, setLabel] = useState("Copy");
  async function copy() {
    try {
      await navigator.clipboard.writeText(message.text);
      setLabel("Copied");
    } catch {
      setLabel("Select text to copy");
    }
    setTimeout(() => setLabel("Copy"), 2200);
  }
  return (
    <article className="assistant">
      <div className="who">
        <Mark mode="still" />
        Sentinel<span className="kind">{message.kind}{message.model && " · " + message.model}</span>
      </div>
      {message.cites?.length && !message.generated ? (
        <div className="answer">{message.text}</div>
      ) : (
        <Answer text={message.text} />
      )}
      {!!message.cites?.length && (
        <details>
          <summary>Sources · {message.cites.length}</summary>
          {message.cites.map((c, i) => (
            <blockquote key={i}>
              <b>
                [{i + 1}] {c.name}
              </b>{" "}
              · {c.location}
              <div>{c.quote}</div>
            </blockquote>
          ))}
        </details>
      )}
      <div className="actions">
        <button onClick={copy}>
          {label === "Copied" ? <Check /> : <Copy />}
          {label}
        </button>
        {retry && (
          <button onClick={retry}>
            <RotateCcw />
            Try again
          </button>
        )}
      </div>
    </article>
  );
}

function Question({ message }) {
  return (
    <article className="user">
      {message.files?.map((f) => (
        <small key={f.id}>{f.name}</small>
      ))}
      <div className="answer">{message.text}</div>
    </article>
  );
}
export function Thread({ messages, pending, onRetry }) {
  const scroll = useRef(null);
  const follow = useRef(true);
  useEffect(() => {
    follow.current = true;
  }, [pending?.user, messages.length]);
  useEffect(() => {
    const el = scroll.current;
    if (follow.current) el.scrollTop = el.scrollHeight;
  }, [messages, pending]);
  return (
    <section
      id="scroll"
      ref={scroll}
      aria-label="Conversation"
      onScroll={(e) => {
        const el = e.currentTarget;
        follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 85;
      }}
    >
      <div className="wrap" id="transcript">
        {messages.map((m, i) =>
          m.role === "user" ? (
            <Question key={i} message={m} />
          ) : (
            <Response
              key={i}
              message={m}
              retry={
                i === messages.length - 1 && onRetry
                  ? () => onRetry(messages[i - 1])
                  : null
              }
            />
          ),
        )}
        {pending && (
          <>
            <Question message={pending.user} />
            <article className="assistant">
              <div className="who">
                <Mark mode="ripple" />
                Sentinel{" "}
                <span className="kind" role="status">
                  {pending.text && !/^(Preparing notes|Explaining (?:page|slide))/.test(pending.status) ? "" : pending.status}
                </span>
              </div>
              <Answer text={pending.text} />
            </article>
          </>
        )}
      </div>
    </section>
  );
}

export function Composer({
  info,
  enterToSend,
  files,
  selected,
  mode,
  busy,
  pending,
  draft,
  setDraft,
  onSend,
  onStop,
  onToggle,
  onRemove,
  onAttach,
  setMode,
  status,
  field,
}) {
  const picker = useRef(null);
  const [over, setOver] = useState(false);
  const photo =
    selected.length > 0 &&
    selected.length <= 2 &&
    selected.every((f) => f.visual);
  function choose(kind) {
    const el = picker.current;
    el.multiple = kind !== "scan";
    el.accept = kind === "scan" ? ".ppt,.pptx,.odp,.pdf" :
      kind === "photo"
        ? ".jpg,.jpeg,.png,.webp"
        : info.formats.map((s) => "." + s).join(",");
    el.dataset.kind = kind;
    el.click();
  }
  function prompt(text) {
    setDraft(text);
    field.current.focus();
  }
  const deck = selected.length === 1 && isDeck(selected[0]);
  const hint = mode === "auto" && !info.preview ? taskHint(draft, selected) : "";
  const suggested = mode === "auto" && !info.preview ? suggestion(draft, selected) : "";
  const action = info.browser && ["photo", "scan"].includes(suggested) ? "" : suggested;
  const available = selected.length ? [] : files.filter(f =>
    action === "photo" ? f.visual : action === "doc" && !f.visual
  );
  const reselect = available.length === 1 ? available[0] : null;
  const canSend = (!!draft.trim() || mode === "notes") && !busy;
  return (
    <div id="dock" className="wrap">
      <div id="intro">
        <Mark mode="hero" />
        <SplitText
          text="What’s on your mind?"
          delay={50}
          duration={1.25}
          threshold={0.1}
          rootMargin="-100px"
          onLetterAnimationComplete={handleAnimationComplete}
        />
      </div>
      <div
        id="composer"
        className={over ? "over" : ""}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setOver(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          onAttach([...e.dataTransfer.files]);
        }}
      >
        <div id="files">
          {files.map((file) => {
            const on = selected.includes(file);
            return (
              <div className={"file" + (on ? " on" : "")} key={file.id}>
                <button
                  type="button"
                  aria-pressed={on}
                  title={file.name + " · " + file.meta}
                  disabled={busy}
                  onClick={() => onToggle(file.id)}
                >
                  {on ? <Check /> : <Paperclip />}
                  <span>
                    {file.name}
                    <small>{file.meta}</small>
                  </span>
                </button>
                <Icon
                  label={"Remove " + file.name}
                  disabled={busy}
                  onClick={() => onRemove(file)}
                >
                  <X />
                </Icon>
              </div>
            );
          })}
        </div>
        <textarea
          ref={field}
          id="input"
          rows={2}
          maxLength={5000}
          aria-label="Message"
          placeholder={
            mode === "notes" ? "Send for full notes, or add a focus…" : mode === "chat" ? "Ask without using files…" : selected.length ? "Ask about a file or start a new task…" : "Ask anything or paste text here…"
          }
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onPaste={(e) => {
            if (e.clipboardData.files.length) {
              e.preventDefault();
              onAttach([...e.clipboardData.files]);
            }
          }}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.nativeEvent.isComposing &&
              (enterToSend || e.ctrlKey || e.metaKey) &&
              !e.shiftKey
            ) {
              e.preventDefault();
              if (canSend) onSend();
            }
          }}
        />
        <div className="tools">
          <Icon
            id="add"
            disabled={busy}
            label={info.browser ? "Attach files" : "Attach files and photos"}
            onClick={() => choose("all")}
          >
            <Plus />
          </Icon>
          <input
            hidden
            multiple
            type="file"
            id="picker"
            ref={picker}
            onChange={(e) => {
              onAttach([...e.target.files], e.target.dataset.kind);
              e.target.value = "";
            }}
          />
          {selected.length && info.preview ? (
            <span className="local">
              <BookOpen />
              Source extracts
            </span>
          ) : selected.length ? (
            <label id="modeBox">
              <BookOpen />
              <select
                id="mode"
                aria-label="File answer mode"
                value={mode}
                disabled={busy}
                onChange={(e) => setMode(e.target.value)}
              >
                <option value="auto">{hint ? "Auto · " + hint : "Auto"}</option>
                <option value="chat">Text only</option>
                {deck && <option value="overview">Explain whole file</option>}
                <option value="compose">Draft from sources</option>
                <option value="extract">Source extracts</option>
                {deck && <option value="notes">Study notes</option>}
                {!info.preview && (
                  <option value="explain">Explain with sources</option>
                )}
                {!info.browser && !info.preview && (
                  <option value="vision" disabled={!photo}>
                    Photo analysis
                  </option>
                )}
              </select>
              <ChevronDown />
            </label>
          ) : (info.preview || hint) && (
            <span className="local" id="local">
              {info.preview ? "Private preview" : "Auto · " + hint}
            </span>
          )}
          <div className="grow" />
          {pending || (busy && /^(Scanning visuals|Rendering slides|Indexing text)/.test(status)) ? (
            <Icon id="send" label="Stop generating" onClick={onStop}>
              <Square fill="currentColor" />
            </Icon>
          ) : (
            <Icon
              id="send"
              label="Send"
              disabled={!canSend}
              onClick={() => onSend()}
            >
              <ArrowUp />
            </Icon>
          )}
        </div>
      </div>
      {action && !busy && (
        <div className="suggestion">
          {reselect ? (
            <button type="button" onClick={() => {onToggle(reselect.id); field.current?.focus();}}>
              <Paperclip />Select {reselect.name}
            </button>
          ) : <button type="button" onClick={() => choose(action)}>
            {action === "scan" ? <ScanText /> : action === "photo" ? <Image /> : <Paperclip />}
            {action === "scan" ? (selected.length ? "Reattach to scan diagrams" : "Scan slides or PDF")
              : action === "photo" ? "Attach a photo" : "Attach a file"}
          </button>}
          {action === "scan" && <span>Scans each page with local vision. This can take several minutes.</span>}
        </div>
      )}
      <div id="ideas">
        <button id="doc" disabled={busy} onClick={() => choose("doc")}>
          <FileText />
          Summarize a file
        </button>
        {!info.browser && !info.preview && <button id="scan" disabled={busy} onClick={() => choose("scan")}
          title="Use local vision on every slide. Slower than regular upload.">
          <ScanText />Scan diagrams
        </button>}
        {!info.browser && <button id="photo" disabled={busy} onClick={() => choose("photo")}>
          {info.preview ? (
            <>
              <ScanText />
              Read image text
            </>
          ) : (
            <>
              <Image />
              Analyze a photo
            </>
          )}
        </button>}
        <button
          id="write"
          disabled={busy}
          onClick={() => prompt("Help me write ")}
        >
          <PenLine />
          Help me write
        </button>
        <button
          id="code"
          disabled={busy}
          onClick={() => prompt("Write code to ")}
        >
          <CodeXml />
          Write code
        </button>
      </div>
      <div id="status" role="status">
        {status}
      </div>
    </div>
  );
}
