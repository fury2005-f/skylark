# Decision Log

## Assumptions

### Date Formats & "This Quarter"
- **All dates in source CSVs are consistently YYYY-MM-DD** — no format mixing detected in the audit. This made date parsing straightforward.
- **"This quarter" defaults to the current calendar quarter** (Q1=Jan-Mar, Q2=Apr-Jun, Q3=Jul-Sep, Q4=Oct-Dec). No fiscal quarter offset was specified. The agent will use Tentative Close Date (not actual Close Date, which is 92% empty) for pipeline date filtering.
- **"Last quarter" means the immediately preceding calendar quarter.**

### Sector Name Matching
- Sectors are treated case-insensitively for filtering but displayed in original casing.
- **"Energy" is interpreted as Renewables + Powerline** — this is the most natural founder-level grouping for energy-related deals. Documented as an alias in config.py.
- **"Tender" is treated as a sector** despite looking more like a deal type. The data has it in the Sector/service column, so we respect the source. The agent may flag this in responses if it affects interpretation.
- Work Orders have 6 sectors vs Deals' 12. Sectors like DSP, Tender, Manufacturing, Aviation exist only in Deals.

### Missing Data Handling
- **Missing values are never zero-filled or silently dropped.** A deal with no value is tracked as `None`, not `0`. This means pipeline totals will be understated but honest.
- **52.3% of deals are missing deal value** — predominantly Won deals at "A. Lead Generated" stage. The agent states this caveat when answering value-based questions.
- **91.9% of deals are missing Close Date (A)** — this field is nearly useless for filtering. The agent uses Tentative Close Date instead.
- The Work Orders board has one `#VALUE!` spreadsheet error (row 82, Luffy/Thermography) — flagged as a parse failure, not dropped.

### Cross-Board Joining
- **Deal name (masked) is the join key**, not customer codes (which use different namespaces: COMPANY_XXX vs WOCOMPANY_XXX).
- This is imperfect — some deal names appear multiple times in the Deals board (different deals for different clients with the same masked name). Sector-level aggregation is more reliable than deal-level joins.

### Embedded Header Rows
- Lines 52 and 181 in the Deals CSV are duplicate header rows embedded in the data. These are filtered out during normalization (detected by checking if Deal Status == "Deal Status").

---

## Trade-offs

### API vs MCP
**Chose: Raw GraphQL API over monday.com MCP**

The brief mentions MCP as the "first-class" option. We chose the direct API because:
- **Faster to stand up reliably** — no MCP server setup, no connector configuration, no debugging integration issues
- **More predictable** — GraphQL queries are explicit; we control exactly what data we fetch
- **No added capability for read-only** — MCP's value is in write operations and bi-directional sync. For read-only single-integration access, the API does everything we need
- **6-hour build window** — MCP adds setup risk without capability gain for this scope

If this were a production system with write-back needs or multiple integrations, MCP would be the right choice.

### Streamlit vs Custom Frontend
**Chose: Streamlit**

- **Fastest path to a working conversational UI** — built-in chat components, no build step, no custom JS
- **Free hosting** via Streamlit Community Cloud with secret management
- **Trade-off**: Less design control than a custom React/Next.js frontend. Mitigated with custom CSS injection for premium look and feel.
- **Trade-off**: No WebSocket-based streaming — responses appear all at once after processing. Acceptable for this use case since responses are fast (< 5s typical).

### No Database / Live-Query-Every-Time
**Chose: No local database, monday.com as sole source of truth**

Per the explicit "no hardcoded data" requirement:
- Every user query triggers a live API call to monday.com
- **Brief in-memory cache** (60 seconds) to avoid hammering the API on follow-up questions in the same conversation
- **Trade-off**: Slightly slower responses (API latency) and dependence on monday.com availability
- **Mitigation**: Clear error messages if API is unreachable; agent tells the user plainly rather than crashing

### Column Types in monday.com
**Chose: Text columns for Deal Stage and most categorical fields, Status for key filters only**

- Status columns limit label count and auto-format values, which is good for Deal Status (4 values) and Execution Status
- Deal Stage has 17 values — we used text to avoid potential label limit issues and because the agent matches by substring, not dropdown selection
- **Trade-off**: Less structured in the monday.com UI, but the agent's normalization layer handles matching consistently regardless

---

## What We'd Do Differently With More Time

