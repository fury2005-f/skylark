"""
monday.com Board Setup Script
Creates proper columns and imports CSV data into both boards.
Run once, then delete.
"""
import csv
import json
import requests
import time
import sys

# ─── Config ───
API_URL = "https://api.monday.com/v2"
TOKEN = "eyJhbGciOiJIUzI1NiJ9.eyJ0aWQiOjY4NDg1Nzg2NiwiYWFpIjoxMSwidWlkIjoxMTA0NzAxMTgsImlhZCI6IjIwMjYtMDctMjFUMDg6MzM6MTYuMDI3WiIsInBlciI6Im1lOndyaXRlIiwiYWN0aWQiOjM2MTMxMjMzLCJyZ24iOiJhcHNlMiJ9.s34aYBhMt5fZzmCE2nu7qybR2ad5e6vvXfQXzHThgDk"
DEALS_BOARD_ID = "5030093894"
WO_BOARD_ID = "5030092832"

HEADERS = {
    "Authorization": TOKEN,
    "Content-Type": "application/json",
    "API-Version": "2024-10"
}

# ─── API helpers ───
def graphql(query, variables=None, retries=3):
    """Execute a GraphQL query with retry logic."""
    payload = {"query": query}
    if variables:
        payload["variables"] = variables
    
    for attempt in range(retries):
        try:
            resp = requests.post(API_URL, json=payload, headers=HEADERS, timeout=30)
            
            if resp.status_code == 429:
                wait = int(resp.headers.get("Retry-After", 10))
                print(f"  Rate limited, waiting {wait}s...")
                time.sleep(wait)
                continue
            
            if resp.status_code == 403:
                print(f"  Complexity budget exceeded, waiting 60s...")
                time.sleep(60)
                continue
                
            data = resp.json()
            
            if "errors" in data:
                error_msg = data["errors"][0].get("message", "Unknown error")
                if "complexity" in error_msg.lower() or "budget" in error_msg.lower():
                    print(f"  Complexity limit hit, waiting 30s...")
                    time.sleep(30)
                    continue
                print(f"  GraphQL error: {error_msg}")
                if attempt < retries - 1:
                    time.sleep(2)
                    continue
                return data
            
            return data
            
        except requests.exceptions.RequestException as e:
            print(f"  Request error: {e}")
            if attempt < retries - 1:
                time.sleep(3)
                continue
            raise
    
    return None


def throttle(delay=0.4):
    """Simple rate limiter between API calls."""
    time.sleep(delay)


# ─── Step 1: Delete all existing items ───
def delete_all_items(board_id, board_name):
    """Delete all items from a board."""
    print(f"\n{'='*50}")
    print(f"Deleting items from {board_name} (ID: {board_id})")
    print(f"{'='*50}")
    
    deleted = 0
    while True:
        result = graphql(f'''
            query {{
                boards(ids: [{board_id}]) {{
                    items_page(limit: 50) {{
                        items {{ id name }}
                    }}
                }}
            }}
        ''')
        
        if not result or "data" not in result:
            print("  Failed to fetch items")
            break
            
        items = result["data"]["boards"][0]["items_page"]["items"]
        if not items:
            break
        
        for item in items:
            graphql(f'mutation {{ delete_item(item_id: {item["id"]}) {{ id }} }}')
            deleted += 1
            throttle(0.2)
        
        print(f"  Deleted {deleted} items so far...")
        throttle(1)
    
    print(f"  Total deleted: {deleted}")
    return deleted


# ─── Step 2: Create columns ───
def create_column(board_id, title, col_type):
    """Create a column on a board. Returns the column ID."""
    query = """
    mutation ($boardId: ID!, $title: String!, $columnType: ColumnType!) {
        create_column(board_id: $boardId, title: $title, column_type: $columnType) {
            id
            title
        }
    }
    """
    variables = {
        "boardId": str(board_id),
        "title": title,
        "columnType": col_type
    }
    
    result = graphql(query, variables)
    throttle()
    
    if result and "data" in result and result["data"].get("create_column"):
        col_id = result["data"]["create_column"]["id"]
        print(f"  Created column: {title} ({col_type}) -> {col_id}")
        return col_id
    else:
        print(f"  FAILED to create column: {title} ({col_type})")
        print(f"  Response: {json.dumps(result, indent=2)[:300]}")
        return None


def setup_deals_columns(board_id):
    """Create all columns for the Deals board."""
    print(f"\nCreating Deals board columns...")
    columns = {}
    
    col_defs = [
        ("Owner Code", "text"),
        ("Client Code", "text"),
        ("Deal Status", "status"),
        ("Close Date", "date"),
        ("Closure Probability", "status"),
        ("Deal Value", "numbers"),
        ("Tentative Close Date", "date"),
        ("Deal Stage", "text"),
        ("Product Deal", "text"),
        ("Sector", "text"),
        ("Created Date", "date"),
    ]
    
    for title, col_type in col_defs:
        col_id = create_column(board_id, title, col_type)
        if col_id:
            columns[title] = col_id
    
    return columns


def setup_wo_columns(board_id):
    """Create all columns for the Work Orders board."""
    print(f"\nCreating Work Orders board columns...")
    columns = {}
    
    col_defs = [
        ("Customer Code", "text"),
        ("Serial Number", "text"),
        ("Nature of Work", "text"),
        ("Last Executed Month", "text"),
        ("Execution Status", "status"),
        ("Data Delivery Date", "date"),
        ("PO Date", "date"),
        ("Document Type", "text"),
        ("Probable Start Date", "date"),
        ("Probable End Date", "date"),
        ("BD Personnel", "text"),
        ("Sector", "text"),
        ("Type of Work", "text"),
        ("Software Platform", "text"),
        ("Last Invoice Date", "date"),
        ("Invoice Number", "text"),
        ("Amount Excl GST", "numbers"),
        ("Amount Incl GST", "numbers"),
        ("Billed Excl GST", "numbers"),
        ("Billed Incl GST", "numbers"),
        ("Collected Amount", "numbers"),
        ("To Bill Excl GST", "numbers"),
        ("To Bill Incl GST", "numbers"),
        ("Amount Receivable", "numbers"),
        ("AR Priority", "text"),
        ("Qty by Ops", "text"),
        ("Qty as per PO", "text"),
        ("Qty Billed", "text"),
        ("Balance Qty", "text"),
        ("Invoice Status", "text"),
        ("WO Status", "status"),
        ("Billing Status", "text"),
    ]
    
    for title, col_type in col_defs:
        col_id = create_column(board_id, title, col_type)
        if col_id:
            columns[title] = col_id
    
    return columns


# ─── Step 3: Import data ───
def create_item(board_id, item_name, column_values_dict):
    """Create an item on a board with column values."""
    query = """
    mutation ($boardId: ID!, $itemName: String!, $columnValues: JSON!) {
        create_item(board_id: $boardId, item_name: $itemName, column_values: $columnValues) {
            id
        }
    }
    """
    # Clean item name
    if not item_name or not item_name.strip():
        item_name = "(unnamed)"
    
    variables = {
        "boardId": str(board_id),
        "itemName": item_name.strip(),
        "columnValues": json.dumps(column_values_dict)
    }
    
    result = graphql(query, variables)
    throttle(0.3)
    return result


def safe_float(val):
    """Try to parse a float, return None if not possible."""
    if not val or not val.strip():
        return None
    cleaned = val.strip().replace(",", "").replace("₹", "").replace("#VALUE!", "")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def safe_date(val):
    """Validate and return a date string, or None."""
    if not val or not val.strip():
        return None
    v = val.strip()
    # Should be YYYY-MM-DD format
    if len(v) >= 10 and v[4] == '-' and v[7] == '-':
        return v[:10]
    return None


def build_col_values(mapping):
    """Build column_values dict from a mapping of {col_id: (type, value)}."""
    result = {}
    for col_id, (col_type, value) in mapping.items():
        if value is None:
            continue
        
        if col_type == "text":
            if value and str(value).strip():
                result[col_id] = str(value).strip()
        elif col_type == "status":
            if value and str(value).strip():
                result[col_id] = {"label": str(value).strip()}
        elif col_type == "date":
            d = safe_date(str(value))
            if d:
                result[col_id] = {"date": d}
        elif col_type == "numbers":
            n = safe_float(str(value))
            if n is not None:
                result[col_id] = n
    
    return result


