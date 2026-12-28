import { useEffect, useState } from "react";
import {
  ArrowRight, ArrowLeft, ChevronLeft, ChevronRight, Eye, EyeOff, LockKeyhole,
  Mail, Moon, Sun, UserRound, KeyRound, Clipboard, Check, LoaderCircle,
  CircleAlert, Pause, Play, ShieldCheck,
} from "lucide-react";
import Mark from "./Mark";
import Particles from "./Particles";
import { api, setupKey } from "./api";

const effects = [
  ["hero", "Bloom & Orbit"],
  ["vortex", "Torus Vortex"],
  ["ripple", "Harmonic Ripple"],
];

export function Artwork() {
  const [effect, setEffect] = useState(0);
  const [paused, setPaused] = useState(false);
  const [mode, label] = effects[effect];
  function step(delta) {
    setPaused(false);
    setEffect((i) => (i + delta + effects.length) % effects.length);
  }
  return (
    <section className={"auth-art" + (paused ? " paused" : "")} data-particles aria-label="Sentinel artwork">
      <Particles particleCount={370} particleBaseSize={91} glow={0.84} paused={paused} />
      <div className="auth-brand"><Mark />Sentinel</div>
      <div className="orbit-scene" aria-hidden="true">
        <div className="orbit outer"><i /><i /></div>
        <div className="orbit inner"><i /></div>
        <div className="orbit ticks" />
        <Mark mode={mode} key={mode} paused={paused} />
      </div>
      <div className="art-controls">
        <button type="button" className="icon" aria-label="Previous logo effect" onClick={() => step(-1)}>
          <ChevronLeft />
        </button>
        <span aria-live="polite">{label}</span>
        <button type="button" className="icon" aria-label="Next logo effect" onClick={() => step(1)}>
          <ChevronRight />
        </button>
      </div>
      <button type="button" className="icon pause-art" aria-label={paused ? "Play animation" : "Pause animation"}
        onClick={() => setPaused(!paused)}>
        {paused ? <Play /> : <Pause />}
      </button>
    </section>
  );
}

function Field({ icon: Icon, label, id, secret, hint, ...props }) {
  const [shown, setShown] = useState(false);
  const [caps, setCaps] = useState(false);
  const capsCheck = (e) => setCaps(secret && e.getModifierState("CapsLock"));
  return (
    <div className="auth-field">
      <label htmlFor={id}>{label}</label>
      <div className="auth-input">
        <Icon aria-hidden="true" />
        <input id={id} name={id} required type={secret && !shown ? "password" : "text"}
          onKeyUp={capsCheck} onKeyDown={capsCheck} onBlur={() => setCaps(false)}
          aria-describedby={hint ? id + "-hint" : undefined} {...props} />
        {secret && (
          <button className="icon" type="button" aria-label={(shown ? "Hide " : "Show ") + label.toLowerCase()}
            aria-pressed={shown} onClick={() => setShown(!shown)}>
            {shown ? <EyeOff /> : <Eye />}
          </button>
        )}
      </div>
      {hint && <small id={id + "-hint"}>{hint}</small>}
      {caps && <small role="status">Caps Lock is on.</small>}
    </div>
  );
}

function Recovery({ code, reset, onContinue }) {
  const [copied, setCopied] = useState(false);
  const [saved, setSaved] = useState(false);
  const [help, setHelp] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      setHelp("Select the code and copy it manually.");
    }
  }
  return (
    <div className="auth-form recovery">
      <h1>Save your recovery code</h1>
      <p>{reset ? "Your password has changed. This replaces your old code." : "Your account is ready."} Store this code in a password manager. You’ll need it to reset your password on this device.</p>
      <div className="backup-key">
        <code>{code}</code>
        <button type="button" onClick={copy}>{copied ? <Check /> : <Clipboard />}{copied ? "Copied" : "Copy code"}</button>
      </div>
      {help && <p role="status">{help}</p>}
      <label className="auth-check">
        <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
        I’ve saved my recovery code
      </label>
      <button type="button" className="auth-submit" disabled={!saved} onClick={onContinue}>
        {reset ? "Back to sign in" : "Open workspace"}<ArrowRight />
      </button>
    </div>
  );
}

const pages = {
  login: ["Welcome back", "Sign in to your Sentinel workspace.", "Sign in"],
  register: ["Create account", "Set up your private workspace on this device.", "Create account"],
  reset: ["Reset password", "Use the recovery code you saved when you created your account.", "Reset password"],
};

