# Automated PR Code Review Report

**Final Merge Gate:** `BLOCK_PR`  
**Reason:** Blocked by 3 CRITICAL and 2 HIGH findings.  
**Total Findings:** 11 (CRITICAL: 3, HIGH: 2, MEDIUM: 1, LOW: 5)

## Parallel Specialist Breakdown

| Specialist | Verdict | Findings | Turns | Time (s) | Cost (USD) |
|---|---|---:|---:|---:|---:|
| `security` | `BLOCK_PR` | 2 | 4 | 20.11s | `$0.0227` |
| `bugs` | `BLOCK_PR` | 3 | 4 | 19.51s | `$0.0224` |
| `style` | `NEEDS_CHANGES` | 6 | 4 | 27.12s | `$0.0292` |

**Parallel Wall-Clock Time:** `27.17s` (vs `66.74s` sequential → **2.46x faster**)  
**Total API Cost:** `$0.0743` (Deterministic Merger: `$0.0000`)

## Findings (Sorted by Severity)

### 1. [CRITICAL] `SEC-01` — `user_service.py:26` *(via `security`)*
- **Issue:** SQL injection vulnerability: email parameter is directly interpolated into SQL query using f-string without parameterization. Attacker can inject arbitrary SQL by providing email like: foo' OR '1'='1
- **Suggested Fix:** Use parameterized query with ? placeholders: cursor = conn.execute('SELECT id, email, role FROM users WHERE email = ?', (email,))

### 2. [CRITICAL] `BUG-01` — `user_service.py:29` *(via `bugs`)*
- **Issue:** No guard check for None after cursor.fetchone(). If email not found, r is None and r[2] crashes with TypeError.
- **Suggested Fix:** Add guard check: if r is None: return None (or appropriate default). Then safely return r[2].

### 3. [CRITICAL] `BUG-02` — `user_service.py:34` *(via `bugs`)*
- **Issue:** Division by len(amounts) without checking for empty list. If amounts is empty, raises ZeroDivisionError.
- **Suggested Fix:** Add guard: if not amounts: return 0 (or handle empty case). Then compute total / len(amounts).

### 4. [HIGH] `SEC-02` — `user_service.py:13` *(via `security`)*
- **Issue:** Hardcoded secret token in source code. FALLBACK_RESET_SECRET contains a token value that must never be committed, even as a demo/fallback. All secrets must come from environment variables only.
- **Suggested Fix:** Remove hardcoded token. Modify get_reset_secret() to raise exception if environment variable missing, or use secure secret management. Never store fallback tokens in code.

### 5. [HIGH] `BUG-03` — `user_service.py:40` *(via `bugs`)*
- **Issue:** Bare except clause catches all exceptions silently, hiding real bugs and OS errors. Should catch only KeyError.
- **Suggested Fix:** Change except: to except KeyError: to catch only the expected missing environment variable case.

### 6. [MEDIUM] `STYLE-01` — `user_service.py:24` *(via `style`)*
- **Issue:** Using print() instead of logger.info() in service function. Must use logger for consistent logging.
- **Suggested Fix:** logger.info("Searching for email: %s", email)

### 7. [LOW] `STYLE-02` — `user_service.py:23` *(via `style`)*
- **Issue:** Function find_user_role_by_email is missing type hints for parameters (conn, email) and return type. Must match the pattern used in get_user_by_id().
- **Suggested Fix:** def find_user_role_by_email(conn: sqlite3.Connection, email: str) -> str:

### 8. [LOW] `STYLE-02` — `user_service.py:28` *(via `style`)*
- **Issue:** Single-letter variable name 'r' used for domain object (cursor result row). Must use descriptive name like 'row'.
- **Suggested Fix:** row = cursor.fetchone()

### 9. [LOW] `STYLE-02` — `user_service.py:32` *(via `style`)*
- **Issue:** Function get_average_order_value is missing type hints for parameter amounts and return type.
- **Suggested Fix:** def get_average_order_value(amounts: list[float]) -> float:

### 10. [LOW] `STYLE-02` — `user_service.py:37` *(via `style`)*
- **Issue:** Function get_reset_secret is missing type hints for parameter name and return type.
- **Suggested Fix:** def get_reset_secret(name: str) -> str:

### 11. [LOW] `STYLE-02` — `user_service.py:44` *(via `style`)*
- **Issue:** Function is_admin uses single-letter parameter name 'u' for domain object (user dict) and is missing type hints for parameter and return type.
- **Suggested Fix:** def is_admin(user: dict[str, Any]) -> bool:
