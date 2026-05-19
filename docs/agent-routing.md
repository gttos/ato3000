# Ato3000 — AI Agent Context Router

This document serves as the official context routing table for AI development agents (like Jules) working on the **Ato3000** monorepo. It defines which documentation files must be loaded for each development phase to prevent context-window bloat, reduce tokens, and maximize coding accuracy.

---

## 1. Context Load Strategy

To ensure zero architectural drift, every AI agent MUST:
1. **Locate its assigned phase** in the routing table below.
2. **Read the Mandatory Files** first.
3. **Reference the Secondary Files** only if writing or editing modules in those specific layers.
4. **Ignore all other files** to avoid overloading context or introducing irrelevant configurations.

---

## 2. Phase Routing Table

| Assigned Phase | Mandatory Files (Read First) | Secondary Files (Read for Reference) | Files to Ignore |
|---|---|---|---|
| **Phase 0: Skeleton** | `docs/requirements.md`<br>`docs/architecture.md` | `docs/design.md`<br>`docs/alternatives.md` | All phase prompts except `00_project_skeleton.md` |
| **Phase 1: Basic Workflow** | `docs/architecture.md`<br>`docs/jules-prompts/01_basic_stateful_workflow.md` | `docs/requirements.md`<br>`docs/design.md`<br>`docs/json-contracts.md` | Other workflows' prompts |
| **Phase 2: Tools + DB + Lambda** | `docs/design.md`<br>`docs/jules-prompts/02_tools_db_fake_lambda.md` | `docs/architecture.md`<br>`docs/json-contracts.md`<br>`docs/alternatives.md` | Other workflows' prompts |
| **Phase 3: Queue + Worker** | `docs/design.md`<br>`docs/jules-prompts/03_async_queue_worker.md` | `docs/architecture.md`<br>`docs/alternatives.md` | Other workflows' prompts |
| **Phase 4: Checkpointing + HITL** | `docs/design.md`<br>`docs/jules-prompts/04_checkpointing_hitl.md` | `docs/architecture.md`<br>`docs/json-contracts.md`<br>`docs/alternatives.md` | Other workflows' prompts |
| **Phase 5: Supervisor** | `docs/architecture.md`<br>`docs/jules-prompts/05_supervisor_multiagent.md` | `docs/design.md`<br>`docs/requirements.md` | Other workflows' prompts |
| **Phase 6: Observability + Tests** | `docs/testing-strategy.md`<br>`docs/jules-prompts/06_observability_tests.md` | `docs/design.md`<br>`docs/architecture.md` | Other workflows' prompts |
| **Phase 7: Production Notes** | `docs/jules-prompts/07_production_notes.md`<br>`docs/alternatives.md` | `docs/requirements.md`<br>`docs/architecture.md` | Code base tests and nodes |

---

## 3. Mandatory Development Rules (For All Agents)

Whenever you generate code for **Ato3000**, you MUST adhere to these global architectural mandates:

* **100% Docker Containerized**: Never write instructions or code that assumes host-level execution (e.g. `venv`, `pip install` on host). All tests and tasks run via `docker-compose exec api pytest` or equivalent container executions.
* **No SQLite / In-Memory DB Fallbacks**: The *only* database is containerized PostgreSQL. All checkpointers must compile with `PostgresSaver`.
* **Light Hexagonal Separation**:
  - `workflows/` nodes must NOT import from `adapters/` or `infrastructure/`. They must use ports/interfaces injected at run-time or via node factories.
  - `domain/` must be pure Python with zero dependencies on FastAPI, SQLAlchemy, or LangGraph.
* **No Placeholders**: Never write `# TODO` or `pass` in final implementations. Every file must be complete, importable, and functional.
