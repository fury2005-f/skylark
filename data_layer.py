"""
Data layer for the monday.com AI agent.
Normalizes raw monday.com data into clean queryable records,
and provides the callable functions the agent tools map to.
"""
import json
from datetime import date, datetime
from config import (
    MONDAY_DEALS_BOARD_ID, MONDAY_WORK_ORDERS_BOARD_ID,
    get_current_quarter, get_last_quarter, resolve_sector,
    PIPELINE_STAGES, WON_STAGES, LOST_STAGES
)
from monday_client import MondayClient, MondayAPIError


# ─── Normalization ───

def _parse_column_value(cv):
    """
    Parse a monday.com column_value into a clean Python value.
    Returns (value, parse_failed: bool).
    """
    col_type = cv.get("type", "")
    text = (cv.get("text") or "").strip()
    raw_value = cv.get("value")
    
    if col_type == "date":
        if not text and not raw_value:
            return None, False
        # Try parsing the value JSON first
        if raw_value:
            try:
                val = json.loads(raw_value)
                if isinstance(val, dict) and val.get("date"):
                    return val["date"], False
            except (json.JSONDecodeError, TypeError):
                pass
        # Fall back to text
        if text:
            try:
                # Try YYYY-MM-DD
                datetime.strptime(text[:10], "%Y-%m-%d")
                return text[:10], False
            except ValueError:
                return text, True  # Flag parse failure
        return None, False
    
    elif col_type == "numbers":
        if not text and not raw_value:
            return None, False
        # Try parsing value JSON
        if raw_value:
            try:
                val = json.loads(raw_value)
                if isinstance(val, (int, float)):
                    return float(val), False
                if isinstance(val, str):
                    cleaned = val.replace(",", "").replace("₹", "").strip()
                    if cleaned and cleaned != "#VALUE!":
                        return float(cleaned), False
                    elif cleaned == "#VALUE!":
                        return None, True
            except (json.JSONDecodeError, TypeError, ValueError):
                pass
        # Fall back to text
        if text:
            cleaned = text.replace(",", "").replace("₹", "").strip()
            if cleaned and cleaned != "#VALUE!":
                try:
                    return float(cleaned), False
                except ValueError:
                    return None, True
            elif cleaned == "#VALUE!":
                return None, True
        return None, False
    
    elif col_type == "status":
        if not text:
            return None, False
        return text.strip(), False
    
    else:
        # text, long_text, people, etc.
        if not text:
            return None, False
        return text.strip(), False


# ─── Normalization mappings for board-agnostic key matching ───

DEALS_FIELD_MAPPING = {
    "Owner Code": ["owner code", "owner"],
    "Client Code": ["client code", "client"],
    "Deal Status": ["deal status", "status"],
    "Close Date": ["close date (a)", "close date"],
    "Closure Probability": ["closure probability", "probability"],
    "Deal Value": ["masked deal value", "deal value"],
    "Tentative Close Date": ["tentative close date"],
    "Deal Stage": ["deal stage", "stage"],
    "Product Deal": ["product deal", "product"],
    "Sector": ["sector/service", "sector"],
    "Created Date": ["created date"]
}

WO_FIELD_MAPPING = {
    "Customer Code": ["customer name code", "customer code", "customer"],
    "Serial Number": ["serial #", "serial number", "serial"],
    "Nature of Work": ["nature of work", "nature"],
    "Last Executed Month": ["last executed month of recurring project", "last executed month"],
    "Execution Status": ["execution status", "execution"],
    "Data Delivery Date": ["data delivery date"],
    "PO Date": ["date of po/loi", "po date", "po/loi date"],
    "Document Type": ["document type"],
    "Probable Start Date": ["probable start date"],
    "Probable End Date": ["probable end date"],
    "BD Personnel": ["bd/kam personnel code", "bd personnel", "kam personnel"],
    "Sector": ["sector"],
    "Type of Work": ["type of work"],
    "Software Platform": ["is any skylark software platform part of the client deliverables in this deal?", "software platform"],
    "Last Invoice Date": ["last invoice date"],
    "Invoice Number": ["latest invoice no.", "invoice number", "invoice no"],
    "Amount Excl GST": ["amount in rupees (excl of gst) (masked)", "amount excl gst", "amount"],
    "Amount Incl GST": ["amount in rupees (incl of gst) (masked)", "amount incl gst"],
    "Billed Excl GST": ["billed value in rupees (excl of gst.) (masked)", "billed excl gst"],
    "Billed Incl GST": ["billed value in rupees (incl of gst.) (masked)", "billed incl gst"],
    "Collected Amount": ["collected amount in rupees (incl of gst.) (masked)", "collected amount", "collected"],
    "To Bill Excl GST": ["amount to be billed in rs. (exl. of gst) (masked)", "to bill excl gst"],
    "To Bill Incl GST": ["amount to be billed in rs. (incl. of gst) (masked)", "to bill incl gst"],
    "Amount Receivable": ["amount receivable (masked)", "amount receivable"],
    "AR Priority": ["ar priority account", "ar priority"],
    "Qty by Ops": ["quantity by ops", "qty by ops"],
    "Qty as per PO": ["quantities as per po", "qty as per po"],
    "Qty Billed": ["quantity billed (till date)", "qty billed"],
    "Balance Qty": ["balance in quantity", "balance qty"],
    "Invoice Status": ["invoice status"],
    "WO Status": ["wo status (billed)", "wo status"],
    "Billing Status": ["billing status"]
}


