"""
Central configuration for the monday.com AI agent.
Loads environment variables and defines constants.
"""
import os
from datetime import datetime, date

# Try loading dotenv if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ─── API Keys ───
MONDAY_API_TOKEN = os.getenv("MONDAY_API_TOKEN", "eyJhbGciOiJIUzI1NiJ9.eyJ0aWQiOjY4NDg1Nzg2NiwiYWFpIjoxMSwidWlkIjoxMTA0NzAxMTgsImlhZCI6IjIwMjYtMDctMjFUMDg6MzM6MTYuMDI3WiIsInBlciI6Im1lOndyaXRlIiwiYWN0aWQiOjM2MTMxMjMzLCJyZ24iOiJhcHNlMiJ9.s34aYBhMt5fZzmCE2nu7qybR2ad5e6vvXfQXzHThgDk")
CLAUDE_API_KEY = os.getenv("CLAUDE_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", os.getenv("GOOGLE_API_KEY", ""))

# ─── Board IDs ───
MONDAY_DEALS_BOARD_ID = os.getenv("MONDAY_DEALS_BOARD_ID", "5030093894")
MONDAY_WORK_ORDERS_BOARD_ID = os.getenv("MONDAY_WORK_ORDERS_BOARD_ID", "5030092832")

# ─── monday.com API ───
MONDAY_API_URL = "https://api.monday.com/v2"
MONDAY_API_VERSION = "2024-10"

# ─── Date Handling ───
def get_current_quarter():
    """Return (quarter_number, start_date, end_date) for the current calendar quarter."""
    today = date.today()
    q = (today.month - 1) // 3 + 1
    q_start_month = (q - 1) * 3 + 1
    q_start = date(today.year, q_start_month, 1)
    
    if q == 4:
        q_end = date(today.year, 12, 31)
    else:
        q_end = date(today.year, q_start_month + 3, 1)
        from datetime import timedelta
        q_end = q_end - timedelta(days=1)
    
    return q, q_start.isoformat(), q_end.isoformat()


def get_quarter_for_date(year, quarter):
    """Return (start_date, end_date) for a specific calendar quarter."""
    q_start_month = (quarter - 1) * 3 + 1
    q_start = date(year, q_start_month, 1)
    
    if quarter == 4:
        q_end = date(year, 12, 31)
    else:
        q_end = date(year, q_start_month + 3, 1)
        from datetime import timedelta
        q_end = q_end - timedelta(days=1)
    
    return q_start.isoformat(), q_end.isoformat()


def get_last_quarter():
    """Return (quarter_number, start_date, end_date) for last calendar quarter."""
    today = date.today()
    q = (today.month - 1) // 3 + 1
    if q == 1:
        return 4, f"{today.year - 1}-10-01", f"{today.year - 1}-12-31"
    else:
        return q - 1, *get_quarter_for_date(today.year, q - 1)


# ─── Sector Normalization ───
KNOWN_SECTORS = [
    "mining", "renewables", "railways", "powerline", "construction",
    "others", "dsp", "tender", "manufacturing",
    "security and surveillance", "aviation"
]

SECTOR_ALIASES = {
    "energy": ["renewables", "powerline"],
    "renewable": ["renewables"],
    "rail": ["railways"],
    "railroad": ["railways"],
    "power": ["powerline"],
    "power line": ["powerline"],
    "defence": ["dsp"],
    "defense": ["dsp"],
    "security": ["security and surveillance"],
    "surveillance": ["security and surveillance"],
    "manufacture": ["manufacturing"],
    "construction": ["construction"],
    "mine": ["mining"],
    "other": ["others"],
    "aviation": ["aviation"],
    "tender": ["tender"],
}


def resolve_sector(query_sector):
    """
    Resolve a sector query to matching sector values.
    Returns a list of sector names (original casing for display).
    """
    if not query_sector:
        return []
    
    q = query_sector.strip().lower()
    
    for s in KNOWN_SECTORS:
        if q == s:
            return [s.title() if s != "dsp" else "DSP"]
    
    if q in SECTOR_ALIASES:
        return [s.title() if s != "dsp" else "DSP" for s in SECTOR_ALIASES[q]]
    
    matches = [s for s in KNOWN_SECTORS if q in s or s in q]
    if matches:
        return [s.title() if s != "dsp" else "DSP" for s in matches]
    
    return []


# ─── Deal Stage Classification ───
PIPELINE_STAGES = [
    "A. Lead Generated",
    "B. Sales Qualified Leads",
    "C. Demo Done",
    "D. Feasibility",
    "E. Proposal/Commercials Sent",
    "F. Negotiations",
]

WON_STAGES = [
    "G. Project Won",
    "H. Work Order Received",
    "I. POC",
    "J. Invoice sent",
    "K. Amount Accrued",
    "Project Completed",
]

LOST_STAGES = [
    "L. Project Lost",
    "M. Projects On Hold",
    "N. Not relevant at the moment",
    "O. Not Relevant at all",
]

CLAUDE_MODEL = "claude-3-5-sonnet-20241022"
GEMINI_MODEL = "gemini-2.5-flash"
