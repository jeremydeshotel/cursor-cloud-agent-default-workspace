# Harbor

A small Vite + React demo used as a **first Cursor Cloud Agents project**.

Push this repo to GitHub once, then start Cloud Agents from a Mac, phone, or [cursor.com/agents](https://cursor.com/agents) — the agent clones the repo in the cloud, so your Windows machine does not need to stay on.

## Local development

```bash
npm install
npm run dev
```

Open the URL Vite prints (usually `http://localhost:5173`).

```bash
npm run build   # typecheck + production build
```

## Cloud Agents checklist

1. **Push to GitHub** — create a repo, commit, and push this folder.
2. **Connect GitHub** — [Integrations](https://cursor.com/dashboard/integrations) → grant Cursor access to the repo.
3. **Environment** — [Cloud Agents → Environments](https://cursor.com/dashboard/cloud-agents#environments). Use agent-driven setup, or rely on `.cursor/environment.json` (`npm install` + `npm run dev`).
4. **Run anywhere** — same Cursor account on [Web](https://cursor.com/agents), Mac desktop (Cloud mode), or phone ([iOS app](https://apps.apple.com/app/cursor/id6767085653) / agents PWA).

Docs: [Cloud Agents](https://cursor.com/docs/cloud-agent.md) · [Setup](https://cursor.com/docs/cloud-agent/setup.md) · [Mobile](https://cursor.com/docs/cloud-agent/mobile.md)

## Scripts

| Command        | Purpose              |
| -------------- | -------------------- |
| `npm run dev`  | Local Vite dev server |
| `npm run build`| Typecheck + build    |
| `npm run preview` | Preview production build |
| `npm run lint` | Lint with oxlint     |