def _match_canonical_key(col_title, board_type):
    title_lower = col_title.lower().strip()
    mapping = DEALS_FIELD_MAPPING if board_type == "deals" else WO_FIELD_MAPPING
    for canonical_key, aliases in mapping.items():
        if title_lower == canonical_key.lower():
            return canonical_key
        for alias in aliases:
            if title_lower == alias.lower():
                return canonical_key
    return None


def _normalize_item(item, column_map, board_type=None):
    """
    Normalize a raw monday.com item into a clean dict.
    Returns {field_name: {"value": ..., "missing": bool, "parse_failed": bool}}.
    """
    record = {
        "_id": item.get("id"),
        "_name": item.get("name", "").strip(),
    }
    
    for cv in item.get("column_values", []):
        col_id = cv.get("id", "")
        col_title = column_map.get(col_id, col_id)
        value, parse_failed = _parse_column_value(cv)
        
        entry = {
            "value": value,
            "missing": value is None and not parse_failed,
            "parse_failed": parse_failed,
        }
        
        # Save under raw title
        record[col_title] = entry
        
        # Save under canonical key if matched
        if board_type:
            canonical_key = _match_canonical_key(col_title, board_type)
            if canonical_key:
                record[canonical_key] = entry
                
    return record


def _get_val(record, field_name, default=None):
    """Safely get a value from a normalized record."""
    field = record.get(field_name)
    if field is None:
        return default
    if isinstance(field, dict):
        return field.get("value", default)
    return field


# ─── Data Fetching & Caching ───

_client = None
_cache = {}  # Simple in-memory cache with timestamps


def _get_client():
    global _client
    if _client is None:
        _client = MondayClient()
    return _client


def _fetch_board(board_id, board_key, max_age_seconds=60):
    """Fetch and normalize all items from a board. Caches for max_age_seconds."""
    now = datetime.now()
    
    if board_key in _cache:
        cached_at, data = _cache[board_key]
        age = (now - cached_at).total_seconds()
        if age < max_age_seconds:
            return data
    
    client = _get_client()
    column_map, raw_items = client.get_board_data(board_id)
    
    records = []
    board_type = "deals" if "deal" in board_key else "work_orders"
    for item in raw_items:
        normalized = _normalize_item(item, column_map, board_type)
        records.append(normalized)
    
    _cache[board_key] = (now, (column_map, records))
    return column_map, records


def _fetch_deals():
    """Fetch and normalize all deals."""
    _, records = _fetch_board(MONDAY_DEALS_BOARD_ID, "deals")
    
    # Filter out embedded header rows (Deal Status value == "Deal Status")
    clean = []
    for r in records:
        status_val = _get_val(r, "Deal Status")
        if status_val == "Deal Status":
            continue
        clean.append(r)
    
    return clean


def _fetch_work_orders():
    """Fetch and normalize all work orders."""
    _, records = _fetch_board(MONDAY_WORK_ORDERS_BOARD_ID, "work_orders")
    return records



# ─── Date Filtering Helper ───

def _in_date_range(record, date_field, start_date, end_date):
    """Check if a record's date field falls within [start_date, end_date]."""
    val = _get_val(record, date_field)
    if not val:
        return False
    try:
        d = val[:10]
        return start_date <= d <= end_date
    except (TypeError, IndexError):
        return False


def _matches_sector(record, sector_field, sectors):
    """Check if a record's sector matches any of the given sectors (case-insensitive)."""
    val = _get_val(record, sector_field)
    if not val:
        return False
    return val.strip().lower() in [s.lower() for s in sectors]


def _is_wildcard(val):
    """Check if a filter value is a wildcard meaning 'do not filter'."""
    if val is None:
        return True
    s = str(val).strip().lower()
    return s in ("all", "any", "none", "", "null", "undefined")