export default function Login({ theme, toggleTheme, notice, onSignedIn }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [code, setCode] = useState("");
  const [hideNotice, setHideNotice] = useState(false);
  const [title, intro, action] = pages[mode];
  const login = mode === "login";
  const reset = mode === "reset";
  const length = [...password].length;
  useEffect(() => {
    document.title = "Sentinel · " + (code ? "Recovery code" : action);
    return () => { document.title = "Sentinel · Private chat"; };
  }, [code, action]);

  function switchPage(next) {
    setHideNotice(true);
    setMode(next);
    setMessage("");
    setPassword("");
    setCode("");
  }
  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    const form = new FormData(e.currentTarget);
    setHideNotice(true);
    setMessage("");
    if (!login && (length < 15 || !password.trim()))
      return setMessage("Use at least 15 characters for your password.");
    if (!login && password !== form.get("confirmation"))
      return setMessage("Passwords don’t match. Please check both fields.");
    setBusy(true);
    try {
      const result = await api("auth/" + mode, {
        email, password,
        name: form.get("display-name"),
        remember: form.has("remember"),
        code: form.get("recovery-code"),
        setupKey: mode === "register" ? setupKey : undefined,
      });
      if (login) await onSignedIn();
      else {
        setPassword("");
        setCode(result.recoveryCode);
      }
    } catch (err) {
      setMessage(err.status ? err.message : "Couldn't connect to Sentinel. Check that it’s running and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <Artwork />
      <section className="auth-panel" aria-label="Account access">
        <button type="button" className="icon auth-theme" onClick={toggleTheme}
          aria-label={theme === "dark" ? "Use light theme" : "Use dark theme"}>
          {theme === "dark" ? <Sun /> : <Moon />}
        </button>
        {code ? (
          <Recovery code={code} reset={reset} onContinue={async () => {
            switchPage("login");
            if (!reset) {
              try { await onSignedIn(); }
              catch { setMessage("Account created. Please sign in to continue."); }
            }
          }} />
        ) : (
          <form className={"auth-form " + mode} onSubmit={submit} key={mode} method="post">
            <h1>{title}</h1>
            <p>{intro}</p>
            {!hideNotice && notice && <div id="unlock" role="status">{notice}</div>}
            <fieldset disabled={busy}>
              {mode === "register" &&
                <Field icon={UserRound} id="display-name" label="Name" autoComplete="name"
                  placeholder="Your name" maxLength={80} />}
              <Field icon={Mail} id="email" label="Email address" type="email" value={email}
                autoComplete="username" placeholder="you@example.com" maxLength={254}
                autoCapitalize="none" spellCheck={false} onChange={(e) => setEmail(e.target.value)} />
              {reset &&
                <Field icon={KeyRound} id="recovery-code" label="Recovery code" placeholder="Enter your saved code"
                  maxLength={80} autoComplete="off" spellCheck={false} />}
              <Field icon={LockKeyhole} id="password" label={reset ? "New password" : "Password"}
                secret autoComplete={login ? "current-password" : "new-password"}
                maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)}
                placeholder={login ? "Enter your password" : "Enter a passphrase"}
                hint={!login && (length >= 15 ? "✓ Minimum length met" : "Use at least 15 characters.")} />
              {!login &&
                <Field icon={LockKeyhole} id="confirmation" label="Confirm password" secret
                  autoComplete="new-password" maxLength={128} placeholder="Repeat your password" />}
              {login &&
                <div className="auth-options">
                  <label className="auth-check">
                    <input type="checkbox" name="remember" />Remember me
                  </label>
                  <button type="button" className="auth-link" onClick={() => switchPage("reset")}>
                    Forgot password?
                  </button>
                </div>}
              {message && <div className="auth-error" role="alert"><CircleAlert />{message}</div>}
              <button className="auth-submit" type="submit" disabled={notice === null || busy}>
                {busy ? <><LoaderCircle className="working" />Please wait…</> : <>{action}<ArrowRight /></>}
              </button>
            </fieldset>
            <div className="auth-switch">
              {reset ? (
                <button type="button" className="auth-link" disabled={busy} onClick={() => switchPage("login")}>
                  <ArrowLeft /> Back to sign in
                </button>
              ) : (
                <>
                  {login ? "Don’t have an account?" : "Already have an account?"}
                  <button type="button" className="auth-link" disabled={busy}
                    onClick={() => switchPage(login ? "register" : "login")}>
                    {login ? "Create account" : "Sign in"}
                  </button>
                </>
              )}
            </div>
          </form>
        )}
        <div className="auth-privacy"><ShieldCheck />Your data stays on this device</div>
      </section>
    </main>
  );
}
