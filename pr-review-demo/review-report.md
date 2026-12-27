# Automated PR Code Review Report

**Final Merge Gate:** `BLOCK_PR`  
**Reason:** Blocked by 1 CRITICAL and 3 HIGH findings.  
**Total Findings:** 11 (CRITICAL: 1, HIGH: 3, MEDIUM: 2, LOW: 5)

## Parallel Specialist Breakdown

| Specialist | Verdict | Findings | Turns | Time (s) | Cost (USD) |
|---|---|---:|---:|---:|---:|
| `security` | `BLOCK_PR` | 2 | 4 | 23.50s | `$0.0251` |
| `bugs` | `BLOCK_PR` | 3 | 4 | 33.63s | `$0.0325` |
| `style` | `NEEDS_CHANGES` | 6 | 4 | 23.56s | `$0.0269` |

**Parallel Wall-Clock Time:** `33.66s` (vs `80.69s` sequential → **2.40x faster**)  
**Total API Cost:** `$0.0845` (Deterministic Merger: `$0.0000`)

## Findings (Sorted by Severity)

### 1. [CRITICAL] `SEC-01` — `user_service.py:26` *(via `security`)*
- **Issue:** SQL injection vulnerability: email parameter directly interpolated into SQL query using f-string
- **Suggested Fix:** Use parameterized query with ? placeholder: cursor = conn.execute("SELECT id, email, role FROM users WHERE email = ?", (email,))

### 2. [HIGH] `SEC-02` — `user_service.py:13` *(via `security`)*
- **Issue:** Hardcoded secret token 'demo-hardcoded-token-do-not-use' exposed in source code
- **Suggested Fix:** Remove hardcoded fallback. Read secrets exclusively from os.environ[name] and let KeyError raise if missing

### 3. [HIGH] `BUG-01` — `user_service.py:29` *(via `bugs`)*
- **Issue:** No guard for None result from fetchone(). Line 28 fetches a result that can be None; line 29 immediately indexes it without checking, causing TypeError if no matching email is found.
- **Suggested Fix:** Add `if r is None: return None` before line 29, or return a default value. Example: `if r is None:\n        logger.info(...); return None\n    return r[2]`

### 4. [HIGH] `BUG-02` — `user_service.py:34` *(via `bugs`)*
- **Issue:** No guard for empty list. If amounts is empty, len(amounts) is 0, causing ZeroDivisionError on line 34.
- **Suggested Fix:** Add check before division: `if not amounts: return 0` or handle the empty case appropriately.

### 5. [MEDIUM] `STYLE-01` — `user_service.py:24` *(via `style`)*
- **Issue:** Uses print() instead of logger for logging. Service functions must use logger.info() or logger.warning().
- **Suggested Fix:** Replace 'print("Searching for email:", email)' with 'logger.info("Searching for email: %s", email)'

### 6. [MEDIUM] `BUG-03` — `user_service.py:40` *(via `bugs`)*
- **Issue:** Bare except clause catches all exceptions, including real bugs. Should catch only KeyError for missing environment variable.
- **Suggested Fix:** Change `except:` to `except KeyError:` to only catch the expected missing-variable case and let other errors propagate.

### 7. [LOW] `STYLE-02` — `user_service.py:23` *(via `style`)*
- **Issue:** Function find_user_role_by_email() lacks type hints for parameters (conn, email) and return type. Must match pattern of get_user_by_id().
- **Suggested Fix:** Add type hints: def find_user_role_by_email(conn: sqlite3.Connection, email: str) -> str | None:

### 8. [LOW] `STYLE-02` — `user_service.py:28` *(via `style`)*
- **Issue:** Single-letter variable name 'r' used for domain object (row). Use descriptive names.
- **Suggested Fix:** Rename 'r' to 'row' and return 'row[2]' instead of 'r[2]'

### 9. [LOW] `STYLE-02` — `user_service.py:32` *(via `style`)*
- **Issue:** Function get_average_order_value() lacks type hints for parameter 'amounts' and return type.
- **Suggested Fix:** Add type hints: def get_average_order_value(amounts: list[float]) -> float:

### 10. [LOW] `STYLE-02` — `user_service.py:37` *(via `style`)*
- **Issue:** Function get_reset_secret() lacks type hints for parameter 'name' and return type.
- **Suggested Fix:** Add type hints: def get_reset_secret(name: str) -> str:

### 11. [LOW] `STYLE-02` — `user_service.py:44` *(via `style`)*
- **Issue:** Function is_admin() uses single-letter parameter 'u' for domain object and lacks type hints.
- **Suggested Fix:** Change signature to: def is_admin(user: dict[str, Any]) -> bool: and update body to use 'user' instead of 'u'
