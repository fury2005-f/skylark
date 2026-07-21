"""
Tool definitions for Claude's tool-use / function-calling.
Each tool maps to a data_layer function.
"""
from config import get_current_quarter, get_last_quarter

# ─── Tool Schemas for Claude API ───

TOOLS = [
    {
        "name": "query_deals",
        "description": (
            "Query the Deals board to retrieve deal records. Supports filtering by sector, "
            "deal status (Open/Won/Dead/On Hold), deal stage, date range (applied to Tentative Close Date), "
            "owner code, closure probability, and client code. "
            "Returns a list of deal records with: name, owner, client, status, close_date, probability, "
            "value (in Rupees), tentative_close_date, stage, product, sector, created_date. "
            "Use this for questions about pipeline, revenue, deals by sector/stage/status, etc."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "sector": {
                    "type": "string",
                    "description": (
                        "Filter by sector/service. Supports aliases: 'energy' matches Renewables+Powerline, "
                        "'rail' matches Railways. Known sectors: Mining, Renewables, Railways, Powerline, "
                        "Construction, Others, DSP, Tender, Manufacturing, Security and Surveillance, Aviation."
                    )
                },
                "status": {
                    "type": "string",
                    "description": "Filter by deal status: Open, Won, Dead, or On Hold.",
                    "enum": ["Open", "Won", "Dead", "On Hold"]
                },
                "stage": {
                    "type": "string",
                    "description": (
                        "Filter by deal stage (substring match). Stages in pipeline order: "
                        "A. Lead Generated, B. Sales Qualified Leads, C. Demo Done, D. Feasibility, "
                        "E. Proposal/Commercials Sent, F. Negotiations, G. Project Won, "
                        "H. Work Order Received, I. POC, J. Invoice sent, K. Amount Accrued, "
                        "L. Project Lost, M. Projects On Hold, N. Not relevant at the moment, "
                        "O. Not Relevant at all, Project Completed."
                    )
                },
                "date_range_start": {
                    "type": "string",
                    "description": "Start date (ISO format YYYY-MM-DD) for Tentative Close Date filter."
                },
                "date_range_end": {
                    "type": "string",
                    "description": "End date (ISO format YYYY-MM-DD) for Tentative Close Date filter."
                },
                "owner": {
                    "type": "string",
                    "description": "Filter by owner code (e.g., OWNER_001)."
                },
                "probability": {
                    "type": "string",
                    "description": "Filter by closure probability.",
                    "enum": ["High", "Medium", "Low"]
                },
                "client_code": {
                    "type": "string",
                    "description": "Filter by client code (e.g., COMPANY089)."
                },
                "use_current_quarter": {
                    "type": "boolean",
                    "description": "If true, automatically set date_range to the current calendar quarter."
                },
                "use_last_quarter": {
                    "type": "boolean",
                    "description": "If true, automatically set date_range to the previous calendar quarter."
                }
            },
            "required": []
        }
    },
    {
        "name": "query_work_orders",
        "description": (
            "Query the Work Orders board to retrieve work order records. Supports filtering by sector, "
            "WO status (Open/Closed), nature of work, date range (applied to PO Date), "
            "execution status, and type of work. "
            "Returns work order records with: name, customer, serial, nature, execution_status, "
            "sector, type_of_work, po_date, start_date, end_date, amount_excl_gst, billed, collected, "
            "invoice_status, wo_status, billing_status, software_platform. "
            "Use this for questions about operations, delivery, billing, project status."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "sector": {
                    "type": "string",
                    "description": (
                        "Filter by sector. Known WO sectors: Mining, Renewables, Railways, "
                        "Powerline, Construction, Others."
                    )
                },
                "status": {
                    "type": "string",
                    "description": "Filter by WO Status: Open or Closed.",
                    "enum": ["Open", "Closed"]
                },
                "nature": {
                    "type": "string",
                    "description": (
                        "Filter by nature of work: One time Project, Annual Rate Contract, "
                        "Monthly Contract, Proof of Concept."
                    )
                },
                "execution_status": {
                    "type": "string",
                    "description": (
                        "Filter by execution status: Completed, Ongoing, Not Started, "
                        "Pause / struck, Partial Completed, Executed until current month, "
                        "Details pending from Client."
                    )
                },
                "type_of_work": {
                    "type": "string",
                    "description": (
                        "Filter by type of work (substring match). Examples: "
                        "Topography Survey, LiDAR, Hydrology, Thermography, Powerline Inspection."
                    )
                },
                "date_range_start": {
                    "type": "string",
                    "description": "Start date (ISO format) for PO Date filter."
                },
                "date_range_end": {
                    "type": "string",
                    "description": "End date (ISO format) for PO Date filter."
                },
                "use_current_quarter": {
                    "type": "boolean",
                    "description": "If true, automatically set date_range to the current calendar quarter."
                },
                "use_last_quarter": {
                    "type": "boolean",
                    "description": "If true, automatically set date_range to the previous calendar quarter."
                }
            },
            "required": []
        }
    },
    {
        "name": "get_data_quality_summary",
        "description": (
            "Get a data quality report showing missing fields, parse errors, and completeness "
            "metrics for one or both boards. Use this when asked about data reliability, "
            "completeness, or when you need to understand data limitations before answering."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "board": {
                    "type": "string",
                    "description": "Which board to report on.",
                    "enum": ["deals", "work_orders", "both"]
                }
            },
            "required": ["board"]
        }
    },
    {
        "name": "get_cross_board_summary",
        "description": (
            "Get a combined sector-level view across Deals and Work Orders. "
            "Shows pipeline value, deal status breakdown, and operational delivery status for each sector. "
            "Use this for any cross-board checks, including identifying sectors or deals with won/open pipeline "
            "but no active or completed work orders (such as 'does manufacturing have open/won deals without a completed work order')."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "sector": {
                    "type": "string",
                    "description": "Optional sector filter. Leave empty for all sectors."
                }
            },
            "required": []
        }
    },
    {
        "name": "generate_leadership_summary",
        "description": (
            "Generate a leadership-ready executive brief suitable for pasting into Slack or email. "
            "Includes pipeline status, won deals, operational metrics from work orders, "
            "and data quality caveats. Written in direct prose, not raw data."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "period": {
                    "type": "string",
                    "description": "Time period for the summary.",
                    "enum": ["this_quarter", "last_quarter"]
                },
                "sector": {
                    "type": "string",
                    "description": "Optional sector filter. Leave empty for all sectors."
                }
            },
            "required": []
        }
    }
]


