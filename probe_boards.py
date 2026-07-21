"""
Probe monday.com boards to capture the actual GraphQL response structure.
This is a one-time script to understand column_values format before building the data layer.
"""
import requests
import json
import os

API_TOKEN = "eyJhbGciOiJIUzI1NiJ9.eyJ0aWQiOjY4NDg1Nzg2NiwiYWFpIjoxMSwidWlkIjoxMTA0NzAxMTgsImlhZCI6IjIwMjYtMDctMjFUMDg6MzM6MTYuMDI3WiIsInBlciI6Im1lOndyaXRlIiwiYWN0aWQiOjM2MTMxMjMzLCJyZ24iOiJhcHNlMiJ9.s34aYBhMt5fZzmCE2nu7qybR2ad5e6vvXfQXzHThgDk"
API_URL = "https://api.monday.com/v2"

WORK_ORDERS_BOARD_ID = "5030092832"
DEALS_BOARD_ID = "5030093894"

headers = {
    "Authorization": API_TOKEN,
    "Content-Type": "application/json",
    "API-Version": "2024-10"
}

def query_board(board_id, board_name):
    """Query a board to get its columns and first 3 items with full column_values structure."""
    
    # First, get the board columns
    columns_query = f'''
    query {{
        boards(ids: [{board_id}]) {{
            name
            columns {{
                id
                title
                type
                settings_str
            }}
        }}
    }}
    '''
    
    print(f"\n{'='*60}")
    print(f"BOARD: {board_name} (ID: {board_id})")
    print(f"{'='*60}")
    
    resp = requests.post(API_URL, json={"query": columns_query}, headers=headers)
    print(f"\nHTTP Status: {resp.status_code}")
    
    if resp.status_code != 200:
        print(f"Error: {resp.text}")
        return
    
    data = resp.json()
    if "errors" in data:
        print(f"GraphQL Errors: {json.dumps(data['errors'], indent=2)}")
        return
        
    board_data = data.get("data", {}).get("boards", [{}])[0]
    print(f"\nBoard Name: {board_data.get('name', 'N/A')}")
    
    columns = board_data.get("columns", [])
    print(f"\nColumns ({len(columns)}):")
    for col in columns:
        print(f"  {col['id']:30s} | {col['type']:15s} | {col['title']}")
    
    # Now get first 3 items with column_values
    items_query = f'''
    query {{
        boards(ids: [{board_id}]) {{
            items_page(limit: 3) {{
                cursor
                items {{
                    id
                    name
                    column_values {{
                        id
                        type
                        text
                        value
                    }}
                }}
            }}
        }}
    }}
    '''
    
    resp2 = requests.post(API_URL, json={"query": items_query}, headers=headers)
    if resp2.status_code != 200:
        print(f"\nItems query error: {resp2.text}")
        return
    
    items_data = resp2.json()
    if "errors" in items_data:
        print(f"\nItems GraphQL Errors: {json.dumps(items_data['errors'], indent=2)}")
        return
    
    page = items_data.get("data", {}).get("boards", [{}])[0].get("items_page", {})
    cursor = page.get("cursor")
    items = page.get("items", [])
    
    print(f"\nCursor: {cursor}")
    print(f"Items returned: {len(items)}")
    
    for item in items:
        print(f"\n--- Item: {item['name']} (ID: {item['id']}) ---")
        for cv in item.get("column_values", []):
            text_preview = (cv.get("text") or "")[:80]
            value_preview = (cv.get("value") or "")[:120]
            print(f"  {cv['id']:30s} | type={cv['type']:15s} | text={text_preview}")
            if value_preview:
                print(f"  {'':30s} | value={value_preview}")
    
    # Save full response for reference
    output_file = f"graphql_response_{board_name.lower().replace(' ', '_')}.json"
    with open(output_file, 'w') as f:
        json.dump({
            "columns": columns,
            "sample_items": items_data.get("data", {}),
            "cursor": cursor
        }, f, indent=2)
    print(f"\nFull response saved to {output_file}")


if __name__ == "__main__":
    query_board(DEALS_BOARD_ID, "Deals")
    query_board(WORK_ORDERS_BOARD_ID, "Work_Orders")
