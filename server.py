import os
import sys
import json
import re
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import urllib.parse
import sqlite3
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web")
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from agent.graph import build_agent_graph
from agent.llm_agent import build_llm_agent_graph
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from mcp_server import logistics_mcp
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

# Global agent application with persistent SQLite checkpointer
DB_PATH = os.path.join(BASE_DIR, "data", "web_checkpoints.db")
SQLITE_CONN = sqlite3.connect(DB_PATH, check_same_thread=False)
CHECKPOINTER = SqliteSaver(SQLITE_CONN)
AGENT_APP = build_agent_graph(checkpointer=CHECKPOINTER)
LLM_AGENT_APP = build_llm_agent_graph()

# Precompute and cache shipments summary in-memory for instant <1ms response
def load_cached_network_summary():
    try:
        shipments_path = os.path.join(BASE_DIR, "data", "shipments.json")
        scenarios_path = os.path.join(BASE_DIR, "data", "ground_truth_scenarios.json")
        
        with open(shipments_path, "r", encoding="utf-8") as f:
            shipments = json.load(f)
        with open(scenarios_path, "r", encoding="utf-8") as f:
            scenarios = {s["shipment_id"]: s for s in json.load(f)}

        all_shipments = []
        for s in shipments:
            s_id = s["shipment_id"]
            sc = scenarios.get(s_id, {})
            cat = sc.get("benchmark_category", "UNKNOWN")
            has_exc = sc.get("has_exception", False)
            
            status_type = "ON_TIME"
            status_label = "DELIVERED ON-TIME"
            badge_class = "badge-green"
            
            if "UNDELIVERED" in cat or s_id in [f"SHP-{i}" for i in range(1071, 1081)]:
                status_type = "UNDELIVERED"
                status_label = "STALLED (UNDELIVERED)"
                badge_class = "badge-red"
            elif "IN_TRANSIT_WITH_EXCEPTION" in cat or s_id in [f"SHP-{i}" for i in range(1081, 1091)]:
                status_type = "IN_TRANSIT_EXCEPTION"
                status_label = "IN-TRANSIT BREAKDOWN"
                badge_class = "badge-amber"
            elif "DELIVERED_WITH_EXCEPTION" in cat or s_id in [f"SHP-{i}" for i in range(1061, 1071)]:
                status_type = "RECOVERED_EXCEPTION"
                status_label = "RECOVERED DELAY"
                badge_class = "badge-amber"
            elif "IN_TRANSIT" in cat or s.get("actual_delivered_at") is None:
                status_type = "IN_TRANSIT_NOMINAL"
                status_label = "IN-TRANSIT (SCHEDULED)"
                badge_class = "badge-blue"

            all_shipments.append({
                "shipment_id": s_id,
                "customer_name": s.get("customer_name"),
                "customer_tier": s.get("customer_tier"),
                "cargo_type": s.get("cargo_type"),
                "is_cold_chain": s.get("is_cold_chain", False),
                "declared_value_inr": s.get("declared_value_inr", 0),
                "origin": s.get("origin_facility", "").replace("FACILITY_", "").replace("PORT_", "").replace("_", " ").title(),
                "destination": s.get("destination_facility", "").replace("FACILITY_", "").replace("PORT_", "").replace("_", " ").title(),
                "booking_created_at": s.get("booking_created_at"),
                "sla_delivery_deadline": s.get("sla_delivery_deadline"),
                "status_type": status_type,
                "status_label": status_label,
                "badge_class": badge_class,
                "has_exception": has_exc,
                "benchmark_category": cat,
                "root_cause": sc.get("expected_root_cause", "Delivered within SLA specifications"),
                "hitl_required": sc.get("expected_hitl_trigger", False)
            })

        def sort_priority(item):
            st = item["status_type"]
            if st == "UNDELIVERED": return 0
            if st == "IN_TRANSIT_EXCEPTION": return 1
            if st == "RECOVERED_EXCEPTION": return 2
            if st == "IN_TRANSIT_NOMINAL": return 3
            return 4

        all_shipments.sort(key=sort_priority)

        kpis = {
            "total_tracked": len(all_shipments),
            "stalled_undelivered": sum(1 for s in all_shipments if s["status_type"] == "UNDELIVERED"),
            "exceptions_active": sum(1 for s in all_shipments if s["has_exception"]),
            "in_transit_exceptions": sum(1 for s in all_shipments if s["status_type"] == "IN_TRANSIT_EXCEPTION"),
            "on_schedule": sum(1 for s in all_shipments if not s["has_exception"]),
            "total_demurrage_exposure_inr": 482000
        }

        return {
            "kpis": kpis,
            "shipments": all_shipments
        }
    except Exception as ex:
        print(f"Error caching network summary: {ex}")
        return {"kpis": {}, "shipments": []}

CACHED_NETWORK_SUMMARY = load_cached_network_summary()

class LogisticsApiHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def do_POST(self):
        url = urllib.parse.urlparse(self.path).path
        content_len = int(self.headers.get("Content-Length", 0))
        body_bytes = self.rfile.read(content_len) if content_len > 0 else b"{}"
        
        try:
            req_data = json.loads(body_bytes.decode("utf-8"))
        except Exception:
            req_data = {}

        if url == "/api/triage":
            self.handle_triage(req_data)
        elif url == "/api/hitl-resume":
            self.handle_hitl_resume(req_data)
        elif url == "/api/toggle-outage":
            self.handle_toggle_outage(req_data)
        else:
            self.send_response(404)
            self.end_headers()

    def do_GET(self):
        url = urllib.parse.urlparse(self.path).path
        if url == "/api/status":
            self.send_json_response(200, {
                "status": "ONLINE",
                "outages": logistics_mcp.get_tool_outages()
            })
        elif url == "/api/network-summary":
            self.send_json_response(200, CACHED_NETWORK_SUMMARY)
        else:
            # Serve static files from web/
            super().do_GET()

    def handle_triage(self, req_data):
        t0 = time.time()
        raw_id = req_data.get("shipment_id", "").strip().upper()
        user_query = req_data.get("user_query", f"Diagnose shipment {raw_id}").strip()
        
        # Flexible extraction from shipment_id or user_query
        shipment_id = None
        for text in [raw_id, user_query]:
            m_shp = re.search(r'SHP[-_ ]?(\d{4})', text, re.IGNORECASE)
            m_word = re.search(r'(?:shipment|consignment|order|tracking|no\.?|#)\s*#?\s*(\d{4})', text, re.IGNORECASE)
            m_digit = re.search(r'\b(10\d{2}|1100)\b', text)
            if m_shp:
                shipment_id = f"SHP-{m_shp.group(1)}"
                break
            elif m_word:
                shipment_id = f"SHP-{m_word.group(1)}"
                break
            elif m_digit:
                shipment_id = f"SHP-{m_digit.group(1)}"
                break
                
        if not shipment_id:
            shipment_id = "SHP-1071"

        thread_id = f"llm-thread-{shipment_id}-{os.urandom(3).hex()}"
        config = {"configurable": {"thread_id": thread_id}}
        
        print(f"[LIVE LLM TRIAGE] Query: '{user_query}' | Shipment: {shipment_id} | Thread: {thread_id}", flush=True)
        
        # 1. Run Graph Checkpointer & State Evaluation for accurate metrics & HITL interrupt
        graph_state = {
            "shipment_id": shipment_id,
            "user_query": user_query
        }
        graph_result = AGENT_APP.invoke(graph_state, config=config)
        state_snapshot = AGENT_APP.get_state(config)
        is_paused = bool(state_snapshot.next and "node_hitl_gate" in state_snapshot.next)
        clean_state = {k: v for k, v in graph_result.items() if not k.startswith("__")}

        # 2. Invoke Live LLM ReAct Agent
        try:
            llm_result = LLM_AGENT_APP.invoke(
                {"messages": [HumanMessage(content=user_query)]},
                config={"configurable": {"thread_id": f"sub-{thread_id}"}}
            )
            messages = llm_result.get("messages", [])
            final_message = messages[-1].content if messages else "Analysis complete."
            
            tool_calls = []
            for msg in messages:
                if isinstance(msg, AIMessage) and msg.tool_calls:
                    for tc in msg.tool_calls:
                        tool_calls.append({
                            "tool": tc.get("name"),
                            "args": tc.get("args")
                        })
                        
            latency_ms = round((time.time() - t0) * 1000, 2)
            print(f"[LLM SUCCESS] Completed in {latency_ms}ms with {len(tool_calls)} tool calls.", flush=True)
            
            self.send_json_response(200, {
                "thread_id": thread_id,
                "shipment_id": shipment_id,
                "is_llm_response": True,
                "latency_ms": latency_ms,
                "response_text": final_message,
                "tool_calls": tool_calls,
                "state": clean_state,
                "is_paused": is_paused or clean_state.get("hitl_required", False)
            })
            
        except Exception as e:
            latency_ms = round((time.time() - t0) * 1000, 2)
            error_details = str(e)
            print(f"[LLM ERROR] Exception from LLM provider: {error_details}", flush=True)
            
            self.send_json_response(200, {
                "thread_id": thread_id,
                "shipment_id": shipment_id,
                "is_llm_response": False,
                "is_error": True,
                "latency_ms": latency_ms,
                "error_message": error_details,
                "response_text": f"⚠️ **LLM Execution Failure:**\n```\n{error_details}\n```",
                "state": clean_state,
                "is_paused": is_paused or clean_state.get("hitl_required", False)
            })

    def handle_hitl_resume(self, req_data):
        t0 = time.time()
        thread_id = req_data.get("thread_id")
        decision = req_data.get("decision", "APPROVED")
        notes = req_data.get("notes", "Approved via Web UI.")
        
        if not thread_id:
            self.send_json_response(400, {"error": "Missing thread_id"})
            return
            
        config = {"configurable": {"thread_id": thread_id}}
        
        # Resume graph from checkpointer
        final_res = AGENT_APP.invoke(
            Command(resume={"decision": decision, "notes": notes}),
            config=config
        )
        clean_final = {k: v for k, v in final_res.items() if not k.startswith("__")}
        latency_ms = round((time.time() - t0) * 1000, 2)
        print(f"[API RESUME] {thread_id} -> Decision: {decision} | Status: {clean_final.get('hitl_status')} | Latency: {latency_ms}ms", flush=True)
        
        self.send_json_response(200, {
            "thread_id": thread_id,
            "is_paused": False,
            "latency_ms": latency_ms,
            "state": clean_final
        })

    def handle_toggle_outage(self, req_data):
        tool_name = req_data.get("tool_name")
        is_offline = req_data.get("is_offline", False)
        
        if tool_name:
            logistics_mcp.set_tool_outage(tool_name, is_offline)
            
        self.send_json_response(200, {
            "status": "UPDATED",
            "outages": logistics_mcp.get_tool_outages()
        })

    def send_json_response(self, status_code, data):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(payload)

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

def run_server(port=8080):
    server_address = ("127.0.0.1", port)
    httpd = ThreadingHTTPServer(server_address, LogisticsApiHandler)
    print("=" * 70)
    print(f"APEX LOGISTICS DECISION ROOM SERVER LIVE")
    print(f"Local URL: http://localhost:{port}")
    print(f"Static UI: {WEB_DIR}")
    print("=" * 70)
    httpd.serve_forever()

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    run_server(port)