def is_work_order_overdue(wo, today_str=None):
    """Deterministically check if a work order is overdue.
    
    A work order is overdue when ALL of these are true:
      1. It has a Probable End Date set.
      2. That date is strictly before today.
      3. Its WO Status is NOT 'Closed'.
      4. Its Execution Status is NOT 'Completed' or 'Partial Completed'.
    
    Args:
        wo: The raw work order record dict.
        today_str: Today's date as YYYY-MM-DD string. Defaults to date.today().
    
    Returns:
        bool: True if this work order is overdue, False otherwise.
    """
    if today_str is None:
        today_str = date.today().isoformat()
    
    end_date = _get_val(wo, "Probable End Date") or ""
    if not end_date or len(end_date) < 10:
        return False  # no end date → cannot be overdue
    
    if end_date[:10] >= today_str:
        return False  # ends today or in future → not overdue
    
    wo_status = (_get_val(wo, "WO Status") or "").strip().lower()
    if wo_status == "closed":
        return False  # closed → not operationally overdue
    
    exec_status = (_get_val(wo, "Execution Status") or "").strip().lower()
    if "completed" in exec_status:
        return False  # completed → not overdue
    
    return True


# ─── Public API Functions (Phase 3 spec) ───

def get_deals(sector=None, status=None, stage=None, date_range=None, 
              owner=None, probability=None, client_code=None):
    """
    Query deals with optional filters.
    
    Args:
        sector: Sector name or alias (e.g., "energy", "mining")
        status: Deal status filter (e.g., "Open", "Won", "Dead")
        stage: Deal stage filter (e.g., "F. Negotiations")
        date_range: Tuple of (start_date, end_date) as ISO strings, applied to Tentative Close Date
        owner: Owner code filter
        probability: Closure probability filter (High/Medium/Low)
        client_code: Client code filter
    
    Returns:
        list[dict]: Filtered deal records with clean values
    """
    deals = _fetch_deals()
    results = []
    
    # Resolve sector aliases
    sector_matches = resolve_sector(sector) if (sector and not _is_wildcard(sector)) else None
    
    for deal in deals:
        # Sector filter
        if sector_matches:
            if not _matches_sector(deal, "Sector", sector_matches):
                continue
        
        # Status filter
        if status and not _is_wildcard(status):
            deal_status = _get_val(deal, "Deal Status")
            if not deal_status or deal_status.lower() != status.lower():
                continue
        
        # Stage filter
        if stage and not _is_wildcard(stage):
            deal_stage = _get_val(deal, "Deal Stage")
            if not deal_stage:
                continue
            if stage.lower() not in deal_stage.lower():
                continue
        
        # Date range filter (on Tentative Close Date)
        if date_range:
            start, end = date_range
            if not _in_date_range(deal, "Tentative Close Date", start, end):
                continue
        
        # Owner filter
        if owner and not _is_wildcard(owner):
            deal_owner = _get_val(deal, "Owner Code")
            if not deal_owner or owner.lower() not in deal_owner.lower():
                continue
        
        # Probability filter
        if probability and not _is_wildcard(probability):
            deal_prob = _get_val(deal, "Closure Probability")
            if not deal_prob or deal_prob.lower() != probability.lower():
                continue
        
        # Client code filter
        if client_code and not _is_wildcard(client_code):
            deal_client = _get_val(deal, "Client Code")
            if not deal_client or client_code.lower() not in deal_client.lower():
                continue
        
        # Build clean output record
        results.append(_format_deal(deal))
    
    return results


def _format_deal(deal):
    """Format a deal record for output."""
    return {
        "name": deal.get("_name", ""),
        "owner": _get_val(deal, "Owner Code"),
        "client": _get_val(deal, "Client Code"),
        "status": _get_val(deal, "Deal Status"),
        "close_date": _get_val(deal, "Close Date"),
        "probability": _get_val(deal, "Closure Probability"),
        "value": _get_val(deal, "Deal Value"),
        "tentative_close_date": _get_val(deal, "Tentative Close Date"),
        "stage": _get_val(deal, "Deal Stage"),
        "product": _get_val(deal, "Product Deal"),
        "sector": _get_val(deal, "Sector"),
        "created_date": _get_val(deal, "Created Date"),
    }


