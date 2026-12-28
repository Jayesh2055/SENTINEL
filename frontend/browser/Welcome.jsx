import { ArrowRight, ExternalLink, Moon, Sun, ShieldCheck } from "lucide-react";
import { Artwork } from "../src/Login";
import { enter, repository } from "./api";

export default function Welcome({ theme, toggleTheme, onSignedIn, notice }) {
  return (
    <main className="auth-page">
      <Artwork />
      <section className="auth-panel" aria-label="Browser edition">
        <button type="button" className="icon auth-theme" onClick={toggleTheme}
          aria-label={theme === "dark" ? "Use light theme" : "Use dark theme"}>
          {theme === "dark" ? <Sun /> : <Moon />}
        </button>
        <div className="auth-form browser-intro">
          <small>SENTINEL &nbsp; / &nbsp; BROWSER EDITION</small>
          <h1>Explore your notes.</h1>
          <p>Ask questions about a PDF, presentation or text file. See the exact passages behind each answer.</p>
          <button className="auth-submit" type="button" onClick={() => {
            enter();
            onSignedIn();
          }}>Open workspace <ArrowRight /></button>
          <p className="browser-info">File search works immediately. AI chat runs on your device after an optional download of about 530 MB. Chats and extracted text are saved in this browser.</p>
          <a href={repository} target="_blank" rel="noopener noreferrer"><ExternalLink size={17} />Get the full app on GitHub</a>
          {notice && <p role="alert">{notice}</p>}
        </div>
        <div className="auth-privacy"><ShieldCheck />No password or API key needed</div>
      </section>
    </main>
  );
}
