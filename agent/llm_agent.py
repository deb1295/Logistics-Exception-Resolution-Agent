import os
import sys
import json
from typing import Dict, Any, List, Optional
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dotenv import load_dotenv
load_dotenv(os.path.join(BASE_DIR, ".env"))

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt

from mcp_server import logistics_mcp
from agent import tools

# --- Define LangChain Tools bound to MCP functions ---

@tool
def mcp_get_shipment_master(shipment_id: str) -> str:
    """Retrieve master details for a shipment including customer, SLA, declared value, origin, and destination."""
    res, err = tools.safe_get_shipment_master(shipment_id)
    if err:
        return json.dumps({"error": err, "status": "DEGRADED"})
    return json.dumps(res)

@tool
def mcp_get_shipment_legs(shipment_id: str) -> str:
    """Retrieve all transportation legs (1 through 4) showing carriers, planned/actual timestamps, and status."""
    res, err = tools.safe_get_shipment_legs(shipment_id)
    if err:
        return json.dumps({"error": err, "status": "DEGRADED"})
    return json.dumps(res)

@tool
def mcp_get_leg_telemetry(leg_id: str) -> str:
    """Retrieve raw milestone events, sensor readings, and IoT telemetry alerts for a specific leg."""
    res, err = tools.safe_get_leg_telemetry(leg_id)
    if err:
        return json.dumps({"error": err, "status": "DEGRADED"})
    return json.dumps(res)

@tool
def mcp_lookup_carrier_rule(carrier_id: str, category: Optional[str] = None) -> str:
    """Lookup carrier SLA contracts, cold-chain liability clauses, free-time rules, and waiver conditions."""
    res, err = tools.safe_lookup_carrier_rule(carrier_id, category)
    if err:
        return json.dumps({"error": err, "status": "DEGRADED"})
    return json.dumps(res)

@tool
def mcp_calculate_facility_dwell(facility_id: str, dwell_hours: float, is_cold_chain: bool = False) -> str:
    """Calculate port/hub dwell charges and check free-time thresholds."""
    res, err = tools.safe_calculate_facility_dwell(facility_id, dwell_hours, is_cold_chain)
    if err:
        return json.dumps({"error": err, "status": "DEGRADED"})
    return json.dumps(res)

TOOLS = [
    mcp_get_shipment_master,
    mcp_get_shipment_legs,
    mcp_get_leg_telemetry,
    mcp_lookup_carrier_rule,
    mcp_calculate_facility_dwell
]
TOOL_MAP = {t.name: t for t in TOOLS}

SYSTEM_PROMPT = """You are an expert Autonomous Logistics Exception Resolution Agent operating across Indian logistics corridors.
Simulated Current Date/Time: September 24, 2026, 18:00 IST / UTC+5:30.

Your job is to:
1. Investigate shipment queries using the available MCP tools.
2. Check all route legs, raw telemetry events, and milestone logs.
3. If an anomaly is found (delay, cold-chain temperature excursion, manifest hold), deduce the root cause and carrier liability against the contract rulebook.
4. Calculate any port dwell/demurrage fees.
5. If external tools return a DEGRADED / error response, explicitly report the STATED DATA GAP rather than fabricating or hallucinating numbers.
6. If financial consequence exceeds ₹1,00,000 INR or involves VIP customers, flag that Human Supervisor Review (HITL) is mandatory.
7. Be structured, concise, and professional in your diagnosis.
"""

def get_llm():
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip().strip('"').strip("'")
    model = os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash")
    return ChatOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
        model=model,
        temperature=0.1,
        default_headers={
            "HTTP-Referer": "http://localhost:8080",
            "X-Title": "Logistics Exception Agent"
        }
    ).bind_tools(TOOLS)

# --- Graph Nodes ---

def llm_reasoner_node(state: MessagesState):
    llm = get_llm()
    messages = state["messages"]
    
    # Prepend system prompt if not present
    if not messages or not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + list(messages)
        
    response = llm.invoke(messages)
    return {"messages": [response]}

def tool_executor_node(state: MessagesState):
    messages = state["messages"]
    last_message = messages[-1]
    
    tool_outputs = []
    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        # Execute tool calls (supporting parallel execution)
        for tc in last_message.tool_calls:
            t_name = tc["name"]
            t_args = tc["args"]
            t_id = tc["id"]
            
            if t_name in TOOL_MAP:
                tool_fn = TOOL_MAP[t_name]
                try:
                    res_str = tool_fn.invoke(t_args)
                except Exception as e:
                    res_str = json.dumps({"error": f"Tool execution failed: {str(e)}", "status": "DEGRADED"})
            else:
                res_str = json.dumps({"error": f"Tool '{t_name}' not found."})
                
            tool_outputs.append(ToolMessage(tool_call_id=t_id, content=res_str))
            
    return {"messages": tool_outputs}

def should_continue(state: MessagesState):
    last_message = state["messages"][-1]
    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        return "tools"
    return END

def build_llm_agent_graph(checkpointer=None):
    builder = StateGraph(MessagesState)
    
    builder.add_node("agent", llm_reasoner_node)
    builder.add_node("tools", tool_executor_node)
    
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", should_continue, ["tools", END])
    builder.add_edge("tools", "agent")
    
    if checkpointer is None:
        checkpointer = MemorySaver()
        
    return builder.compile(checkpointer=checkpointer)

if __name__ == "__main__":
    print("Building and testing LLM-powered LangGraph Agent...")
    app = build_llm_agent_graph()
    print("Graph compiled successfully.")
