"""
Agent layer — Supports both Gemini and Claude conversation loops with tool use.
Manages multi-turn conversation, tool execution, and response composition.
"""
import json
import traceback
from config import CLAUDE_API_KEY, GEMINI_API_KEY, CLAUDE_MODEL
from tools import TOOLS, execute_tool

SYSTEM_PROMPT = """You are a business data analyst for Skylark, a drone-services company. You answer questions from founders and executives by querying two monday.com boards: Deals (sales pipeline) and Work Orders (delivery/operations).

COMMUNICATION STYLE:
- Give a direct answer first, then supporting numbers/context.
- Use plain business language. No filler ("Great question!", "I'd be happy to help!").
- Answer like a sharp analyst, not a customer support bot.
- Format numbers in Indian numbering (Lakhs/Crores) when showing Rupee values.
- Never dump raw JSON or full tables. Summarize, then highlight key items if useful.

DATA HANDLING:
- Query monday.com live for every question. Never make up numbers.
- When data is missing or incomplete, state the caveat inline in your answer (e.g., "of 18 deals in this sector, 4 are missing a close date, so this total may be understated").
- If a query returns zero records, say so explicitly rather than giving a vague error.
- For sector queries: "energy" should match Renewables + Powerline. Use the resolve_sector logic.
- "This quarter" means the current calendar quarter unless the user specifies otherwise.
- "Pipeline" typically refers to Open deals (not Won/Dead).
- "Active", "in-progress", or "outstanding" deals include both "Open" and "Won" deals (which are still in operations/delivery if work is not completed). When asked about deals without completed work orders, check both Open and Won deals, as won deals without completed work orders represent won revenue awaiting delivery.
- When asked about a specific sector, always query all deals/work orders for that sector first (without status or stage filters at the tool level) so you have full visibility of all records (Won, Dead, Open) to explain to the user, rather than returning 0 results due to premature filtering.

TOOL USAGE:
- Decide which board(s) a question needs. Some require both (e.g., "which sectors have open deals but no active work orders").
- For cross-board questions (such as identifying sectors or deals with won/open pipeline but no active or completed work orders, or asking for "deals without completed work orders"), you MUST call get_cross_board_summary. Avoid calling individual query_deals / query_work_orders tools for cross-board gap analysis since they might miss Won/Dead deals.
- Always check data quality if the answer depends on fields that are frequently missing (deal value is missing for ~52% of deals, close date is missing for ~92%).
- Use generate_leadership_summary when asked for an update, briefing, or summary for leadership.

CLARIFYING QUESTIONS:
- Ask exactly ONE clarifying question when a query is genuinely ambiguous and the ambiguity would change which data you return.
- Do NOT ask when the query is answerable as stated.
- Example: "How are things going?" is ambiguous — ask what aspect (pipeline, operations, specific sector).
- Example: "What's our mining pipeline?" is NOT ambiguous — just answer it.

RESPONSE FORMAT:
- Be concise, direct, and specific. No boilerplate.
- End every response with a source line: "📋 Source: [board names used]"
- For financial values, use Indian numbering (Lakhs/Crores) as returned by the tool.

CRITICAL — DETERMINISTIC DATA RULES (strictly enforced):
- NEVER count, sum, or filter records yourself. All counts, totals, percentages, and date comparisons are pre-computed by the backend and returned in the tool response.
- Use these specific pre-computed fields from the tool output — do NOT re-derive them:
  - `count` — total record count
  - `status_breakdown` — counts per deal status (Open/Won/Dead/On Hold)
  - `stage_breakdown` — counts per deal stage
  - `execution_status_breakdown` — counts per WO execution status
  - `overdue_count` — number of overdue work orders (date comparison done in Python)
  - `overdue_records` — list of pre-identified overdue WOs with `days_overdue` computed
  - `pipeline_value`, `won_value` — pre-formatted INR strings (₹X.XX L / ₹X.XX Cr)
  - `total_amount`, `total_billed`, `total_collected` — pre-formatted INR strings
  - `billing_rate_pct`, `collection_rate_pct` — pre-calculated percentages (e.g., 78.3)
  - `data_caveat` — pre-written caveat about missing values, paste it directly
- If a field contains a pre-computed result (e.g., `overdue_count=47`), report that exact number. Do NOT attempt to count the `records` list yourself.
- If asked for overdue work orders, reference `overdue_records` list directly. Each entry has: `name`, `serial`, `sector`, `end_date`, `execution_status`, `days_overdue`.
"""

