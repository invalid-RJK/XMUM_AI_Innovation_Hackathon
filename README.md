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

## Technical approach: from data to final answer
1. **Ingest.** An admin uploads a syllabus (DOCX/PDF). Claude (structured output) or a rule-based parser turns the text into a structured course: weeks, topics, due items (quizzes, tests, assignments, project, exams) and hours. Code validates the result, redacts saved text, and an admin reviews it before saving.
2. **Survey design.** Creating an inquiry builds a question set in two parts: timetable/time management and course difficulty. Claude drafts the context questions; code always adds the scored items (`week_load`, `overall_load`, `topic_difficulty`, `course_difficulty`). An admin approves before launch.
3. **Collection.** Only lecturers are surveyed, one answer per account. Responses are stored with a group tag only, never an identity. Groups below a minimum size are suppressed, so small groups can't be singled out.
4. **Overload trigger (deterministic).** When an inquiry closes (admin action, a page load after the deadline, or the daily cron), plain code averages the load ratings per week and flags overloaded weeks. The LLM has no say in this decision.
5. **Analysis.** Claude Haiku groups the sanitized comments into themes per week. It sees aggregates and cleaned comments only, never respondent rows. Example quotes are picked by code. Without Claude, keyword/regex themes are used.
6. **Proposal.** Claude Sonnet runs a tool-use loop (`get_syllabus`, `get_aggregates`, `suggest_targets`, `move_item`, `undo_last_move`, `validate_schedule`, `finish_proposal`). Our code executes every tool. The schedule validator rejects and rolls back any move that touches a fixed exam, shifts more than 2 weeks, lands on a holiday, the first or last week, or breaks the workload cap. Errors go back to Claude so it can retry. If Claude fails, a rule-based proposer produces the moves.
7. **Topic plan and assessment plan.** If the survey shows hard topics, Claude proposes which topics each week teaches (hard topics get two weeks). `check_allocation` requires every topic kept, in order, moved at most one week. A dated assessment plan (scope, exam topics, project topics) follows; weeks and dates come from code.
8. **Save and audit.** The result is stored as a `ScheduleProposal` with status PROPOSED, an audit record (actor `agent:claude` or `agent:rule-based`), and one `LlmCall` row per Claude request (prompt, output, tokens, duration).
9. **Human approval.** Only people change the status: admin submits, then lecturer, head of department and registrar approve, request revision or reject. Reviewers' comments can trigger a revision with the agent (steps 6-7 again, same checks).
10. **Final answer.** The approved syllabus is exported as DOCX/PDF. Course Assessments (questions, model answers, marking criteria) are drafted per assessment, checked so marks add up, and approved by the head of department.

**Safeguards across every Claude step**
- *Fallback:* every step has a rule-based version, so the app works with no key and after any API error, timeout, refusal or invalid output.
- *Validated output:* structured outputs must match a Pydantic schema, and code re-checks the content (weeks, counts, figures quoted in rationales).
- *Prompt-injection guard:* untrusted text is neutralized before it enters a prompt, wrapped in tags, and model text is cleaned before it is saved or shown. System prompts carry an untrusted-data rule.
- *Time budget:* one shared budget per pipeline keeps the work inside the Vercel function limit.
- *No database writes between Claude calls*, and rows are re-checked after slow steps in case a person edited them meanwhile.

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
