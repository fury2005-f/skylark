# Skylark Business Intelligence Agent

A conversational AI agent that answers founder-level business questions by querying monday.com Deals and Work Orders boards in real time.

## Features

- **Live monday.com queries** — no hardcoded data, every answer comes from a fresh API call
- **Cross-board reasoning** — combines pipeline data from Deals with delivery status from Work Orders
- **Data quality transparency** — explicitly surfaces missing data and caveats instead of hiding them
- **Leadership summaries** — copy-pasteable executive briefs for Slack/email
- **Multi-turn conversation** — follow-up questions maintain context
- **Sector alias resolution** — "energy" → Renewables + Powerline

## Tech Stack

- **Backend**: Python, Claude Sonnet (tool use / function calling)
- **Data Source**: monday.com GraphQL API (read-only)
- **Frontend**: Streamlit chat interface
- **Hosting**: Streamlit Community Cloud

## Setup

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
Create a `.env` file:
```
MONDAY_API_TOKEN=your_monday_api_token
CLAUDE_API_KEY=your_claude_api_key
MONDAY_DEALS_BOARD_ID=your_deals_board_id
MONDAY_WORK_ORDERS_BOARD_ID=your_wo_board_id
```

### 3. Run Locally
```bash
streamlit run app.py
```

### 4. Deploy to Streamlit Cloud
1. Push to GitHub
2. Connect repo on [share.streamlit.io](https://share.streamlit.io)
3. Add secrets in Streamlit Cloud settings (same vars as `.env`)

## Sample Questions

- "How's our pipeline looking for Renewables this quarter?"
- "Which work orders are behind schedule?"
- "Give me a leadership update for this quarter"
- "What's the data quality like across our boards?"
- "Which sectors have open deals but no active work orders?"
- "What about last quarter?" (follow-up with context)

## Project Structure

```
app.py              — Streamlit chat UI
agent.py            — Claude conversation loop with tool use
tools.py            — Tool definitions and execution dispatcher
data_layer.py       — Data normalization, querying, summaries
monday_client.py    — GraphQL client with pagination & retries
config.py           — Settings, board IDs, sector aliases
data_notes.md       — Phase 1 data audit findings
decision_log.md     — Assumptions, trade-offs, future work
```

## Data Quality Notes

- **52.3%** of deals are missing deal value (mostly Won-Lead Generated entries)
- **91.9%** of deals are missing actual Close Date (Tentative Close Date is used instead)
- **1 record** in Work Orders has a `#VALUE!` spreadsheet error (flagged, not dropped)
- **2 embedded header rows** in Deals are automatically filtered out
- Customer codes use different namespaces across boards (join on deal name instead)
