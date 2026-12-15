# MomosaAI

Collects anonymous workload feedback from lecturers, detects overloaded weeks, and **proposes** a rebalanced syllabus. People approve every change (lecturer -> head of department -> registrar); the agent never applies anything by itself.

**Live:** https://momosaai.vercel.app

## Summary
Lecturers answer short anonymous surveys about a course's workload and difficulty. Code (not the AI) finds the overloaded weeks, then the agent drafts a revised syllabus: moved deadlines, a topic plan and assessment details. The proposal goes through lecturer, head of department and registrar approval. The agent only proposes; people decide.

## Tech stack
- **Backend:** Python, FastAPI, SQLModel (SQLite locally, Neon Postgres when deployed), python-docx / pdfplumber / fpdf2 for documents
- **Frontend:** React 19, TypeScript, Vite, React Router
- **AI:** Anthropic Claude (Sonnet for drafting, Haiku for comment clustering) with a rule-based fallback for every step
- **Hosting:** Vercel (functions + static frontend), Neon Postgres, private Vercel Blob storage

## Architecture
```
React SPA (src/frontend)  --/api-->  FastAPI (src/backend/app)
                                       api/       routes, auth, serializers
                                       services/  ingest -> survey -> collection -> trigger (deterministic)
                                                  -> lifecycle (close flow) -> analysis -> proposal
                                                  assessments, workflow (approvals), export, storage
                                       services/llm/  Claude client, prompt guard, per-step agents
                                       models/    SQLModel tables     core/  config, database
                                     SQLite / Neon Postgres, Vercel Blob
```
Flow: admin uploads a syllabus (Claude or rule-based parser) -> survey questions are drafted and approved -> lecturers answer anonymously -> on close, code detects overload -> Claude analyses comments and proposes moves, topic plan and assessments, with every move validated by code -> approval by lecturer, head and registrar -> export (DOCX/PDF). All Claude requests are logged and its output is sanitised.

## Run locally
```
cd src/backend && python3 -m venv .venv && ./.venv/bin/pip install -r requirements-dev.txt
./.venv/bin/uvicorn app.main:app --port 8000
cd src/frontend && npm install && npm run dev      # http://localhost:5173
```
Demo staff accounts (local only, password `demo1234`): admin@uni.edu, lecturer@uni.edu, head@uni.edu, registrar@uni.edu.

Tests: `cd src/backend && ./.venv/bin/python -m pytest -q` (they never call the real Claude API).

## The AI agent (Claude)
Without an API key every step uses a rule-based version, so the app works as-is. To switch Claude on, give the backend credentials and restart it:
```
ant auth login        # or: export ANTHROPIC_API_KEY=...   (and LA_LLM=on when using `ant auth login`)
cd src/backend && ./.venv/bin/python -m app.services.llm     # one small test request; prints what Claude drafted
```
Claude then reads uploaded syllabi, drafts the context questions of each survey's two parts (1: timetable and managing time around assessments; 2: how hard the course itself is; an admin edits and approves them before launch), groups comments into themes (Claude Haiku), drafts the deadline moves (Claude Sonnet, tool use), proposes the weekly topics from the difficulty ratings (hard topics get more teaching time), and writes the assessment details of the proposed syllabus (scope of each quiz, midterm and final exam, exam topics, assignment topics, proposed final-project topics). Code still makes the overload decision and checks every move against the schedule rules; if Claude fails or refuses, the rule-based version is used. On the Course Assessments page, Claude also writes the questions, model answers and marking criteria of each course's assessments. Every request and answer is logged (`GET /api/proposals/{id}/llm-calls`, admins only).

## Who sees what
| Role | Can do |
|---|---|
| Admin | Upload proposed syllabi and prepare each course's assessments (questions, answers, criteria, marks), create inquiries, edit and approve survey questions, launch and close inquiries, edit, revise with the agent and submit proposals, export |
| Head of department, registrar | Head of department: approve course assessments or request changes (registrars see approved ones only). Both: view open inquiries; under Shared Plans, approve, request revision or reject closed inquiries' plans at their stage; export |
| Lecturer | Answer open surveys (once each, anonymously); review proposals at the lecturer stage on the Plan Review page: choose participants, decide, and send them the reviewed plan (inside the portal, under Shared Plans) |