def get_work_orders(sector=None, status=None, nature=None, date_range=None,
                    execution_status=None, type_of_work=None):
    """
    Query work orders with optional filters.
    
    Args:
        sector: Sector name or alias
        status: WO Status filter (Open/Closed)
        nature: Nature of Work filter (One time Project, etc.)
        date_range: Tuple of (start, end) ISO strings, applied to PO Date
        execution_status: Execution Status filter (Completed, Ongoing, etc.)
        type_of_work: Type of Work filter (substring match)
    
    Returns:
        list[dict]: Filtered work order records
    """
    work_orders = _fetch_work_orders()
    results = []
    
    sector_matches = resolve_sector(sector) if (sector and not _is_wildcard(sector)) else None
    
    for wo in work_orders:
        if sector_matches:
            if not _matches_sector(wo, "Sector", sector_matches):
                continue
        
        if status and not _is_wildcard(status):
            wo_status = _get_val(wo, "WO Status")
            if not wo_status or wo_status.lower() != status.lower():
                continue
        
        if nature and not _is_wildcard(nature):
            wo_nature = _get_val(wo, "Nature of Work")
            if not wo_nature or nature.lower() not in wo_nature.lower():
                continue
        
        if date_range:
            start, end = date_range
            if not _in_date_range(wo, "PO Date", start, end):
                continue
        
        if execution_status and not _is_wildcard(execution_status):
            wo_exec = _get_val(wo, "Execution Status") or ""
            status_lower = execution_status.lower().strip()
            
            if status_lower in ("overdue", "delayed", "delay", "behind schedule", "behind"):
                # Overdue/Delayed: use the deterministic is_work_order_overdue check (Python date comparison)
                # Also includes paused/stuck/client-pending WOs as operationally blocked
                if not (is_work_order_overdue(wo) or
                        "pause" in wo_exec.lower() or
                        "struck" in wo_exec.lower() or
                        "pending" in wo_exec.lower()):
                    continue
            else:
                if status_lower not in wo_exec.lower():
                    continue
        
        if type_of_work and not _is_wildcard(type_of_work):
            wo_type = _get_val(wo, "Type of Work")
            if not wo_type or type_of_work.lower() not in wo_type.lower():
                continue
        
        results.append(_format_work_order(wo))
    
    return results


def _format_work_order(wo):
    """Format a work order record for output. Includes pre-computed is_overdue flag."""
    return {
        "name": wo.get("_name", ""),
        "customer": _get_val(wo, "Customer Code"),
        "serial": _get_val(wo, "Serial Number"),
        "nature": _get_val(wo, "Nature of Work"),
        "execution_status": _get_val(wo, "Execution Status"),
        "sector": _get_val(wo, "Sector"),
        "type_of_work": _get_val(wo, "Type of Work"),
        "po_date": _get_val(wo, "PO Date"),
        "start_date": _get_val(wo, "Probable Start Date"),
        "end_date": _get_val(wo, "Probable End Date"),
        "amount_excl_gst": _get_val(wo, "Amount Excl GST"),
        "amount_incl_gst": _get_val(wo, "Amount Incl GST"),
        "billed_excl_gst": _get_val(wo, "Billed Excl GST"),
        "billed_incl_gst": _get_val(wo, "Billed Incl GST"),
        "collected": _get_val(wo, "Collected Amount"),
        "amount_receivable": _get_val(wo, "Amount Receivable"),
        "invoice_status": _get_val(wo, "Invoice Status"),
        "wo_status": _get_val(wo, "WO Status"),
        "billing_status": _get_val(wo, "Billing Status"),
        "software_platform": _get_val(wo, "Software Platform"),
        "bd_personnel": _get_val(wo, "BD Personnel"),
        # Pre-computed boolean — deterministic Python date check, never delegated to LLM
        "is_overdue": is_work_order_overdue(wo),
    }


# ─── Data Quality Summary ───

