# web/

React 18 + Vite + TypeScript (strict) + Tailwind + React Router + TanStack Query + Recharts + zod.
Vitest + React Testing Library, ESLint + Prettier.

## Run

```bash
# whole stack (gateway + ml-service + postgres + web on http://localhost:3000)
cd .. && make up && docker compose -f infra/docker-compose.yml --env-file .env up -d --build web

# or develop against a running gateway (proxies /api -> localhost:8080)
npm install
npm run dev            # http://127.0.0.1:5173
```

Checks: `npm run build`, `npm test`, `npm run lint`, `npm run format:check`.
`npm run gen:api` regenerates `src/api/schema.d.ts` from the gateway's `/v3/api-docs`.

## What is built

- Login with in-memory access/refresh tokens; a 401 triggers one silent refresh, and a failed
  refresh clears the session.
- Appraiser console (`/appraisals`): check-digit validated VIN entry, recent appraisals, alert inbox.
- Vehicle appraisal (`/vehicles/:vin`): SoH card with CI90/LCB and evidence tiers, SHAP +
  evidence-weight panel, forecast band with warranty floor/end markers, offer waterfall with the
  Evidence Bonus ladder, route reasons, flags with plain-language tooltips, certificate (MANAGER+)
  and customer-link actions, and an evidence upload drawer that re-appraises.
- Service Lane / Dashboard / Orchestration / Admin routes render a placeholder until their phases.

Tokens are deliberately memory-only, so reloading the page asks you to sign in again.

## Environment

`VITE_DEMO_MODE=true` (build arg from `DEMO_MODE`) shows the "SYNTHETIC DATA" badge. The browser
only talks to its own origin: the dev server and nginx both proxy `/api` to the gateway, so no CORS
is involved in the browser and the production CSP stays at `self`.
