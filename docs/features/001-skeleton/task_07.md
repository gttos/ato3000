# Jules Prompt — Phase 7: Production Notes & Architecture Review

## Objective

This is a reflective, documentation-focused phase. No new code is added. The goal is to:
1. Complete `docs/production-notes.md` (created in Phase 6) with detailed migration paths.
2. Write a `docs/workflow-design.md` explaining how to design new workflows from scratch.
3. Create a self-assessment checklist for interview readiness.
4. Document all known limitations of the lab.

## Context

All 6 implementation phases are complete. The lab now has:
- 3 working LangGraph workflows
- Async queue + worker
- Checkpointing + HITL
- Multi-agent supervisor
- Structured audit trail
- 80%+ test coverage

Read `docs/agent-routing.md` first and follow the context loading instructions for **Phase 7**:
- **Mandatory Files to Read**: `docs/jules-prompts/07_production_notes.md`, `docs/alternatives.md`.
- **Secondary Reference Files**: `docs/requirements.md`, `docs/architecture.md`.

Read these files before starting to prevent context bloat and ensure 100% alignment with the design system.

This phase ensures the lab is a complete learning artifact.

## Files to Create

```
docs/production-notes.md        # Finalize (if not done in Phase 6)
docs/workflow-design.md         # How to design a new workflow from scratch
docs/interview-prep.md          # Self-assessment and common interview questions
```

## docs/workflow-design.md

This document should answer: **"How do I add workflow 04?"**

Include these sections:

### Step 1: Define the business case
- What triggers the workflow?
- What is the expected outcome?
- What decisions are made?
- What humans need to be involved?

### Step 2: Design the state
- What data flows through the workflow?
- Which fields are append-only (list)?
- Which fields are set-once?
- What routing signals do you need?

### Step 3: Identify nodes
- For each step: is this an LLM call or deterministic logic?
- Rule: if the step has a deterministic answer, it's not an LLM call.
- Rule: if the step requires language understanding or generation, it's an LLM call.

### Step 4: Design the graph
- Draw the node graph on paper first.
- Identify all conditional edges.
- Identify HITL pause points.
- Identify retry points.

### Step 5: Identify ports needed
- What external data sources does this workflow need?
- What does it write?
- What Lambdas/services does it call?

### Step 6: Write the state TypedDict
### Step 7: Write node factories (with dependency injection)
### Step 8: Wire the graph
### Step 9: Write unit tests for each node
### Step 10: Write E2E test
### Step 11: Register in WorkflowRegistry
### Step 12: Seed any required test data

## docs/interview-prep.md

Include questions and model answers covering:

### LangGraph internals
- "What is a StateGraph and how is state merged between nodes?"
- "How does LangGraph checkpointing work?"
- "How do you implement human-in-the-loop in LangGraph?"
- "What is the difference between `interrupt_before` and `interrupt_after`?"

### Architecture
- "Why did you separate workflows from domain logic?"
- "Why is the LLM not allowed to call the database directly?"
- "What is the port/adapter pattern and why is it useful here?"
- "How would you replace the fake Lambda with a real one?"

### Async and scalability
- "Why did you containerize the entire development setup with Docker Compose?"
- "Why did you use a DB-backed queue instead of Redis, and how does running it in PostgreSQL in Docker Compose prepare us for production?"
- "How would you scale this to handle 1000 concurrent workflow runs?"
- "How does PostgresSaver manage concurrent state checks and locking inside containerized worker scenarios?"

### Testing
- "How do you test LLM-dependent nodes without calling OpenAI?"
- "What is the FakeLLMGateway and how does it work?"
- "How do you test the HITL pause/resume flow?"

### AWS mapping
- "How does your queue map to SQS?"
- "How does your worker map to AWS Lambda or ECS?"
- "How would you implement the fake Lambda as a real Lambda?"
- "What would change in the checkpointer for production (e.g. RDS Postgres Saver, DynamoDB checkpointer)?"

## Acceptance Criteria

- [ ] `docs/production-notes.md` has a complete AWS migration table
- [ ] `docs/workflow-design.md` has all 12 steps for adding a new workflow
- [ ] `docs/interview-prep.md` has at least 15 questions with model answers
- [ ] All docs cross-reference each other correctly
- [ ] README links to all docs

## No Code Changes Required

This phase is documentation-only. Do not modify any `app/` files.