def get_data_quality_summary(board="both"):
    """
    Generate a data quality summary for one or both boards.
    
    Args:
        board: "deals", "work_orders", or "both"
    
    Returns:
        dict with quality metrics per board
    """
    result = {}
    
    if board in ("deals", "both"):
        deals = _fetch_deals()
        total = len(deals)
        
        if total == 0:
            result["deals"] = {"total_records": 0, "message": "No deals found on the board."}
        else:
            # Count missing values for key fields
            missing_value = sum(1 for d in deals if _get_val(d, "Deal Value") is None)
            missing_close = sum(1 for d in deals if _get_val(d, "Close Date") is None)
            missing_tentative = sum(1 for d in deals if _get_val(d, "Tentative Close Date") is None)
            missing_probability = sum(1 for d in deals if _get_val(d, "Closure Probability") is None)
            missing_sector = sum(1 for d in deals if _get_val(d, "Sector") is None)
            missing_owner = sum(1 for d in deals if _get_val(d, "Owner Code") is None)
            missing_product = sum(1 for d in deals if _get_val(d, "Product Deal") is None)
            missing_stage = sum(1 for d in deals if _get_val(d, "Deal Stage") is None)
            
            # Parse failures
            parse_fails = 0
            for d in deals:
                for key, val in d.items():
                    if isinstance(val, dict) and val.get("parse_failed"):
                        parse_fails += 1
            
            result["deals"] = {
                "total_records": total,
                "missing_deal_value": f"{missing_value}/{total} ({100*missing_value/total:.0f}%)",
                "missing_close_date": f"{missing_close}/{total} ({100*missing_close/total:.0f}%)",
                "missing_tentative_close_date": f"{missing_tentative}/{total} ({100*missing_tentative/total:.0f}%)",
                "missing_probability": f"{missing_probability}/{total} ({100*missing_probability/total:.0f}%)",
                "missing_sector": f"{missing_sector}/{total} ({100*missing_sector/total:.0f}%)",
                "missing_owner": f"{missing_owner}/{total} ({100*missing_owner/total:.0f}%)",
                "missing_product_deal": f"{missing_product}/{total} ({100*missing_product/total:.0f}%)",
                "missing_deal_stage": f"{missing_stage}/{total} ({100*missing_stage/total:.0f}%)",
                "records_with_parse_errors": parse_fails,
                "caveat": (
                    f"Deal value is missing for {100*missing_value/total:.0f}% of records "
                    f"(mostly Won deals at Lead Generated stage). "
                    f"Close Date (actual) is missing for {100*missing_close/total:.0f}% of records. "
                    f"Pipeline totals based on deal value will be understated."
                ),
            }
    
    if board in ("work_orders", "both"):
        wos = _fetch_work_orders()
        total = len(wos)
        
        if total == 0:
            result["work_orders"] = {"total_records": 0, "message": "No work orders found on the board."}
        else:
            missing_exec = sum(1 for w in wos if _get_val(w, "Execution Status") is None)
            missing_amount = sum(1 for w in wos if _get_val(w, "Amount Excl GST") is None)
            missing_billed = sum(1 for w in wos if _get_val(w, "Billed Excl GST") is None)
            missing_collected = sum(1 for w in wos if _get_val(w, "Collected Amount") is None)
            missing_sector = sum(1 for w in wos if _get_val(w, "Sector") is None)
            missing_dates = sum(1 for w in wos if _get_val(w, "Probable Start Date") is None)
            
            parse_fails = 0
            for w in wos:
                for key, val in w.items():
                    if isinstance(val, dict) and val.get("parse_failed"):
                        parse_fails += 1
            
            result["work_orders"] = {
                "total_records": total,
                "missing_execution_status": f"{missing_exec}/{total} ({100*missing_exec/total:.0f}%)" if total else "N/A",
                "missing_amount": f"{missing_amount}/{total} ({100*missing_amount/total:.0f}%)" if total else "N/A",
                "missing_billed_value": f"{missing_billed}/{total} ({100*missing_billed/total:.0f}%)" if total else "N/A",
                "missing_collected": f"{missing_collected}/{total} ({100*missing_collected/total:.0f}%)" if total else "N/A",
                "missing_sector": f"{missing_sector}/{total} ({100*missing_sector/total:.0f}%)" if total else "N/A",
                "missing_start_date": f"{missing_dates}/{total} ({100*missing_dates/total:.0f}%)" if total else "N/A",
                "records_with_parse_errors": parse_fails,
            }
    
    return result


# ─── Cross-Board Summary ───

