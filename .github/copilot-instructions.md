# Repository instructions

## What this repository is

This is the Python 3.14 backend for Applied AI Lab. It exposes a
FastAPI service and uses LangChain with LangGraph to run an agent that can
search the web, extract pages, and find scholarly literature.

## Architecture

- `main.py` defines the HTTP API, request/response models, and bearer-token
  protection for authenticated endpoints.
- `settings.py` defines typed environment settings and validates required
  configuration at application startup. `OPENAI_ADMIN_KEY` is optional.
- `agent_provider.py` configures the OpenAI chat model and assembles the
  agent's tools.
- `agent_workflow.py` defines the LangGraph workflow, tool execution, and
  workflow reporting.
- `tools/` contains web search, page extraction, OpenAlex paper search, and the
  shared agent tool registry.
- `services/` contains provider clients and usage reporting for OpenAI, Tavily,
  and OpenAlex.
- `tests/` contains the `unittest` suite. Add focused tests for behavior
  changes and run it with `python -m unittest discover -s tests`.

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
