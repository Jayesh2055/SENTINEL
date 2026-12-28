import { useState } from "react";
import {
  Bot, CodeXml, Files, ScanEye, RefreshCw, SlidersHorizontal,
  Cpu, Database, ShieldCheck, CircleCheck, ChevronDown, CornerDownLeft,
  Moon, Sparkles, Type, MessageSquare, RotateCcw,
} from "lucide-react";

const tasks = [
  ["chat", "Default chat", "Everyday questions and writing", Bot],
  ["code", "Coding", "Programming and debugging", CodeXml],
  ["files", "Documents", "File answers, summaries and notes", Files],
  ["vision", "Vision", "Photos and diagram scans", ScanEye],
];
const sections = [["Models", Cpu], ["Preferences", SlidersHorizontal], ["System", Database]];
const key = id => "sentinel-settings-v1:" + id;

export function loadPreferences(info) {
  let saved;
  try { saved = JSON.parse(localStorage.getItem(key(info.user.id))); } catch {}
  const next = { enter: saved?.enter !== false, particles: saved?.particles !== false,
    large: !!saved?.large, detail: ["short", "detailed"].includes(saved?.detail) ? saved.detail : "balanced" };
  for (const [task] of tasks) {
    if (typeof saved?.[task] === "string") next[task] = saved[task];
  }
  return next;
}

export function savePreferences(id, value) {
  try {
    localStorage.setItem(key(id), JSON.stringify(value));
    return true;
  } catch { return false; }
}

function Row({ icon: Icon, title, help, children }) {
  return <label className="pref-row">
    <Icon />
    <span><strong>{title}</strong><small>{help}</small></span>
    {children}
  </label>;
}
function Choice({ label, value, disabled, change, children }) {
  return <span className="pref-choice">
    <select aria-label={label} disabled={disabled} value={value}
      onChange={e => change(e.target.value)}>{children}</select>
    <ChevronDown />
  </span>;
}
function Toggle({ label, checked, change }) {
  return <input type="checkbox" role="switch" aria-label={label}
    checked={checked} onChange={e => change(e.target.checked)} />;
}