def get_cross_board_summary(sector=None):
    """
    Generate a combined view across Deals and Work Orders, joined by sector.
    Shows pipeline value alongside delivery status for a founder-level view.
    
    Args:
        sector: Optional sector filter
    
    Returns:
        dict with sector-level combined metrics
    """
    deals = get_deals(sector=sector) if sector else get_deals()
    wos = get_work_orders(sector=sector) if sector else get_work_orders()
    
    # Group by sector
    sectors = {}
    
    for deal in deals:
        s = (deal.get("sector") or "Unknown").strip()
        if s not in sectors:
            sectors[s] = {
                "sector": s,
                "deals": {"open": 0, "won": 0, "dead": 0, "on_hold": 0, "total": 0,
                          "pipeline_value": 0, "pipeline_count_with_value": 0,
                          "won_value": 0, "won_count_with_value": 0,
                          "stages": {}},
                "work_orders": {"total": 0, "completed": 0, "ongoing": 0, 
                                "not_started": 0, "paused": 0,
                                "total_amount": 0, "total_billed": 0, "total_collected": 0},
            }
        
        sec = sectors[s]
        status = (deal.get("status") or "").lower()
        stage = deal.get("stage") or ""
        value = deal.get("value")
        
        sec["deals"]["total"] += 1
        
        if status == "open":
            sec["deals"]["open"] += 1
            if value is not None:
                sec["deals"]["pipeline_value"] += value
                sec["deals"]["pipeline_count_with_value"] += 1
        elif status == "won":
            sec["deals"]["won"] += 1
            if value is not None:
                sec["deals"]["won_value"] += value
                sec["deals"]["won_count_with_value"] += 1
        elif status == "dead":
            sec["deals"]["dead"] += 1
        elif status == "on hold":
            sec["deals"]["on_hold"] += 1
        
        sec["deals"]["stages"][stage] = sec["deals"]["stages"].get(stage, 0) + 1
    
    for wo in wos:
        s = (wo.get("sector") or "Unknown").strip()
        if s not in sectors:
            sectors[s] = {
                "sector": s,
                "deals": {"open": 0, "won": 0, "dead": 0, "on_hold": 0, "total": 0,
                          "pipeline_value": 0, "pipeline_count_with_value": 0,
                          "won_value": 0, "won_count_with_value": 0,
                          "stages": {}},
                "work_orders": {"total": 0, "completed": 0, "ongoing": 0,
                                "not_started": 0, "paused": 0,
                                "total_amount": 0, "total_billed": 0, "total_collected": 0},
            }
        
        sec = sectors[s]
        exec_status = (wo.get("execution_status") or "").lower()
        
        sec["work_orders"]["total"] += 1
        
        if "completed" in exec_status or "partial completed" in exec_status:
            sec["work_orders"]["completed"] += 1
        elif "ongoing" in exec_status or "executed" in exec_status:
            sec["work_orders"]["ongoing"] += 1
        elif "not started" in exec_status or "pending" in exec_status:
            sec["work_orders"]["not_started"] += 1
        elif "pause" in exec_status or "struck" in exec_status:
            sec["work_orders"]["paused"] += 1
        
        if wo.get("amount_excl_gst"):
            sec["work_orders"]["total_amount"] += wo["amount_excl_gst"]
        if wo.get("billed_excl_gst"):
            sec["work_orders"]["total_billed"] += wo["billed_excl_gst"]
        if wo.get("collected"):
            sec["work_orders"]["total_collected"] += wo["collected"]
    
    return {
        "sectors": sectors,
        "total_deals": len(deals),
        "total_work_orders": len(wos),
        "sector_count": len(sectors),
    }


# ─── Leadership Summary ───

def generate_leadership_summary(period=None, sector=None):
    """
    Generate a leadership-ready brief.
    
    Args:
        period: "this_quarter", "last_quarter", or None (defaults to this quarter)
        sector: Optional sector filter
    
    Returns:
        str: A formatted text summary ready for Slack/email
    """
    # Determine date range
    if period == "last_quarter":
        q_num, q_start, q_end = get_last_quarter()
        period_label = f"Q{q_num} {q_start[:4]}"
    else:
        q_num, q_start, q_end = get_current_quarter()
        period_label = f"Q{q_num} {q_start[:4]}"
    
    # Get data
    date_range = (q_start, q_end)
    
    all_deals = get_deals(sector=sector)
    pipeline_deals = get_deals(sector=sector, status="Open", date_range=date_range)
    won_deals = get_deals(sector=sector, status="Won")
    
    all_wos = get_work_orders(sector=sector)
    
    sector_label = sector.title() if sector else "All Sectors"
    
    # Pipeline metrics
    pipeline_total = sum(d["value"] for d in pipeline_deals if d.get("value"))
    pipeline_count = len(pipeline_deals)
    pipeline_with_value = sum(1 for d in pipeline_deals if d.get("value"))
    pipeline_missing_value = pipeline_count - pipeline_with_value
    
    # Stage breakdown for pipeline
    stage_counts = {}
    for d in pipeline_deals:
        stage = d.get("stage", "Unknown")
        stage_counts[stage] = stage_counts.get(stage, 0) + 1
    
    # Won deals
    won_total_value = sum(d["value"] for d in won_deals if d.get("value"))
    won_count = len(won_deals)
    
    # Work order status
    wo_completed = sum(1 for w in all_wos if (w.get("execution_status") or "").lower() in 
                       ("completed", "partial completed"))
    wo_ongoing = sum(1 for w in all_wos if (w.get("execution_status") or "").lower() in 
                     ("ongoing", "executed until current month"))
    wo_paused = sum(1 for w in all_wos if "pause" in (w.get("execution_status") or "").lower() or
                    "struck" in (w.get("execution_status") or "").lower())
    wo_not_started = sum(1 for w in all_wos if "not started" in (w.get("execution_status") or "").lower())
    
    wo_total_amount = sum(w.get("amount_excl_gst", 0) or 0 for w in all_wos)
    wo_total_billed = sum(w.get("billed_excl_gst", 0) or 0 for w in all_wos)
    wo_total_collected = sum(w.get("collected", 0) or 0 for w in all_wos)
    
    # Format currency
    def fmt_inr(val):
        if val >= 10_000_000:
            return f"₹{val/10_000_000:.1f}Cr"
        elif val >= 100_000:
            return f"₹{val/100_000:.1f}L"
        else:
            return f"₹{val:,.0f}"
    
    # Build summary
    lines = []
    lines.append(f"📊 Leadership Update — {sector_label} | {period_label}")
    lines.append("=" * 50)
    
    # Pipeline headline
    lines.append("")
    lines.append(f"**Pipeline ({period_label})**")
    lines.append(f"{pipeline_count} open deals with tentative close this quarter, "
                 f"total pipeline value: {fmt_inr(pipeline_total)}")
    
    if stage_counts:
        lines.append("Stage breakdown:")
        for stage, count in sorted(stage_counts.items()):
            lines.append(f"  • {stage}: {count} deals")
    
    # Won deals
    lines.append("")
    lines.append(f"**Won Deals (all-time)**")
    lines.append(f"{won_count} deals won, total value: {fmt_inr(won_total_value)}")
    
    # Operations
    lines.append("")
    lines.append(f"**Operations (Work Orders)**")
    lines.append(f"{len(all_wos)} total work orders")
    lines.append(f"  • Completed: {wo_completed}")
    lines.append(f"  • Ongoing: {wo_ongoing}")
    lines.append(f"  • Not started: {wo_not_started}")
    if wo_paused > 0:
        lines.append(f"  • Paused/Stuck: {wo_paused}")
    
    lines.append("")
    lines.append(f"Financials: {fmt_inr(wo_total_amount)} total WO value, "
                 f"{fmt_inr(wo_total_billed)} billed, {fmt_inr(wo_total_collected)} collected")
    
    if wo_total_amount > 0:
        billing_pct = 100 * wo_total_billed / wo_total_amount
        collection_pct = 100 * wo_total_collected / wo_total_amount if wo_total_amount > 0 else 0
        lines.append(f"Billing rate: {billing_pct:.0f}% | Collection rate: {collection_pct:.0f}%")
    
    # Data quality caveat
    all_deals_total = len(all_deals)
    all_missing_value = sum(1 for d in all_deals if not d.get("value"))
    
    if pipeline_missing_value > 0 or all_missing_value > 0:
        lines.append("")
        lines.append(f"⚠️ Data caveat: {all_missing_value}/{all_deals_total} deals are missing "
                     f"deal value ({100*all_missing_value/all_deals_total:.0f}% of total). "
                     f"Pipeline totals may be understated.")
        if pipeline_missing_value > 0:
            lines.append(f"   Of the {pipeline_count} pipeline deals this quarter, "
                         f"{pipeline_missing_value} have no value assigned.")
    
    return "\n".join(lines)


