import { useEffect, useState } from "react";
import "./App.css";

type Health = "checking" | "ok" | "error";

export default function App() {
  const [health, setHealth] = useState<Health>("checking");

  useEffect(() => {
    const id = window.setTimeout(() => setHealth("ok"), 400);
    return () => window.clearTimeout(id);
  }, []);

  return (
    <div className="app">
      <header className="hero">
        <div className="hero__sky" aria-hidden="true" />
        <div className="hero__horizon" aria-hidden="true" />
        <div className="hero__content">
          <p className="brand">
            Harbor<span>.</span>
          </p>
          <h1 className="hero__headline">Your first Cloud Agents project</h1>
          <p className="hero__lede">
            A tiny React starter you can push to GitHub and open from a Mac,
            phone, or the Cursor web agents dashboard.
          </p>
          <div className="hero__actions">
            <a className="btn btn--primary" href="#setup">
              See setup steps
            </a>
            <a
              className="btn btn--ghost"
              href="https://cursor.com/agents"
              target="_blank"
              rel="noreferrer"
            >
              Open Cloud Agents
            </a>
          </div>
          <p className="status" role="status">
            Dev environment:{" "}
            <strong>
              {health === "checking" && "checking…"}
              {health === "ok" && "running"}
              {health === "error" && "needs attention"}
            </strong>
          </p>
        </div>
      </header>

      <section className="setup" id="setup">
        <div className="setup__inner">
          <h2>Get this on every device</h2>
          <p>
            Cloud Agents clone from GitHub into a remote VM — your Windows PC
            does not need to stay online.
          </p>
          <ol className="steps">
            <li>
              <div>
                <h3>Push this repo to GitHub</h3>
                <p>
                  Create a GitHub repository, then commit and push from this
                  folder. Cloud Agents need the code on GitHub, not only on
                  disk.
                </p>
              </div>
            </li>
            <li>
              <div>
                <h3>Connect GitHub in Cursor</h3>
                <p>
                  At cursor.com/dashboard/integrations, connect GitHub and grant
                  access to this repository.
                </p>
              </div>
            </li>
            <li>
              <div>
                <h3>Save a Cloud environment</h3>
                <p>
                  Use agent-driven setup (or the committed{" "}
                  <code>.cursor/environment.json</code>) so installs like{" "}
                  <code>npm install</code> are ready on every run.
                </p>
              </div>
            </li>
            <li>
              <div>
                <h3>Start an agent anywhere</h3>
                <p>
                  From a Mac (Cloud mode), phone (Cursor iOS / agents PWA), or
                  cursor.com/agents — same account, same repo.
                </p>
              </div>
            </li>
          </ol>
        </div>
      </section>

      <footer className="footer">
        Harbor demo · Vite + React · ready for Cursor Cloud Agents
      </footer>
    </div>
  );
}
