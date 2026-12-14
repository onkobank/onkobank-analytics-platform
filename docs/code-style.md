# Code style

- Use Python 3.12+, four spaces, a 100-character line limit, and Ruff.
- Prioritize human readability over brevity. Write code that a developer learning Python
  can follow without decoding compact expressions or unfamiliar shortcuts.
- Keep functions and methods short and focused on one responsibility. Aim for roughly
  10–30 lines of executable code where practical; use this as a guideline, not a hard limit.
  Extract meaningful steps into clearly named helpers rather than splitting code arbitrarily.
- Separate logical steps with blank lines. Prefer one statement per line; avoid semicolons,
  one-line conditionals, and multiple operations compressed onto a single line.
- Use descriptive names and intermediate variables to explain complex expressions.
  Prefer straightforward loops and conditionals over nested comprehensions, nested ternary
  expressions, or long chains of calls when those are harder to understand.
- Format long calls, collections, and conditions across multiple lines with consistent
  indentation. The line limit is a maximum, not a target for packing more code onto a line.
- Add brief docstrings to public functions/classes when their purpose or contract is not
  obvious. Comment on intent, non-obvious Python behaviour, and statistical assumptions;
  avoid comments that merely repeat the code.
- Apply the same readability principles to JavaScript, templates, CSS, and SQL. Expand
  dense blocks so control flow, HTML structure, declarations, and queries are easy to scan.
- Use Ruff for Python formatting, then review readability manually; a formatter does not
  replace clear naming, simple control flow, or well-chosen function boundaries.
- Add type annotations to public interfaces and keep statistical functions independent of HTTP.
- Controllers validate and map HTTP data, services own orchestration and transactions, and
  repositories own database queries.
- Pass dependencies from controllers to services to repositories. Never import a controller
  from a service or repository.
- Use bound SQL parameters. Public dataset and variable names must resolve through an explicit
  allowlist before they appear in SQL identifiers.
- Document statistical assumptions, units, censoring, and missing-value rules with each analysis.
- Never log credentials, patient-level records, uploaded data, or analysis inputs.
