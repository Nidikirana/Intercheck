# Prompts for Antigravity

## ML/backend agent (first conversation; Planning mode)
Read AGENTS.md and STAGES.md in this workspace and follow AGENTS.md strictly. Do Stage 1 and Stage 2 only. Show me an implementation plan first and wait for my approval. Do not modify anything in data/raw/. Stop after Stage 2 and wait for me to say "continue".

## Frontend agent (second conversation; Planning mode)
Read FRONTEND.md and AGENTS.md (especially the wording rules). Build the frontend in frontend/ only, using React + Vite + Tailwind + Recharts, against a mock API that matches the contract in FRONTEND.md. Do not touch src/, scripts/, api/ or data/. Do Stage F1 and F2 only. Show me the plan first. After building, run the app, open it in the browser, test the Check page flow, and show me screenshots. Stop and wait for me to say "continue".

## Later frontend prompts
- "Continue with Stage F3 (Evidence page with charts)."
- "Continue with Stage F4 (About page, accessibility, responsive, empty/loading/error states)."
- "Do Stage F5: switch from the mock API to the real API at http://localhost:8000, then test five sample prescriptions end to end and report any mismatch with the contract."

## Later backend prompts
Use "continue" for each stage in STAGES.md. For Stage 12, say: "Do Stage 12: build the FastAPI service in api/ that exactly matches the API contract in FRONTEND.md, with CORS enabled for http://localhost:5173, and tests."
