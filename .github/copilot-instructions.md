# Repository instructions

## What this repository is

This is the Python 3.14 backend for Applied AI Lab. It exposes a
FastAPI service and uses LangChain with LangGraph to run an agent that can
search the web, extract pages, and find scholarly literature.

## Architecture

- `src/main.py` creates the FastAPI application and includes feature routers.
- `src/routers/` contains grouped HTTP endpoints, including admin user management.
- `src/config/settings.py` defines typed environment settings and validates required configuration at application startup. `OPENAI_ADMIN_KEY` is optional.
- `src/agent/provider.py` configures the OpenAI chat model and assembles the agent's tools.
- `src/agent/workflow.py` defines the LangGraph workflow, tool execution, and workflow reporting.
- `src/tools/` contains web search, page extraction, OpenAlex paper search, and the shared agent tool registry.
- `src/services/` contains provider clients and usage reporting for OpenAI, Tavily, and OpenAlex.
- `src/auth/` contains login/session logic and operator commands for creating users.
- `src/database/` contains the SQLAlchemy engine and ORM models.
- `src/alembic/` contains database migration scripts.
- `tests/` contains the `unittest` suite. Add focused tests for behavior
  changes; set `PYTHONPATH` to `src` before running
  `python -m unittest discover -s tests`.

See `README.md` for Windows setup, environment variables, and run instructions.
Keep credentials in the local `.env` file; never add secrets to source code or
commits.

## Collaboration and implementation

The user is an experienced software developer expanding into AI Engineering.
Treat work as pair programming: briefly explain important unfamiliar
AI Engineering concepts and architectural trade-offs before using them,
implement incrementally, and connect explanations to this codebase. Discuss
relevant established design concepts and patterns before applying them, and
follow them consistently in the implementation. Prefer explicit, precise type
annotations, especially for function parameters, return values, and
non-obvious data; use broad types or casts only when justified. Avoid
explaining basic software engineering concepts or introducing unnecessary
abstractions and dependencies.

Before changing behavior, inspect the related implementation and tests. Follow
existing patterns, keep changes focused, and run the smallest relevant test
command. Do not silently swallow unexpected errors.