export default function Preferences({ info, busy, theme, toggleTheme, preferences, onSave, refresh }) {
  const [tab, setTab] = useState("Models");
  const [message, setMessage] = useState("");
  const models = info.models || [];
  const main = models.find(m => m.name === preferences.chat) || models.find(m => m.name === info.model);
  const vision = main?.vision ? main : models.find(m => m.vision);
  const update = value => setMessage(onSave(value) ? "Saved on this browser" : "Browser storage unavailable. Changes apply until reload.");
  const set = (name, value) => update({ ...preferences, [name]: value });
  const refreshModels = async () => {
    setMessage("Checking Ollama…");
    const state = await refresh();
    setMessage(state?.ollamaOnline ? "Model list refreshed" : "Could not reach Ollama. Start it and retry.");
  };
  const unavailable = tasks.some(([task]) => preferences[task] &&
    !models.some(m => m.name === preferences[task] && (task !== "vision" || m.vision)));
  return (
    <div className="preferences">
      <div className="pref-tabs" role="group" aria-label="Settings sections">
        {sections.map(([name, Icon]) =>
          <button key={name} aria-pressed={tab === name} onClick={() => {setTab(name); setMessage("");}}>
            <Icon />{name}
          </button>)}
      </div>
      {tab === "Models" && info.browser && <>
        <Row icon={Cpu} title={info.model} help="Chat runs in a worker on your device." />
        <p className="pref-note">The first AI reply downloads about 160 MB of model and runtime files. Document search and source extracts work without that download.</p>
        <p className="pref-note">Install the full app to use Ollama, larger models and vision.</p>
      </>}
      {tab === "Models" && !info.browser && <>
        <div className="pref-health">
          <div><span className={info.ollamaOnline ? "dot ready" : "dot"} />
          {info.ollamaOnline ? "Ollama connected" : "Ollama offline"}
          <small>{models.length} local chat model{models.length === 1 ? "" : "s"}</small></div>
          <button disabled={busy} onClick={refreshModels}><RefreshCw /> Refresh</button>
        </div>
        {!models.length ? <p className="pref-note">Start Ollama and install a chat model, then refresh. For example, run <code>ollama pull gemma3:4b</code>.</p> :
          unavailable && <p className="pref-note">A saved model is unavailable. Choose another or reset the defaults.</p>}
        {tasks.map(([task, title, help, Icon]) => {
          const choices = task === "vision" ? models.filter(m => m.vision) : models;
          const selected = preferences[task] || "";
          const fallback = task === "chat" ? info.model : task === "vision" ? vision?.name : "Use default chat";
          return <Row key={task} title={title} help={help} icon={Icon}>
            <Choice label={title + " model"} value={selected} disabled={!choices.length && !selected} change={name => set(task, name)}>
              <option value="">{!choices.length ? "None installed" : task === "chat" || task === "vision" ? "Auto · " + fallback : fallback}</option>
              {selected && !choices.some(m => m.name === selected) && <option disabled value={selected}>Unavailable · {selected}</option>}
              {choices.map(m => <option key={m.name} value={m.name}>{m.name}{m.bytes ? " · " + (m.bytes/1e9).toFixed(1) + " GB" : ""}</option>)}
            </Choice>
          </Row>;
        })}
        <p className="pref-note"><ShieldCheck />Only installed local models are listed. Vision requires image support. Switching models may take a moment.</p>
      </>}
      {tab === "Preferences" && <>
        <Row icon={MessageSquare} title="Reply detail" help="For chat, code and photo answers">
          <Choice label="Reply detail" value={preferences.detail} change={v => set("detail", v)}>
            <option value="short">Concise</option><option value="balanced">Balanced</option><option value="detailed">Detailed</option>
          </Choice>
        </Row>
        <Row icon={CornerDownLeft} title="Enter to send" help={preferences.enter ? "Shift + Enter adds a new line" : "Ctrl or ⌘ + Enter sends a message"}>
          <Toggle label="Enter to send" checked={preferences.enter} change={v => set("enter", v)} />
        </Row>
        <Row icon={Moon} title="Dark theme" help="Applies to this browser including sign-in">
          <Toggle label="Dark theme" checked={theme === "dark"} change={toggleTheme} />
        </Row>
        <Row icon={Sparkles} title="Background particles" help="Turn off the animated chat background">
          <Toggle label="Background particles" checked={preferences.particles} change={v => set("particles", v)} />
        </Row>
        <Row icon={Type} title="Larger text" help="Increase the size of chat messages">
          <Toggle label="Larger text" checked={preferences.large} change={v => set("large", v)} />
        </Row>
      </>}
      {tab === "System" && info.browser && <>
        <Row icon={Database} title="Browser storage" help="Chats and extracted text are saved in this browser. Delete a chat to remove its files." />
        <Row icon={Files} title="Text extraction" help={"8 files per chat · 16 MB per file · 100 pages or slides. " + info.formats.join(", ")} />
        <p className="pref-note">Image-only pages and diagrams need the full local reader.</p>
      </>}
      {tab === "System" && !info.browser && <>
        <Row icon={Database} title="MySQL" help="Signed in to your local workspace"><CircleCheck /></Row>
        <Row icon={Cpu} title="Document search" help={info.embedReady ? "Hybrid search · keywords and embeddings" : "Keyword search · embedding model unavailable"} />
        <Row icon={ScanEye} title="Visual analysis" help={vision?.name ? models.filter(m => m.vision).length + " compatible models installed" : "No local vision model detected"} />
        <Row icon={Files} title="Attachments" help={"8 per chat · 64 MB each · 100 pages per document. Supported formats include " + info.formats.join(", ")} />
        <p className="pref-note">Binary files and photos require the local Docker reader. Chat and plain text work without it.</p>
        {!!info.unavailableModels && <p className="pref-note">Ollama could not report capabilities for {info.unavailableModels} model(s). Refresh after updating Ollama.</p>}
      </>}
      <div className="pref-bottom">
        {tab !== "System" && !(info.browser && tab === "Models") && <button onClick={() => {
          if (tab === "Models") update({...preferences, chat:"", files:"", code:"", vision:""});
          else { update({...preferences, detail:"balanced", enter:true, large:false, particles:true}); if(theme === "dark") toggleTheme(); }
        }}><RotateCcw /> Reset {tab.toLowerCase()}</button>}
        <small role="status">{message || "Preferences stay in this browser"}</small>
      </div>
    </div>
  );
}
