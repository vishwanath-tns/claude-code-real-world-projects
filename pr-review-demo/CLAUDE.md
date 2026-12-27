# Repo Coding & Security Standards

This file is loaded automatically by Claude Code on every run inside this repo.
All pull request reviewers must check diffs against these rules and cite the Rule ID.

## Security Rules
- **SEC-01 (No SQL Injection):** Always use parameterized queries (`?` placeholders). Never build SQL strings with f-strings, `+`, or `.format()`.
- **SEC-02 (No Hardcoded Secrets):** Never hardcode tokens, passwords, or secret keys in source code. Read secrets from `os.environ[...]`.

## Bug & Reliability Rules
- **BUG-01 (Guard Empty/None Results):** Always check `if row is None:` after `cursor.fetchone()` before indexing into `row`.
- **BUG-02 (Guard Zero Division & Empty Lists):** Never divide by `len(items)` or a count without handling the `0` case first.
- **BUG-03 (No Bare Except):** Never write bare `except:`. Catch specific exception types so real bugs are not hidden silently.

## Style & Maintainability Rules
- **STYLE-01 (Use Logger, Not Print):** Use `logger.info(...)` / `logger.warning(...)` instead of `print(...)` in service functions.
- **STYLE-02 (Type Hints & Clear Names):** All functions must include parameter and return type hints, and use descriptive variable names (no single-letter names like `u`, `r`, `d` for domain objects).

## Project Context
- Language: Python 3.11+ (standard library `sqlite3` and `logging` only).
- Existing helper pattern: see `get_user_by_id()` in `user_service.py`.
- Review mode: Read-only. Report issues with exact file, line number, Rule ID, and suggested fix. Do not modify files.
