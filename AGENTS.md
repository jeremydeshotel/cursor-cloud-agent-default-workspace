# Harbor — agent notes

Demo React app for learning Cursor Cloud Agents.

## Cursor Cloud specific instructions

- Install: `npm install`
- Dev server: `npm run dev -- --host 0.0.0.0 --port 5173`
- Production build check: `npm run build`
- Stack: Vite 8 + React 19 + TypeScript
- No secrets or env files required for local/demo runs
- Prefer small, focused UI changes under `src/`

## Project layout

- `src/App.tsx` — main page
- `src/App.css` / `src/index.css` — styles
- `.cursor/environment.json` — Cloud Agent install/start hints