# ─── Clear Cache ───

def clear_cache():
    """Force refresh on next query."""
    global _cache
    _cache = {}


# ─── Pre-computed Summary Helpers (deterministic, never delegated to LLM) ───

def _fmt_inr(val):
    """Format a rupee value in Indian notation (Lakhs/Crores)."""
    if val is None:
        return "N/A"
    if val >= 10_000_000:
        return f"₹{val/10_000_000:.2f} Cr"
    elif val >= 100_000:
        return f"₹{val/100_000:.2f} L"
    else:
        return f"₹{val:,.0f}"


def generate_deals_summary(deals):
    """Pre-compute all deal metrics in Python. Nothing left for the LLM to calculate.
    
    Args:
        deals: list[dict] of formatted deal records from get_deals()
    
    Returns:
        dict with pre-computed counts, sums, rates, and caveats.
    """
    total = len(deals)
    if total == 0:
        return {"total": 0, "message": "No deals found matching the query."}
    
    status_counts = {"Open": 0, "Won": 0, "Dead": 0, "On Hold": 0, "Other": 0}
    stage_counts = {}
    sector_counts = {}
    
    pipeline_value = 0.0
    pipeline_count_with_value = 0
    won_value = 0.0
    won_count_with_value = 0
    missing_value = 0
    missing_close_date = 0
    
    for d in deals:
        status = (d.get("status") or "").strip()
        stage = (d.get("stage") or "Unknown").strip()
        sector = (d.get("sector") or "Unknown").strip()
        value = d.get("value")
        
        # Status counts
        if status in status_counts:
            status_counts[status] += 1
        else:
            status_counts["Other"] += 1
        
        # Stage counts
        stage_counts[stage] = stage_counts.get(stage, 0) + 1
        
        # Sector counts
        sector_counts[sector] = sector_counts.get(sector, 0) + 1
        
        # Missing value tracking
        if value is None:
            missing_value += 1
        
        if not d.get("tentative_close_date") and not d.get("close_date"):
            missing_close_date += 1
        
        # Financial aggregations
        if status == "Open":
            if value is not None:
                pipeline_value += value
                pipeline_count_with_value += 1
        elif status == "Won":
            if value is not None:
                won_value += value
                won_count_with_value += 1
    
    missing_value_pct = round(100 * missing_value / total, 1) if total else 0
    
    return {
        "total": total,
        "status_counts": {k: v for k, v in status_counts.items() if v > 0},
        "stage_counts": stage_counts,
        "sector_counts": sector_counts,
        "pipeline_value_inr": _fmt_inr(pipeline_value),
        "pipeline_value_raw": pipeline_value,
        "pipeline_deals_with_value": pipeline_count_with_value,
        "pipeline_deals_missing_value": status_counts["Open"] - pipeline_count_with_value,
        "won_value_inr": _fmt_inr(won_value),
        "won_value_raw": won_value,
        "won_deals_with_value": won_count_with_value,
        "won_deals_missing_value": status_counts["Won"] - won_count_with_value,
        "missing_value_count": missing_value,
        "missing_value_pct": missing_value_pct,
        "missing_close_date_count": missing_close_date,
        "data_caveat": (
            f"{missing_value}/{total} deals are missing deal value ({missing_value_pct}%). "
            "Pipeline totals shown may be understated."
        ) if missing_value > 0 else None,
    }