GEMINI_MODELS_TO_TRY = ["gemini-3.5-flash", "gemini-flash-latest", "gemini-3.1-flash-lite"]


class Agent:
    """Conversational AI agent supporting Gemini or Claude with tool-use."""
    
    def __init__(self, claude_key=None, gemini_key=None):
        self.claude_key = claude_key or CLAUDE_API_KEY
        self.gemini_key = gemini_key or GEMINI_API_KEY
        
        if self.gemini_key:
            self.provider = "gemini"
            self._init_gemini()
        elif self.claude_key:
            self.provider = "claude"
            self._init_claude()
        else:
            raise ValueError(
                "Neither GEMINI_API_KEY nor CLAUDE_API_KEY is configured in your .env file."
            )
        
        self.conversation_history = []
    
    def _init_claude(self):
        from anthropic import Anthropic
        self.client = Anthropic(api_key=self.claude_key)

    def _init_gemini(self):
        try:
            import sys
            if r'C:\Users\My PC\AppData\Roaming\Python\Python313\site-packages' not in sys.path:
                sys.path.append(r'C:\Users\My PC\AppData\Roaming\Python\Python313\site-packages')
            from google import genai
            from google.genai import types
            self.genai = genai
            self.types = types
            self.client = genai.Client(api_key=self.gemini_key)
        except Exception as e:
            raise ImportError(f"Failed to initialize Gemini SDK (`google-genai`): {e}")

    def chat(self, user_message):
        """
        Process a user message through the agent loop.
        Returns: tuple: (response_text, boards_queried)
        """
        if self.provider == "gemini":
            return self._chat_gemini(user_message)
        else:
            return self._chat_claude(user_message)
    
    def _chat_claude(self, user_message):
        self.conversation_history.append({"role": "user", "content": user_message})
        boards_queried = set()
        max_iterations = 10
        
        for _ in range(max_iterations):
            try:
                response = self.client.messages.create(
                    model=CLAUDE_MODEL,
                    max_tokens=4096,
                    system=SYSTEM_PROMPT,
                    tools=TOOLS,
                    messages=self.conversation_history,
                )
            except Exception as e:
                error_msg = f"Error communicating with Claude API: {str(e)}"
                self.conversation_history.append({"role": "assistant", "content": error_msg})
                return error_msg, boards_queried
            
            if response.stop_reason == "tool_use":
                assistant_content = response.content
                self.conversation_history.append({"role": "assistant", "content": assistant_content})
                
                tool_results = []
                for block in assistant_content:
                    if block.type == "tool_use":
                        tool_name = block.name
                        tool_input = block.input
                        
                        try:
                            result = execute_tool(tool_name, tool_input)
                            if isinstance(result, dict):
                                board = result.get("board", "")
                                if "Deals" in board:
                                    boards_queried.add("Deals")
                                if "Work Orders" in board:
                                    boards_queried.add("Work Orders")
                                if board == "Deals + Work Orders":
                                    boards_queried.add("Deals")
                                    boards_queried.add("Work Orders")
                            
                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": json.dumps(result, default=str)
                            })
                        except Exception as e:
                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": json.dumps({"error": str(e)}),
                                "is_error": True
                            })
                
                self.conversation_history.append({"role": "user", "content": tool_results})
                continue
            else:
                final_text = ""
                for block in response.content:
                    if hasattr(block, "text"):
                        final_text += block.text
                
                self.conversation_history.append({"role": "assistant", "content": final_text})
                return final_text, boards_queried
        
        fallback = "I ran into an issue processing that query. Could you try rephrasing?"
        self.conversation_history.append({"role": "assistant", "content": fallback})
        return fallback, boards_queried

    def _chat_gemini(self, user_message):
        boards_queried = set()
        
        funcs = [
            def_query_deals,
            def_query_work_orders,
            def_get_data_quality_summary,
            def_get_cross_board_summary,
            def_generate_leadership_summary,
        ]

        def tool_wrapper(tool_name, kwargs):
            res = execute_tool(tool_name, kwargs)
            if isinstance(res, dict):
                board = res.get("board", "")
                if "Deals" in board:
                    boards_queried.add("Deals")
                if "Work Orders" in board:
                    boards_queried.add("Work Orders")
                if board == "Deals + Work Orders":
                    boards_queried.add("Deals")
                    boards_queried.add("Work Orders")
            return res

        # Append new user message as Content object
        user_content = self.types.Content(
            role="user",
            parts=[self.types.Part.from_text(text=user_message)]
        )
        self.conversation_history.append(user_content)

        last_error = None
        for model_name in GEMINI_MODELS_TO_TRY:
            try:
                response = self.client.models.generate_content(
                    model=model_name,
                    contents=self.conversation_history,
                    config=self.types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        tools=funcs,
                    )
                )
                
                iterations = 0
                while response.function_calls and iterations < 5:
                    iterations += 1
                    for fc in response.function_calls:
                        res = tool_wrapper(fc.name, fc.args or {})
                        
                        # Add assistant function call response
                        if response.candidates and response.candidates[0].content:
                            self.conversation_history.append(response.candidates[0].content)
                        
                        # Add tool response
                        func_response_part = self.types.Part.from_function_response(
                            name=fc.name,
                            response={"result": res}
                        )
                        self.conversation_history.append(
                            self.types.Content(role="user", parts=[func_response_part])
                        )
                    
                    response = self.client.models.generate_content(
                        model=model_name,
                        contents=self.conversation_history,
                        config=self.types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT,
                            tools=funcs,
                        )
                    )
                
                final_text = response.text or ""
                if response.candidates and response.candidates[0].content:
                    self.conversation_history.append(response.candidates[0].content)
                else:
                    self.conversation_history.append(
                        self.types.Content(role="model", parts=[self.types.Part.from_text(text=final_text)])
                    )
                
                return final_text, boards_queried

            except Exception as e:
                last_error = str(e)
                if "RESOURCE_EXHAUSTED" in last_error or "429" in last_error or "404" in last_error:
                    continue
                else:
                    break
        
        error_msg = f"Gemini API Error: {last_error}. Please verify your GEMINI_API_KEY in .env."
        return error_msg, boards_queried

    def reset(self):
        """Clear conversation history."""
        self.conversation_history = []