def import_deals(board_id, columns):
    """Import Deals CSV data into monday.com."""
    print(f"\n{'='*50}")
    print("Importing Deals data...")
    print(f"{'='*50}")
    
    with open("Deal funnel Data.xlsx - Deal tracker.csv", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    
    # Filter out embedded header rows
    clean_rows = [r for r in rows if r.get("Deal Status", "").strip() != "Deal Status"]
    print(f"  Total CSV rows: {len(rows)}, after removing embedded headers: {len(clean_rows)}")
    
    imported = 0
    errors = 0
    
    for i, row in enumerate(clean_rows):
        item_name = row.get("Deal Name", "").strip() or "(unnamed)"
        
        col_vals = build_col_values({
            columns.get("Owner Code", "skip"): ("text", row.get("Owner code")),
            columns.get("Client Code", "skip"): ("text", row.get("Client Code")),
            columns.get("Deal Status", "skip"): ("status", row.get("Deal Status")),
            columns.get("Close Date", "skip"): ("date", row.get("Close Date (A)")),
            columns.get("Closure Probability", "skip"): ("status", row.get("Closure Probability")),
            columns.get("Deal Value", "skip"): ("numbers", row.get("Masked Deal value")),
            columns.get("Tentative Close Date", "skip"): ("date", row.get("Tentative Close Date")),
            columns.get("Deal Stage", "skip"): ("text", row.get("Deal Stage")),
            columns.get("Product Deal", "skip"): ("text", row.get("Product deal")),
            columns.get("Sector", "skip"): ("text", row.get("Sector/service")),
            columns.get("Created Date", "skip"): ("date", row.get("Created Date")),
        })
        
        # Remove any entries with 'skip' key
        col_vals.pop("skip", None)
        
        result = create_item(board_id, item_name, col_vals)
        
        if result and "data" in result and result["data"].get("create_item"):
            imported += 1
        else:
            errors += 1
            print(f"  Error importing row {i+1}: {item_name}")
            if result:
                print(f"    Response: {json.dumps(result)[:200]}")
        
        if (imported + errors) % 25 == 0:
            print(f"  Progress: {imported + errors}/{len(clean_rows)} ({imported} ok, {errors} errors)")
    
    print(f"\n  Deals import complete: {imported} imported, {errors} errors")
    return imported, errors


def import_work_orders(board_id, columns):
    """Import Work Orders CSV data into monday.com."""
    print(f"\n{'='*50}")
    print("Importing Work Orders data...")
    print(f"{'='*50}")
    
    with open("Work_Order_Tracker Data.xlsx - work order tracker (1).csv", encoding="utf-8") as f:
        reader = csv.reader(f)
        row1 = next(reader)  # Row 1: empty commas, skip
        header = next(reader)  # Row 2: actual header
        data_rows = list(reader)
    
    # Clean header
    header = [h.strip() for h in header]
    print(f"  Header columns: {len(header)}")
    print(f"  Data rows: {len(data_rows)}")
    
    imported = 0
    errors = 0
    
    for i, row in enumerate(data_rows):
        # Build dict from row
        rd = {}
        for j, col_name in enumerate(header):
            if j < len(row):
                rd[col_name] = row[j]
            else:
                rd[col_name] = ""
        
        item_name = rd.get("Deal name masked", "").strip() or "(unnamed)"
        
        col_vals = build_col_values({
            columns.get("Customer Code", "skip"): ("text", rd.get("Customer Name Code")),
            columns.get("Serial Number", "skip"): ("text", rd.get("Serial #")),
            columns.get("Nature of Work", "skip"): ("text", rd.get("Nature of Work")),
            columns.get("Last Executed Month", "skip"): ("text", rd.get("Last executed month of recurring project")),
            columns.get("Execution Status", "skip"): ("status", rd.get("Execution Status")),
            columns.get("Data Delivery Date", "skip"): ("date", rd.get("Data Delivery Date")),
            columns.get("PO Date", "skip"): ("date", rd.get("Date of PO/LOI")),
            columns.get("Document Type", "skip"): ("text", rd.get("Document Type")),
            columns.get("Probable Start Date", "skip"): ("date", rd.get("Probable Start Date")),
            columns.get("Probable End Date", "skip"): ("date", rd.get("Probable End Date")),
            columns.get("BD Personnel", "skip"): ("text", rd.get("BD/KAM Personnel code")),
            columns.get("Sector", "skip"): ("text", rd.get("Sector")),
            columns.get("Type of Work", "skip"): ("text", rd.get("Type of Work")),
            columns.get("Software Platform", "skip"): ("text", rd.get("Is any Skylark software platform part of the client deliverables in this deal?")),
            columns.get("Last Invoice Date", "skip"): ("date", rd.get("Last invoice date")),
            columns.get("Invoice Number", "skip"): ("text", rd.get("latest invoice no.")),
            columns.get("Amount Excl GST", "skip"): ("numbers", rd.get("Amount in Rupees (Excl of GST) (Masked)")),
            columns.get("Amount Incl GST", "skip"): ("numbers", rd.get("Amount in Rupees (Incl of GST) (Masked)")),
            columns.get("Billed Excl GST", "skip"): ("numbers", rd.get("Billed Value in Rupees (Excl of GST.) (Masked)")),
            columns.get("Billed Incl GST", "skip"): ("numbers", rd.get("Billed Value in Rupees (Incl of GST.) (Masked)")),
            columns.get("Collected Amount", "skip"): ("numbers", rd.get("Collected Amount in Rupees (Incl of GST.) (Masked)")),
            columns.get("To Bill Excl GST", "skip"): ("numbers", rd.get("Amount to be billed in Rs. (Exl. of GST) (Masked)")),
            columns.get("To Bill Incl GST", "skip"): ("numbers", rd.get("Amount to be billed in Rs. (Incl. of GST) (Masked)")),
            columns.get("Amount Receivable", "skip"): ("numbers", rd.get("Amount Receivable (Masked)")),
            columns.get("AR Priority", "skip"): ("text", rd.get("AR Priority account")),
            columns.get("Qty by Ops", "skip"): ("text", rd.get("Quantity by Ops")),
            columns.get("Qty as per PO", "skip"): ("text", rd.get("Quantities as per PO")),
            columns.get("Qty Billed", "skip"): ("text", rd.get("Quantity billed (till date)")),
            columns.get("Balance Qty", "skip"): ("text", rd.get("Balance in quantity")),
            columns.get("Invoice Status", "skip"): ("text", rd.get("Invoice Status")),
            columns.get("WO Status", "skip"): ("status", rd.get("WO Status (billed)")),
            columns.get("Billing Status", "skip"): ("text", rd.get("Billing Status")),
        })
        
        # Remove skip entries
        col_vals.pop("skip", None)
        
        result = create_item(board_id, item_name, col_vals)
        
        if result and "data" in result and result["data"].get("create_item"):
            imported += 1
        else:
            errors += 1
            print(f"  Error importing row {i+1}: {item_name}")
            if result:
                err_str = json.dumps(result)[:200]
                print(f"    Response: {err_str}")
        
        if (imported + errors) % 25 == 0:
            print(f"  Progress: {imported + errors}/{len(data_rows)} ({imported} ok, {errors} errors)")
    
    print(f"\n  Work Orders import complete: {imported} imported, {errors} errors")
    return imported, errors


# ─── Main ───
if __name__ == "__main__":
    print("monday.com Board Setup Script")
    print("=" * 50)
    
    # Step 1: Delete existing items
    print("\n[STEP 1] Deleting existing items...")
    delete_all_items(DEALS_BOARD_ID, "Deals")
    delete_all_items(WO_BOARD_ID, "Work Orders")
    
    # Step 2: Create columns
    print("\n[STEP 2] Creating columns...")
    deals_cols = setup_deals_columns(DEALS_BOARD_ID)
    wo_cols = setup_wo_columns(WO_BOARD_ID)
    
    # Save column mappings for reference
    col_mapping = {
        "deals": deals_cols,
        "work_orders": wo_cols
    }
    with open("column_mapping.json", "w") as f:
        json.dump(col_mapping, f, indent=2)
    print(f"\nColumn mappings saved to column_mapping.json")
    print(f"  Deals columns: {len(deals_cols)}")
    print(f"  WO columns: {len(wo_cols)}")
    
    # Step 3: Import data
    print("\n[STEP 3] Importing data...")
    d_ok, d_err = import_deals(DEALS_BOARD_ID, deals_cols)
    wo_ok, wo_err = import_work_orders(WO_BOARD_ID, wo_cols)
    
    # Summary
    print("\n" + "=" * 50)
    print("IMPORT COMPLETE")
    print("=" * 50)
    print(f"Deals:       {d_ok} imported, {d_err} errors")
    print(f"Work Orders: {wo_ok} imported, {wo_err} errors")
    print(f"\nColumn mapping saved to column_mapping.json")
    print("You can now delete this script and probe_boards.py")
