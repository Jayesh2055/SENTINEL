import Particles from "./Particles";
import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import Login from "./Login";
import { loadPreferences, savePreferences } from "./Preferences";
import { api, upload, ask, connect, download, clearAccount, chatLink, linkedChat, showChatAddress } from "./api";
import { Header, Modal, Sidebar } from "./Workspace";
import { Composer, Thread } from "./Chat";
import example from "../examples/committee-notes.txt";

const empty = { chat: null, messages: [], files: [] };
const locked = "Session ended. Please sign in again.";
function initTheme() {
  try {
    return localStorage.getItem("sentinel-theme") === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}
function App() {
  const [info, setInfo] = useState(null);
  const [preferences, setPreferences] = useState({});
  const [gate, setGate] = useState(null);
  const [theme, setTheme] = useState(initTheme);
  const [view, setView] = useState(empty);
  const [selection, setSelection] = useState([]);
  const [mode, setMode] = useState("auto");
  const [sidebar, setSidebar] = useState("");
  const [modal, setModal] = useState("");
  const [target, setTarget] = useState(null);
  const [notice, setNotice] = useState("");
  const [removing, setRemoving] = useState(null);
  const [status, setStatus] = useState("");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState(null);
  const field = useRef(null);
  const job = useRef(null);
  const active = info?.list.find((c) => c.id === view.chat);
  const selected = view.files.filter((f) => selection.includes(f.id));
  const dialogChat = target ? info?.list.find(c => c.id === target) : active;
  function showDialog(name, chat = null) {
    setTarget(chat);
    setModal(name);
  }
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 2800);
    return () => clearTimeout(timer);
  }, [notice]);
  async function copyLink(id) {
    try {
      await navigator.clipboard.writeText(chatLink(id));
      setModal("");
      setNotice("Private chat link copied");
    } catch {
      showDialog("link", id);
    }
  }
  function toggleTheme() {
    setTheme((t) => (t === "dark" ? "light" : "dark"));
  }
  useEffect(() => {
    document.body.classList.toggle("dark", theme === "dark");
    try {
      localStorage.setItem("sentinel-theme", theme);
    } catch {}
  }, [theme]);
  function configure(next) {
    if (next.user.id !== info?.user.id) setPreferences(loadPreferences(next));
    setInfo(next);
    setStatus(
      next.chatReady ? "" : "Local model offline. Open Settings for setup.",
    );
  }
  function lock(message = locked) {
    job.current?.abort();
    clearAccount();
    setNotice("");
    setTarget(null);
    if (message !== locked) showChatAddress(null);
    setGate(message);
    setSidebar("");
    setPending(null);
    setMode("auto");
    setInfo(null);
    setPreferences({});
    setModal("");
    setView(empty);
    setSelection([]);
    setDraft("");
    setRemoving(null);
  }
  useEffect(() => {
    connect()
      .then(configure)
      .catch((e) => setGate(e.status === 401 ? "" : e.message));
  }, []);
  useEffect(() => {
    if (!info) return;
    function followLink() {
      const id = linkedChat();
      if (id) openChat(id);
    }
    followLink();
    window.addEventListener("hashchange", followLink);
    return () => window.removeEventListener("hashchange", followLink);
  }, [info?.user.id]);
  useEffect(() => {
    if (!info) return;
    function checkSession() {
      api("session").catch((e) => {
        if (e.status === 401) lock();
        else setStatus("Connection lost. Reload to reconnect.");
      });
    }
    window.addEventListener("focus", checkSession);
    const timer = setInterval(checkSession, 60000);
    return () => {
      window.removeEventListener("focus", checkSession);
      clearInterval(timer);
    };
  }, [!!info]);
  useEffect(() => {
    function shortcut(e) {
      if (e.defaultPrevented) return;
      if (e.key === "Escape" && !modal) setSidebar((s) => (s === "opened" ? "" : s));
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        info &&
        !busy &&
        !modal
      ) {
        e.preventDefault();
        newChat();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [busy, modal, !!info]);
  function closeMobile() {
    setSidebar((s) => (s === "opened" ? "" : s));
  }
  function newChat() {
    if (job.current) return;
    showChatAddress(null);
    setView(empty);
    setDraft("");
    setStatus("");
    setMode("auto");
    setSelection([]);
    closeMobile();
    field.current?.focus();
  }
  async function work(fn) {
    if (job.current) return;
    job.current = new AbortController();
    setBusy(true);
    setStatus("");
    try {
      await fn(job.current.signal);
    } catch (e) {
      if (e.status === 401) lock();
      else setStatus(e.name === "AbortError" ? "Stopped." : e.message);
    } finally {
      job.current = null;
      setBusy(false);
    }
  }
  function changeList(list) {
    setInfo((i) => (i ? { ...i, list } : null));
  }
  function apply(data) {
    const { chat, files, messages, list } = data;
    setView({ chat, files, messages });
    showChatAddress(chat);
    changeList(list);
    return data;
  }
  function openChat(chat) {
    work(async () => {
      let data;
      try {
        data = apply(await api("open", { chat }));
      } catch (e) {
        if (e.status !== 404) throw e;
        showChatAddress(view.chat);
        setStatus("This chat was deleted or belongs to a different account.");
        return;
      }
      setSelection(data.files.map((f) => f.id));
      setMode("auto");
      setDraft("");
      closeMobile();
    });
  }
  async function getView(fresh = false) {
    return !fresh && view.chat ? view : apply(await api("new"));
  }
  function change(action, data = {}, chat = view.chat) {
    if (action === "confirmDelete") return setModal("delete");
    setModal("");
    work(async () => {
      const result = await api(action, { chat, ...data });
      if (action === "lock") return lock("You’ve signed out.");
      if (["pin", "rename", "delete"].includes(action)) {
        changeList(result.list);
        if (action !== "delete" || chat !== view.chat) return;
        showChatAddress(null);
        setView(empty);
        setDraft("");
        setMode("auto");
        setSelection([]);
        closeMobile();
        return;
      }
      apply(result);
      if (action === "remove") {
        setMode("auto");
        setSelection((s) => s.filter((id) => id !== data.file));
        setRemoving(null);
      }
    });
  }
  function attach(files, kind = "all") {
    if (!files.length || busy) return;
    const fresh = kind === "sample";
    work(async (signal) => {
      const count = fresh ? 0 : view.files.length;
      if (files.length + count > 8)
        throw new Error("Select up to eight files per chat.");
      for (const file of files) {
        if (!file.size || file.size > 64 * 1024 * 1024)
          throw new Error("Choose a non-empty file up to 64 MB.");
        if (!info.formats.includes(file.name.split(".").at(-1).toLowerCase()))
          throw new Error(
            "Unsupported file type. See Settings for supported formats.",
          );
      }
      closeMobile();
      setStatus("Reading files…");
      let current = await getView(fresh);
      const ids = fresh || kind === "scan" ? [] : [...selection];
      if (fresh) {
        setSelection([]);
        setDraft("");
      }
      setMode("auto");
      for (const file of files) {
        setStatus("Reading and indexing " + file.name + "… Large decks may take several minutes.");
        current = apply(await upload(current.chat, file, signal, kind === "scan" ? setStatus : null, preferences.vision || info.models?.find(m => m.vision && m.name === preferences.chat)?.name));
        ids.push(current.added);
        setSelection([...ids]);
      }
      const onlyPhotos =
        ids.length <= 2 &&
        current.files.filter((f) => ids.includes(f.id)).every((f) => f.visual);
      const deck = ids.length === 1 && files.length === 1 && /\.(pptx?|odp)$/i.test(files[0].name);
      const prompts = {
        sample: "What budget did the committee approve for the contract renewal?",
        scan: "Make study notes for every slide, including visual details.",
        doc: deck ? "Make study notes for every slide." : "Summarize the key points and include evidence.",
        photo: info.preview ? "Summarize the text in this image." : "What can you see in this photo?",
      };
      if (prompts[kind]) setDraft(text => text.trim() ? text : prompts[kind]);
      setStatus(
        kind === "scan" ? current.files.at(-1).meta + " · Verify AI descriptions against the slides." :
        info.preview && onlyPhotos ? "Preview uses text recognition only." : "",
      );
      field.current?.focus();
    });
  }
  function toggle(id) {
    setMode("auto");
    setSelection((s) =>
      s.includes(id) ? s.filter((x) => x !== id) : [...s, id],
    );
  }
  function send(retry) {
    const question = (retry?.text ?? draft).trim() || (mode === "notes" ? "Make study notes for every slide." : "");
    if (!question || busy) return;
    const chosenMode = retry?.mode ?? (info.preview ? "extract" : mode);
    const files = chosenMode === "chat" ? [] : retry?.files ?? selected;
    if (files.some((f) => !view.files.some((v) => v.id === f.id)))
      return setStatus(
        "An original file was removed. Select the current files and send a new question.",
      );
    work(async (signal) => {
      const current = await getView();
      if (!retry) setDraft(text => text.trim() === question ? "" : text);
      setPending({
        user: { text: question, files },
        status: "Starting…",
        text: "",
      });
      try {
        const result = await ask(
          {
            chat: current.chat,
            question,
            files: files.map((f) => f.id),
            mode: chosenMode,
            preferences,
          },
          signal,
          (p) => {
            setPending((old) =>
              old
                ? {
                    ...old,
                    user: p.textOnly ? { ...old.user, files: [] } : old.user,
                    status: p.status || old.status,
                    text: old.text + (p.delta || ""),
                  }
                : null,
            );
          },
        );
        setView({
          ...current,
          messages: [...current.messages, ...result.pair],
        });
        changeList(result.list);
        if (!retry) setMode("auto");
      } catch (e) {
        if (!retry) setDraft((previous) => previous || question);
        throw e;
      } finally {
        setPending(null);
      }
    });
  }
  if (!info)
    return (
      <Login
        theme={theme}
        toggleTheme={toggleTheme}
        notice={gate}
        onSignedIn={async () => configure(await connect())}
      />
    );
  return (
    <div
      id="app"
      className={sidebar + (!pending && !view.messages.length ? " empty" : "")}
    >
      <button id="veil" aria-label="Dismiss sidebar" onClick={closeMobile} />
      <Sidebar
        user={info.user}
        items={info.list}
        active={view.chat}
        busy={busy}
        preview={info.preview || info.browser}
        onHide={() => setSidebar("closed")}
        onOpen={openChat}
        onNew={newChat}
        onDialog={showDialog}
        onAction={(action, id) => {
          if (action === "copy") return copyLink(id);
          if (action === "pin") return change(action, {}, id);
          showDialog(action, id);
        }}
        onSample={() =>
          attach(
            [
              new File([example], "committee-notes.txt", {
                type: "text/plain",
              }),
            ],
            "sample",
          )
        }
      />
      <main className={preferences.large ? "large-text" : ""}>
        {preferences.particles && <Particles
          lightMode={theme === "light"}
          clickBurst
          intro
          moveParticlesOnHover
        />}
        <Header
          info={info}
          chatModel={preferences.chat || info.model}
          busy={busy}
          theme={theme}
          toggleTheme={toggleTheme}
          hasMessages={!!view.messages.length}
          onExport={() => download(active.title, view.messages)}
          onDialog={showDialog}
          onMenu={() =>
            setSidebar(matchMedia("(max-width:800px)").matches ? "opened" : "")
          }
        />
        <Thread
          key={view.chat || "start"}
          messages={view.messages}
          pending={pending}
          onRetry={busy ? null : send}
        />
        <Composer
          enterToSend={preferences.enter}
          {...{
            info,
            files: view.files,
            selected,
            mode,
            busy,
            pending,
            draft,
            setDraft,
            setMode,
            status,
            field,
          }}
          onAttach={attach}
          onToggle={toggle}
          onSend={send}
          onStop={() => job.current?.abort()}
          onRemove={(f) => {
            setRemoving(f);
            showDialog("remove");
          }}
        />
        <footer>{info.browser && <><a href={info.repository} target="_blank" rel="noopener noreferrer">Get the full app</a> · </>}Sentinel can make mistakes. Check important details.</footer>
      </main>
      {notice && <div className="chat-notice" role="status">{notice}</div>}
      {modal && (
        <Modal
          key={modal}
          name={modal}
          file={removing}
          dismiss={() => setModal("")}
          {...{ info, busy, toggleTheme, theme, preferences }}
          onSave={value => {
            setPreferences(value);
            return savePreferences(info.user.id, value);
          }}
          active={dialogChat}
          onCopy={() => copyLink(dialogChat.id)}
          change={(action, data) => change(action, data, target ?? view.chat)}
          refresh={async () => {
            let next;
            await work(async () => {
              next = await api("state", {}, {headers: {"X-Refresh-Models":"1"}});
              configure(next);
            });
            return next;
          }}
        />
      )}
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