1. **Caching layer**: Redis or SQLite cache with TTL to reduce API calls. Current in-memory cache resets on app restart.
2. **Streaming responses**: WebSocket-based token streaming so users see the answer being composed in real time.
3. **Auth for multi-user**: Currently single-user with one API token. Would add user authentication and per-user conversation history persistence.
4. **Write-back capability**: Let the agent update deal stages or work order statuses from the conversation (with confirmation). This is where MCP would become valuable.
5. **Scheduled digest delivery**: Automatic weekly leadership summary sent via Slack/email, triggered by a cron job rather than on-demand.
6. **Evaluation suite**: A set of 20+ test questions with expected answers, run automatically to regression-test the agent's accuracy after prompt/code changes.
7. **Better cross-board joining**: Build a proper entity resolution layer that maps COMPANY_XXX to WOCOMPANY_XXX through deal name correlation, enabling true client-level analytics.
8. **Historical tracking**: Snapshot deal/WO state periodically to enable "what changed this week" analysis instead of inferring movement from current state.

---

## Interpretation of "Leadership Updates"

The brief marks this as optional but says to "interpret deliberately." Our interpretation:

**A leadership update is a short, copy-pasteable summary** — not a PDF, not a dashboard, not a table dump. It's what a sharp ops lead would actually paste into a Slack channel or email to the founder at end-of-week.

Structure:
1. **Headline pipeline status**: Total value, count, stage breakdown for the period
2. **Won deals**: Count and value
3. **Operational status**: Work order completion rates, ongoing/paused counts
4. **Financial snapshot**: Total WO value, billed, collected, with billing/collection rates
5. **Data quality caveat**: One line acknowledging known data gaps, so the reader knows the limitations

Written in direct prose with light formatting. No bullet-point dump of every field. The agent generates this via `generate_leadership_summary()` and returns it ready to paste.

We scoped it to current or last quarter, optionally filtered by sector — these are the two most common frames a founder uses when asking "how are things going."

---

## Known Data Quality and Integration Quirks

### Manufacturing Sector Query Bug & Active Deal Interpretation
- **Problem**: When asked for "open deals without a completed work order" in the Manufacturing sector, the agent previously reported 0 records.
- **Root Cause & Diagnosis**:
  - The live monday.com board was checked via GraphQL and correctly contained the two Manufacturing deals: `Gohan` (Dead) and `Alias_160` (Won), indicating that no data was dropped during CSV import.
  - The bug was in the query/parsing logic: the agent translated "open deals" literally into `status='Open'`. Because Gohan is Dead and Alias_160 is Won, both were filtered out, resulting in a false "no records" answer.
- **Resolution**:
  - Defined that "active", "in-progress", or "outstanding" deals in cross-board audits must include both **Open** and **Won** statuses. A won deal without a completed work order represents signed contract revenue awaiting delivery, making it highly operational.
  - Instructed the agent to prefer calling `get_cross_board_summary` or to query sectors without pre-filtering status at the tool API level when performing audits, ensuring full visibility of all records.

---

### Overdue Work Order Date Comparison — Debugging History

- **Problem Sequence**: The "list all overdue work orders" query went through three reported failure modes across the session.
  1. Initially returned no results because the LLM translated `"delayed"` into `execution_status='Delayed'`, which matched no literal status string in the database.
  2. After fixing wildcard matching and adding a Python date check, the agent was returning 0 results in the Streamlit UI. The backend was returning the correct 45 records, but the app was serving **stale bytecode** from `__pycache__` — the Streamlit process had started before the code changes were applied.
  3. Third reported failure ("zero results again") was reproduced and confirmed to be the same **stale-cache issue** (Streamlit launched at 16:31, code changes applied at 16:58). Fixed by killing the process, clearing `__pycache__`, and restarting.

- **Root Cause of Each Failure**:
  - Failure 1: Query-layer bug — wildcard value `"Delayed"` not mapped to business logic.
  - Failures 2 & 3: Deployment artifact — stale `.pyc` bytecode from Python's module cache. Python does not hot-reload modules when a Streamlit process is already running; killing and restarting is required after any source change.

- **Final State of the `is_work_order_overdue()` Logic** (verified by diagnostic script):
  - `date.today().isoformat()` returns `'2026-07-21'` ✅
  - `_get_val(wo, "Probable End Date")` returns ISO strings like `'2025-08-15'` ✅
  - The comparison `end_date[:10] < today_str` is a valid ISO string comparison ✅
  - Records returning `False` all have `Execution Status = Completed` or `WO Status = Closed` — correctly excluded ✅
  - **45 overdue work orders** confirmed by both the direct Python test and the tool layer test.

- **Lesson**: Streamlit does not hot-reload on source changes. Any code change requires an explicit server restart. Added this to the deployment runbook.


