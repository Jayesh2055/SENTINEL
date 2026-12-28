import { useEffect, useRef, useState } from "react";
import {
  PanelLeft,
  SquarePen,
  Search,
  ChevronRight,
  Settings,
  UserRound,
  LogOut,
  Pin,
  PinOff,
  Trash2,
  X,
  FileText,
  ChevronDown,
  Moon,
  Sun,
  Download,
  Ellipsis,
  Copy,
  ShieldCheck,
  FolderOpen,
  Check,
  MessageSquare,
  Pencil,
} from "lucide-react";

import Mark from "./Mark";
import Preferences from "./Preferences";
import { chatLink } from "./api";
export { Mark };
export function Icon({ label, children, ...props }) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      className="icon"
      {...props}
    >
      {children}
    </button>
  );
}
function ChatMenu({ chat, anchor, close, onAction }) {
  const menu = useRef(null);
  const box = anchor.getBoundingClientRect();
  const width = Math.min(224, window.innerWidth - 20);
  const left = Math.max(10, Math.min(box.left, window.innerWidth - width - 10));
  const position = box.bottom + 207 < window.innerHeight
    ? { top: box.bottom + 4 }
    : { bottom: Math.max(8, Math.min(window.innerHeight - 207, window.innerHeight - box.top + 4)) };
  useEffect(() => {
    const panel = menu.current;
    panel.querySelector("button")?.focus({ preventScroll: true });
    function outside(e) {
      if (!panel.contains(e.target) && !anchor.contains(e.target)) close();
    }
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    window.addEventListener("resize", close);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      window.removeEventListener("resize", close);
    };
  }, []);
  function dismiss() {
    close();
    anchor.focus({ preventScroll: true });
  }
  function keys(event) {
    if (event.key === "Escape") {
      event.preventDefault();
      dismiss();
    } else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      const buttons = [...menu.current.querySelectorAll("button")];
      const step = event.key === "ArrowDown" ? 1 : -1;
      const index = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1
        : (buttons.indexOf(document.activeElement) + step + buttons.length) % buttons.length;
      buttons[index].focus();
    }
  }
  const actions = [
    ["pin", chat.pin ? "Unpin" : "Pin", chat.pin ? PinOff : Pin],
    ["rename", "Rename", Pencil],
    ["copy", "Copy link", Copy],
    ["delete", "Delete", Trash2],
  ];
  return (
    <div role="menu" aria-label={"Actions for " + chat.title} ref={menu}
      className="chat-menu" style={{ ...position, left, width }} onKeyDown={keys}>
      {actions.map(([action, label, Symbol]) => (
        <button key={action} role="menuitem" type="button" tabIndex={-1}
          className={action === "delete" ? "destructive" : undefined}
          onClick={() => { dismiss(); onAction(action, chat.id); }}>
          <Symbol />{label}
        </button>
      ))}
    </div>
  );
}

