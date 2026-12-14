# MomosaAI

Collects anonymous workload feedback from students and lecturers, detects overloaded weeks, and **proposes** a rebalanced syllabus. People approve every change (lecturer -> head of department -> registrar); the agent never applies anything by itself.

**Live:** https://momosaai.vercel.app (students open https://momosaai.vercel.app/surveys)

## Run locally
```
cd src/backend && python3 -m venv .venv && ./.venv/bin/pip install -r requirements-dev.txt
./.venv/bin/uvicorn app.main:app --port 8000
cd src/frontend && npm install && npm run dev      # http://localhost:5173
```
Demo staff accounts (local only, password `demo1234`): admin@uni.edu, lecturer@uni.edu, head@uni.edu, registrar@uni.edu. Students don't sign in: they open http://localhost:5173/surveys.

Tests: `cd src/backend && ./.venv/bin/python -m pytest -q` (they never call the real Claude API).

## The AI agent (Claude)
Without an API key every step uses a rule-based version, so the app works as-is. To switch Claude on, give the backend credentials and restart it:
```
ant auth login        # or: export ANTHROPIC_API_KEY=...   (and LA_LLM=on when using `ant auth login`)
cd src/backend && ./.venv/bin/python -m app.services.llm     # one small test request; prints what Claude drafted
```
Claude then reads uploaded syllabi, drafts each survey's context questions (an admin edits and approves them before launch), groups comments into themes (Claude Haiku), drafts the deadline moves (Claude Sonnet, tool use), and writes the assessment details of the proposed syllabus (scope of each quiz, midterm and final exam, assignment topics, proposed final-project topics). Code still makes the overload decision and checks every move against the schedule rules; if Claude fails or refuses, the rule-based version is used. Every request and answer is logged (`GET /api/proposals/{id}/llm-calls`, admins only).

## Who sees what
| Role | Can do |
|---|---|
| Admin | Upload syllabi, create inquiries, edit and approve survey questions, launch and close inquiries, edit, revise with the agent and submit proposals, export |
| Head of department, registrar | View inquiries; approve, request revision or reject at their stage; export |
| Lecturer | Answer open lecturer surveys (once each, anonymously); review proposals at the lecturer stage |
| Student (no account) | Answer open student surveys, anonymously |

