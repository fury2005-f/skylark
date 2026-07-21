"""
monday.com GraphQL client.
Handles API communication, pagination, rate limiting, and error handling.
"""
import json
import time
import requests
from config import MONDAY_API_URL, MONDAY_API_TOKEN, MONDAY_API_VERSION


class MondayAPIError(Exception):
    """Raised when a monday.com API call fails."""
    def __init__(self, message, recoverable=True):
        super().__init__(message)
        self.recoverable = recoverable


class MondayClient:
    """Client for querying monday.com boards via GraphQL."""
    
    def __init__(self, api_token=None):
        self.api_token = api_token or MONDAY_API_TOKEN
        if not self.api_token:
            raise MondayAPIError(
                "monday.com API token not configured. Set MONDAY_API_TOKEN in .env",
                recoverable=False
            )
        self.headers = {
            "Authorization": self.api_token,
            "Content-Type": "application/json",
            "API-Version": MONDAY_API_VERSION,
        }
        self.base_url = MONDAY_API_URL
    
    def _execute(self, query, variables=None, retries=3):
        """Execute a GraphQL query with retry logic for transient errors."""
        payload = {"query": query}
        if variables:
            payload["variables"] = variables
        
        last_error = None
        for attempt in range(retries):
            try:
                resp = requests.post(
                    self.base_url,
                    json=payload,
                    headers=self.headers,
                    timeout=30
                )
                
                # Rate limit
                if resp.status_code == 429:
                    wait = int(resp.headers.get("Retry-After", 10))
                    time.sleep(wait)
                    continue
                
                # Complexity budget exceeded
                if resp.status_code == 403:
                    time.sleep(60)
                    continue
                
                if resp.status_code != 200:
                    last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                    if attempt < retries - 1:
                        time.sleep(2 ** attempt)
                        continue
                    raise MondayAPIError(
                        f"monday.com API returned status {resp.status_code}. "
                        "This may be a temporary issue — try again in a moment."
                    )
                
                data = resp.json()
                
                if "errors" in data:
                    error_msg = data["errors"][0].get("message", "Unknown error")
                    if "complexity" in error_msg.lower():
                        time.sleep(30)
                        continue
                    raise MondayAPIError(
                        f"monday.com query error: {error_msg}"
                    )
                
                return data.get("data", {})
                
            except requests.exceptions.Timeout:
                last_error = "Request timed out"
                if attempt < retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                    
            except requests.exceptions.ConnectionError:
                last_error = "Connection failed"
                if attempt < retries - 1:
                    time.sleep(3)
                    continue
                    
            except MondayAPIError:
                raise
            except Exception as e:
                last_error = str(e)
                if attempt < retries - 1:
                    time.sleep(2)
                    continue
        
        raise MondayAPIError(
            f"I couldn't reach monday.com after {retries} attempts ({last_error}). "
            "Try again in a moment."
        )
    
    def get_board_columns(self, board_id):
        """Get column definitions for a board."""
        query = f"""
        query {{
            boards(ids: [{board_id}]) {{
                name
                columns {{
                    id
                    title
                    type
                }}
            }}
        }}
        """
        data = self._execute(query)
        boards = data.get("boards", [])
        if not boards:
            raise MondayAPIError(f"Board {board_id} not found.")
        return boards[0]
    
    def get_all_items(self, board_id, columns_to_fetch=None):
        """
        Fetch all items from a board with pagination.
        Returns a list of raw item dicts with column_values.
        """
        all_items = []
        cursor = None
        page = 0
        
        while True:
            page += 1
            if cursor:
                query = f"""
                query {{
                    next_items_page(limit: 200, cursor: "{cursor}") {{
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
                """
            else:
                query = f"""
                query {{
                    boards(ids: [{board_id}]) {{
                        items_page(limit: 200) {{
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
                """
            
            data = self._execute(query)
            
            if cursor:
                page_data = data.get("next_items_page", {})
            else:
                boards = data.get("boards", [])
                if not boards:
                    raise MondayAPIError(f"Board {board_id} not found.")
                page_data = boards[0].get("items_page", {})
            
            items = page_data.get("items", [])
            all_items.extend(items)
            
            cursor = page_data.get("cursor")
            if not cursor or not items:
                break
            
            # Small delay between pages
            time.sleep(0.3)
        
        return all_items
    
    def get_board_data(self, board_id):
        """
        Get complete board data: columns + all items.
        Returns (column_map, items) where column_map is {col_id: col_title}.
        """
        # Get columns first
        board_info = self.get_board_columns(board_id)
        column_map = {
            col["id"]: col["title"]
            for col in board_info.get("columns", [])
        }
        
        # Get all items
        items = self.get_all_items(board_id)
        
        return column_map, items