def generate_work_orders_summary(work_orders, today_str=None):
    """Pre-compute all work order metrics in Python. Nothing left for the LLM to calculate.
    
    Args:
        work_orders: list[dict] of formatted work order records from get_work_orders()
        today_str: Today's date as YYYY-MM-DD. Defaults to date.today().
    
    Returns:
        dict with pre-computed counts, sums, billing rates, and overdue records.
    """
    if today_str is None:
        today_str = date.today().isoformat()
    
    total = len(work_orders)
    if total == 0:
        return {
            "total": 0,
            "message": "No work orders found matching the query.",
            "overdue_summary": {"overdue_count": 0, "overdue_records": []},
        }
    
    exec_counts = {}
    sector_counts = {}
    
    total_amount = 0.0
    total_billed = 0.0
    total_collected = 0.0
    total_receivable = 0.0
    
    overdue_records = []
    
    for wo in work_orders:
        exec_status = (wo.get("execution_status") or "Unknown").strip()
        sector = (wo.get("sector") or "Unknown").strip()
        
        exec_counts[exec_status] = exec_counts.get(exec_status, 0) + 1
        sector_counts[sector] = sector_counts.get(sector, 0) + 1
        
        total_amount += wo.get("amount_excl_gst") or 0
        total_billed += wo.get("billed_excl_gst") or 0
        total_collected += wo.get("collected") or 0
        total_receivable += wo.get("amount_receivable") or 0
        
        # Overdue check — deterministic Python comparison, not delegated to LLM
        # Use the is_overdue flag that was already computed at format time
        if wo.get("is_overdue"):
            overdue_records.append({
                "name": wo.get("name"),
                "serial": wo.get("serial"),
                "sector": wo.get("sector"),
                "end_date": wo.get("end_date"),
                "execution_status": wo.get("execution_status"),
                "days_overdue": _days_overdue(wo.get("end_date"), today_str),
                "amount_excl_gst": wo.get("amount_excl_gst"),
                "wo_status": wo.get("wo_status"),
            })
    
    # Sort overdue records by most overdue first
    overdue_records.sort(key=lambda x: x.get("days_overdue", 0), reverse=True)
    
    billing_rate_pct = round(100 * total_billed / total_amount, 1) if total_amount > 0 else None
    collection_rate_pct = round(100 * total_collected / total_amount, 1) if total_amount > 0 else None
    
    return {
        "total": total,
        "execution_status_counts": exec_counts,
        "sector_counts": sector_counts,
        "total_amount_inr": _fmt_inr(total_amount),
        "total_amount_raw": total_amount,
        "total_billed_inr": _fmt_inr(total_billed),
        "total_billed_raw": total_billed,
        "total_collected_inr": _fmt_inr(total_collected),
        "total_collected_raw": total_collected,
        "total_receivable_inr": _fmt_inr(total_receivable),
        "billing_rate_pct": billing_rate_pct,
        "collection_rate_pct": collection_rate_pct,
        "overdue_summary": {
            "overdue_count": len(overdue_records),
            "overdue_records": overdue_records,
            "computed_as_of": today_str,
            "definition": (
                "Overdue = Probable End Date < today AND WO Status != Closed "
                "AND Execution Status does not contain 'Completed'"
            ),
        },
    }


def _days_overdue(end_date_str, today_str):
    """Return integer number of days overdue. Returns 0 if cannot be computed."""
    if not end_date_str or len(end_date_str) < 10:
        return 0
    try:
        end = date.fromisoformat(end_date_str[:10])
        today = date.fromisoformat(today_str)
        delta = (today - end).days
        return max(0, delta)
    except (ValueError, TypeError):
        return 0