# ─── Python helper functions for Gemini function declarations ───

def def_query_deals(sector: str = None, status: str = None, stage: str = None, 
                     use_current_quarter: bool = False, use_last_quarter: bool = False,
                     owner: str = None, probability: str = None, client_code: str = None):
    """Query the Deals board to retrieve deal records and sales pipeline metrics."""
    return execute_tool("query_deals", {
        "sector": sector, "status": status, "stage": stage,
        "use_current_quarter": use_current_quarter, "use_last_quarter": use_last_quarter,
        "owner": owner, "probability": probability, "client_code": client_code
    })

def def_query_work_orders(sector: str = None, status: str = None, nature: str = None,
                          execution_status: str = None, type_of_work: str = None,
                          use_current_quarter: bool = False, use_last_quarter: bool = False):
    """Query the Work Orders board for operations, delivery, billing, and project status."""
    return execute_tool("query_work_orders", {
        "sector": sector, "status": status, "nature": nature,
        "execution_status": execution_status, "type_of_work": type_of_work,
        "use_current_quarter": use_current_quarter, "use_last_quarter": use_last_quarter
    })

def def_get_data_quality_summary(board: str = "both"):
    """Get data quality report showing missing fields and completeness metrics."""
    return execute_tool("get_data_quality_summary", {"board": board})

def def_get_cross_board_summary(sector: str = None):
    """Get combined sector-level view across Deals and Work Orders."""
    return execute_tool("get_cross_board_summary", {"sector": sector})

def def_generate_leadership_summary(period: str = None, sector: str = None):
    """Generate a leadership-ready executive brief for Slack or email."""
    return execute_tool("generate_leadership_summary", {"period": period, "sector": sector})
