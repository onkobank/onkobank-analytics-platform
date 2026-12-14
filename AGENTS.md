# Repository Agent Instructions

These instructions apply to the whole repository.

## Project

OnkoBank is a biostatistical web application with a Python/FastAPI backend, Jinja2
presentation, and PostgreSQL persistence. Analyses currently run in Python; R support
is planned.

## Architecture

- Read [docs/architecture.md](docs/architecture.md) before architectural changes.
- Preserve component boundaries and keep business logic separate from HTTP controllers.
- Use dependency injection for services and follow the documented dependency direction.
- Justify new dependencies; avoid unnecessary services and abstractions.
- Preserve public API contracts and saved-result compatibility unless changes are in scope.

## Coding standards

- Follow [docs/code-style.md](docs/code-style.md) and existing naming conventions.
- Prefer small, focused changes; preserve unrelated local work and avoid unrelated refactoring.
- Do not change or refactor anything unless the user explicitly asks for it.
- Keep code readable and maintainable; use functions or classes according to responsibility.
- Follow [docs/design.md](docs/design.md) for UI changes.
- Verify statistical assumptions against source documentation; do not guess units or coding.

## Workflow

- Inspect relevant code and tests before proposing or implementing changes.
- Use [docs/plan.md](docs/plan.md) for development direction; it is not a general planning procedure.
- For complex tasks, describe the approach before implementation and track unresolved decisions.
- If the task explicitly requires plan approval, wait for approval before implementing it.
- Update the documentation that owns a changed concern; avoid duplicating explanations.
- Use the project virtual environment and setup instructions in [README.md](README.md).

## Documentation

- Keep each documentation file, including this one, within 250 lines, counting blank lines
  and code blocks. Check line counts when creating or updating documentation.
- Notify the user if necessary content will not fit, explaining what needs additional space.
- Preserve important information and readability; do not silently exceed the limit or split
  files merely to bypass it.
- Keep architecture general; document statistical rules and feature details separately.

## Testing

- Add or update meaningful tests for changed behaviour, proportional to the change.
- Run relevant tests and static analysis using the project environment:
  `.venv/bin/pytest -q` and `.venv/bin/ruff check app tests scripts`.
- Format changed Python files with `.venv/bin/ruff format <changed-files>`; avoid unrelated formatting.
- Regenerate changed API contracts with `.venv/bin/python scripts/export_openapi.py`.
- Validate Compose changes with `docker compose config --quiet`; supply required configuration.
- Use disposable databases for integration tests; `TEST_DATABASE_URL` enables existing fixtures.
- Never claim checks passed unless executed. Report failures, skipped checks, and unverified assumptions.
- Distinguish unit tests, browser checks, and live database verification.
- Documentation-only changes do not require the full test suite.

## Safety

- Never modify the external source database, including local source data, schemas, or temporary tables.
- Preserve read-only source connections and source/results separation checks.
- Never modify production data or use real source/results databases as test fixtures.
- Require a migration plan for schema changes; add migrations instead of editing applied ones.
- Never commit, print, or log credentials, secrets, patient records, or sensitive inputs.
- Preserve output escaping; do not render untrusted input as HTML.
- Do not remove database volumes or recreate databases as routine troubleshooting.
- Do not commit, push, or deploy without explicit user authorization.

## Completion

- Summarize what changed, which checks ran, remaining risks, and any follow-up work.
- Do not claim running containers use new code without verifying their configuration.
- Use plain language. The maintainer knows Java and is learning Python; briefly explain
  unfamiliar Python concepts when they affect a decision.