export function Sidebar({
  user,
  items,
  active,
  busy,
  preview,
  onHide,
  onNew,
  onOpen,
  onDialog,
  onSample,
  onAction,
}) {
  const [menu, setMenu] = useState(null);
  const closeMenu = () => setMenu(null);
  const [query, setQuery] = useState("");
  const filtered = items.filter((c) =>
    c.title.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const sections = [
    ["Pinned", filtered.filter((c) => c.pin)],
    ["Recent chats", filtered.filter((c) => !c.pin)],
  ];
  return (
    <aside>
      <div className="brand">
        <Mark />
        Sentinel
        <Icon id="collapse" label="Hide sidebar" onClick={onHide}>
          <PanelLeft />
        </Icon>
      </div>
      <button
        id="new"
        disabled={busy}
        onClick={() => {
          setQuery("");
          onNew();
        }}
      >
        <SquarePen />
        New chat
        <kbd>{/Mac|iPhone/.test(navigator.platform) ? "⌘ K" : "Ctrl K"}</kbd>
      </button>
      <label className="search">
        <Search />
        <input
          id="search"
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search chats"
          aria-label="Search chat titles"
        />
      </label>
      <nav id="history" aria-label="Chat history" onScroll={closeMenu}>
        {!filtered.length && (
          <>
            <h3>Recent chats</h3>
            <p>
              {query
                ? "No matching conversations."
                : "Saved chats appear here."}
            </p>
          </>
        )}
        {sections.map(([heading, group]) =>
          group.length ? (
            <section key={heading}>
              <h3>{heading}</h3>
              {group.map((c) => (
                <div key={c.id} className={"chat-row" + (c.id === active ? " current" : "") + (c.id === menu?.chat.id ? " choosing" : "")}
                  onContextMenu={e => {
                    if (busy) return;
                    e.preventDefault();
                    setMenu({ chat: c, anchor: e.currentTarget.querySelector(".chat-actions") });
                  }}>
                  <button
                    title={c.title}
                    className="chat-open"
                    aria-current={c.id === active ? "page" : undefined}
                    disabled={busy}
                    onClick={() => onOpen(c.id)}
                  >
                    {c.pin ? <Pin /> : <MessageSquare />}
                    <span>{c.title}</span>
                  </button>
                  <button className="chat-actions" type="button" title="Chat options"
                    aria-label={"Options for " + c.title} aria-haspopup="menu"
                    aria-expanded={menu?.chat.id === c.id} disabled={busy}
                    onClick={e => setMenu(menu?.chat.id === c.id ? null : { chat: c, anchor: e.currentTarget })}>
                    <Ellipsis />
                  </button>
                </div>
              ))}
            </section>
          ) : null,
        )}
      </nav>
      {menu && !busy && <ChatMenu key={menu.chat.id} {...menu} close={closeMenu} onAction={onAction} />}
      <button id="example" onClick={onSample} disabled={busy}>
        <FileText />
        Try sample notes
      </button>
      <button id="settings" onClick={() => onDialog("settings")}>
        <Settings />
        Settings
        <ChevronRight />
      </button>
      <div className="profile">
        <span className="avatar">
          <UserRound />
        </span>
        <div className="profile-name">
          <span title={user.name}>{user.name}</span>
          <small title={user.email}>{user.email}</small>
        </div>
        {preview ? (
          <Icon label="About this preview" onClick={() => onDialog("settings")}>
            <ShieldCheck />
          </Icon>
        ) : (
          <Icon
            id="lock"
            label="Sign out"
            disabled={busy}
            onClick={() => onDialog("lock")}
          >
            <LogOut />
          </Icon>
        )}
      </div>
    </aside>
  );
}
export function Header({
  info,
  chatModel,
  busy,
  theme,
  toggleTheme,
  hasMessages,
  onExport,
  onDialog,
  onMenu,
}) {
  return (
    <header>
      <Icon id="menu" label="Show sidebar" onClick={onMenu}>
        <PanelLeft />
      </Icon>
      <button id="model" title="Model settings" onClick={() => onDialog("settings")}>
        <b>Sentinel</b>
        <span id="engine">{info.chatReady ? chatModel : "Model offline"}</span>
        <ChevronDown />
      </button>
      <div className="grow" />
      <Icon
        id="theme"
        label={theme === "dark" ? "Use light theme" : "Use dark theme"}
        onClick={toggleTheme}
      >
        {theme === "dark" ? <Sun /> : <Moon />}
      </Icon>
      {hasMessages && (
        <Icon
          id="export"
          label="Export conversation"
          disabled={busy}
          onClick={onExport}
        >
          <Download />
        </Icon>
      )}
      <Icon
        label="Chat options"
        id="more"
        onClick={() => onDialog("options")}
        disabled={busy}
      >
        <Ellipsis />
      </Icon>
    </header>
  );
}

const titles = {
  settings: "Settings",
  options: "Chat options",
  rename: "Rename chat",
  link: "Copy private link",
  delete: "Delete conversation?",
  remove: "Remove attachment?",
  lock: "Sign out of Sentinel?",
};
export function Modal({
  name,
  dismiss,
  change,
  onCopy,
  active,
  info,
  file,
  busy,
  toggleTheme,
  theme,
  preferences,
  onSave,
  refresh,
}) {
  const dialog = useRef(null);
  const [title, setTitle] = useState(active?.title || "");
  useEffect(() => {
    dialog.current.showModal();
    if (name === "rename" || name === "link") {
      const field = dialog.current.querySelector("input");
      field.focus();
      field.select();
    }
  }, []);
  return (
    <dialog
      ref={dialog}
      className={name === "settings" ? "settings-dialog" : undefined}
      aria-labelledby="title"
      onCancel={dismiss}
      onClick={(e) => {
        if (e.target === dialog.current) dismiss();
      }}
    >
      <div onClick={(e) => e.stopPropagation()}>
        <div className="bar">
          <b id="title">{titles[name]}</b>
          <Icon id="close" label="Close dialog" onClick={dismiss}>
            <X />
          </Icon>
        </div>
        {name === "settings" && <Preferences {...{info, busy, toggleTheme, theme, preferences, onSave, refresh}} />}
        <div id="details">
          {(name === "options" || name === "rename") &&
            (active ? (
              <>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    change("rename", { title });
                  }}
                >
                  <input
                    id="title-input"
                    aria-label="Chat title"
                    maxLength={100}
                    required
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                  />
                  <button type="submit" disabled={!title.trim() || busy}>
                    <Pencil />
                    Rename
                  </button>
                </form>
                {name === "options" && <>
                <button disabled={busy} onClick={() => change("pin")}>
                  {active.pin ? (
                    <>
                      <PinOff />
                      Unpin
                    </>
                  ) : (
                    <>
                      <Pin />
                      Pin chat
                    </>
                  )}
                </button>
                <button disabled={busy} onClick={onCopy}><Copy />Copy link</button>
                <button disabled={busy} onClick={() => change("confirmDelete")}>
                  <Trash2 />
                  Delete chat
                </button>
                </>}
              </>
            ) : (
              <>
                <p>
                  Send a message or attach a file to start a saved conversation.
                  You can then rename, pin, export or delete it.
                </p>
                <button onClick={dismiss}>
                  <Check />
                  Got it
                </button>
              </>
            ))}
          {name === "link" && active && (
            <>
              <p>{info.browser ? "This link opens the saved chat in this browser profile only." : "Copy this link to open the chat on this computer while signed in to your account."}</p>
              <input aria-label="Private chat link" readOnly value={chatLink(active.id)} onFocus={e => e.target.select()} />
            </>
          )}
          {name === "delete" && (
            <>
              <p>
                Delete “{active?.title}” and its files from this workspace? This
                cannot be undone.
              </p>
              <button disabled={busy} onClick={() => change("delete")}>
                <Trash2 />
                Delete permanently
              </button>
            </>
          )}
          {name === "remove" && (
            <>
              <p>
                Remove {file?.name} from this chat? Saved replies and citations
                will remain.
              </p>
              <button
                disabled={busy}
                onClick={() => change("remove", { file: file.id })}
              >
                <FolderOpen />
                Remove file
              </button>
            </>
          )}
          {name === "lock" && (
            <>
              <p>Your chats will be here when you sign back in.</p>
              <button disabled={busy} onClick={() => change("lock")}>
                <LogOut />
                Sign out
              </button>
            </>
          )}
        </div>
      </div>
    </dialog>
  );
}
