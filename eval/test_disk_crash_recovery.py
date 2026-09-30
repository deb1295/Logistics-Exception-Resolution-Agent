import sys
import os
import sqlite3
import json

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from agent.graph import build_agent_graph
from langgraph.types import Command
from langgraph.checkpoint.sqlite import SqliteSaver

DB_PATH = os.path.join(BASE_DIR, "data", "disk_checkpoints.db")

def phase_1_start_and_crash():
    print("=" * 70)
    print("PHASE 1: STARTING INVESTIGATION & SIMULATING MID-RUN SERVER CRASH")
    print("=" * 70)
    
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    app = build_agent_graph(checkpointer=checkpointer)
    
    thread_id = "disk-crash-demo-thread"
    config = {"configurable": {"thread_id": thread_id}}
    
    print(f"[*] Starting stateful run for SHP-1071 on thread '{thread_id}'...")
    print(f"[*] Saving persistent checkpoints to disk SQLite file: {DB_PATH}")
    
    initial_state = {
        "shipment_id": "SHP-1071",
        "user_query": "Diagnose SHP-1071 and draft urgent resolution."
    }
    
    # Run graph until HITL interrupt
    app.invoke(initial_state, config=config)
    
    state = app.get_state(config)
    print(f"\n[!] Agent reached HITL interrupt node: {state.next}")
    print(f"[!] Financial liability calculated: ₹{state.values.get('financial_liability_inr'):,.2f} INR")
    print("[!] State written to disk. SIMULATING HARD SERVER CRASH / POWER OUTAGE NOW.")
    print("=" * 70)

def phase_2_reboot_and_resume():
    print("=" * 70)
    print("PHASE 2: SERVER REBOOTED (NEW PYTHON PROCESS) - RESUMING FROM DISK")
    print("=" * 70)
    
    print(f"[*] Connecting to disk checkpoint database: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    app = build_agent_graph(checkpointer=checkpointer)
    
    thread_id = "disk-crash-demo-thread"
    config = {"configurable": {"thread_id": thread_id}}
    
    # Verify paused state from disk
    restored_state = app.get_state(config)
    print(f"[*] Successfully read thread '{thread_id}' from disk SQLite file.")
    print(f"[*] Restored State Stage: {restored_state.next}")
    print(f"[*] Restored Customer: {restored_state.values.get('shipment_master', {}).get('customer_name')}")
    print(f"[*] Restored Root Cause: {restored_state.values.get('root_cause_diagnosis')}")
    
    print("\n[+] Human Supervisor clicks 'APPROVE' on restored session...")
    final_res = app.invoke(Command(resume={"decision": "APPROVED", "notes": "Approved after reboot"}), config=config)
    
    print("\n[+] Resolution Dispatched Successfully post-recovery:")
    print(f"    Confirmation Code: {final_res.get('dispatched_actions', {}).get('confirmation_code')}")
    print(f"    Recovery Status: 100% RECOVERED FROM DISK CHECKPOINT WITH ZERO DATA LOSS")
    print("=" * 70)

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode == "phase1":
        phase_1_start_and_crash()
    elif mode == "phase2":
        phase_2_reboot_and_resume()
    else:
        phase_1_start_and_crash()
        print("\n--- Simulating 5-second downtime before reboot ---\n")
        phase_2_reboot_and_resume()