# ─── Tool Execution ───

def execute_tool(tool_name, tool_input):
    """
    Execute a tool call and return the result.
    Handles parameter resolution (e.g., use_current_quarter) and error wrapping.
    """
    from data_layer import (
        get_deals, get_work_orders, get_data_quality_summary,
        get_cross_board_summary, generate_leadership_summary,
        generate_deals_summary, generate_work_orders_summary
    )
    
    try:
        if tool_name == "query_deals":
            # Resolve date range shortcuts
            date_range = _resolve_date_range(tool_input)
            
            result = get_deals(
                sector=tool_input.get("sector"),
                status=tool_input.get("status"),
                stage=tool_input.get("stage"),
                date_range=date_range,
                owner=tool_input.get("owner"),
                probability=tool_input.get("probability"),
                client_code=tool_input.get("client_code"),
            )
            
            # Pre-aggregate status and stage metrics to guarantee 100% accuracy
            # All math happens in Python, not in LLM reasoning
            summary = generate_deals_summary(result)
            
            return {
                "records": result,
                "count": len(result),
                "summary": summary,
                # Top-level convenience fields so the LLM finds them easily
                "status_breakdown": summary.get("status_counts", {}),
                "stage_breakdown": summary.get("stage_counts", {}),
                "pipeline_value": summary.get("pipeline_value_inr"),
                "won_value": summary.get("won_value_inr"),
                "data_caveat": summary.get("data_caveat"),
                "filters_applied": {k: v for k, v in tool_input.items() if v},
                "board": "Deals",
            }
        
        elif tool_name == "query_work_orders":
            date_range = _resolve_date_range(tool_input)
            
            result = get_work_orders(
                sector=tool_input.get("sector"),
                status=tool_input.get("status"),
                nature=tool_input.get("nature"),
                date_range=date_range,
                execution_status=tool_input.get("execution_status"),
                type_of_work=tool_input.get("type_of_work"),
            )
            
            # Pre-aggregate work order metrics — all math in Python, not in LLM
            summary = generate_work_orders_summary(result)
            overdue = summary.get("overdue_summary", {})
            
            return {
                "records": result,
                "count": len(result),
                "summary": summary,
                # Top-level convenience fields so the LLM finds them easily
                "execution_status_breakdown": summary.get("execution_status_counts", {}),
                "total_amount": summary.get("total_amount_inr"),
                "total_billed": summary.get("total_billed_inr"),
                "total_collected": summary.get("total_collected_inr"),
                "billing_rate_pct": summary.get("billing_rate_pct"),
                "collection_rate_pct": summary.get("collection_rate_pct"),
                "overdue_count": overdue.get("overdue_count", 0),
                "overdue_records": overdue.get("overdue_records", []),
                "overdue_computed_as_of": overdue.get("computed_as_of"),
                "filters_applied": {k: v for k, v in tool_input.items() if v},
                "board": "Work Orders",
            }
        
        elif tool_name == "get_data_quality_summary":
            return get_data_quality_summary(board=tool_input.get("board", "both"))
        
        elif tool_name == "get_cross_board_summary":
            return get_cross_board_summary(sector=tool_input.get("sector"))
        
        elif tool_name == "generate_leadership_summary":
            summary = generate_leadership_summary(
                period=tool_input.get("period"),
                sector=tool_input.get("sector"),
            )
            return {"summary": summary, "board": "Deals + Work Orders"}
        
        else:
            return {"error": f"Unknown tool: {tool_name}"}
    
    except Exception as e:
        return {"error": str(e)}


def _resolve_date_range(tool_input):
    """Resolve date range from explicit dates or quarter shortcuts."""
    if tool_input.get("use_current_quarter"):
        _, start, end = get_current_quarter()
        return (start, end)
    elif tool_input.get("use_last_quarter"):
        _, start, end = get_last_quarter()
        return (start, end)
    elif tool_input.get("date_range_start") and tool_input.get("date_range_end"):
        return (tool_input["date_range_start"], tool_input["date_range_end"])
    return None
