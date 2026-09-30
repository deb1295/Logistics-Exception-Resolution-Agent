from typing import Dict, Any, List, Optional
from datetime import datetime
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt

from agent.state import ShipmentResolutionState
from agent import tools

NOW = datetime(2026, 9, 24, 18, 0, 0)

# --- Node 1: Intake ---
def node_intake(state: ShipmentResolutionState) -> Dict[str, Any]:
    shipment_id = state.get("shipment_id", "").strip()
    master, error = tools.safe_get_shipment_master(shipment_id)
    
    tool_failures = list(state.get("tool_failures", []))
    stated_gaps = list(state.get("stated_data_gaps", []))
    
    if error:
        tool_failures.append("get_shipment_master")
        stated_gaps.append(error)
        
    return {
        "shipment_master": master,
        "tool_failures": tool_failures,
        "stated_data_gaps": stated_gaps,
        "is_degraded": len(tool_failures) > 0
    }

# --- Node 2: Journey Inspection ---
def node_journey_inspection(state: ShipmentResolutionState) -> Dict[str, Any]:
    shipment_id = state.get("shipment_id", "")
    legs, error = tools.safe_get_shipment_legs(shipment_id)
    
    tool_failures = list(state.get("tool_failures", []))
    stated_gaps = list(state.get("stated_data_gaps", []))
    
    if error:
        tool_failures.append("get_shipment_legs")
        stated_gaps.append(error)
        return {
            "legs": [],
            "tool_failures": tool_failures,
            "stated_data_gaps": stated_gaps,
            "is_degraded": True
        }
    
    active_leg = None
    all_completed = True
    for leg in legs:
        if leg.get("leg_status") == "IN_PROGRESS":
            active_leg = leg
            all_completed = False
            break
        elif leg.get("leg_status") == "SCHEDULED":
            all_completed = False
    
    # If all completed, active leg for inspection is the last delivered leg
    if all_completed and legs:
        active_leg = legs[-1]

    return {
        "legs": legs,
        "active_or_stalled_leg": active_leg,
        "is_delivered": all_completed,
        "tool_failures": tool_failures,
        "stated_data_gaps": stated_gaps,
        "is_degraded": len(tool_failures) > 0
    }

# --- Node 3: Telemetry & Root Cause Diagnosis ---
def node_telemetry_diagnosis(state: ShipmentResolutionState) -> Dict[str, Any]:
    legs = state.get("legs", [])
    active_leg = state.get("active_or_stalled_leg")
    master = state.get("shipment_master") or {}
    
    tool_failures = list(state.get("tool_failures", []))
    stated_gaps = list(state.get("stated_data_gaps", []))
    
    all_events = []
    has_exception = False
    root_cause = "No exception detected. Journey operating on schedule."
    carrier_fault = False
    customer_fault = False
    is_force_majeure = False
    accumulated_dwell_hours = 0.0
    
    is_cold_chain = master.get("is_cold_chain", False)
    temp_max = (master.get("temp_constraints") or {}).get("max_celsius")
    
    # Inspect telemetry across all relevant legs
    for leg in legs:
        leg_id = leg.get("leg_id", "")
        events, error = tools.safe_get_leg_telemetry(leg_id)
        if error:
            tool_failures.append("get_leg_telemetry")
            stated_gaps.append(error)
            continue
        all_events.extend(events or [])
    
    # Evaluate events
    for evt in all_events:
        notes = evt.get("operational_notes", "")
        milestone = evt.get("milestone", "")
        sensor = evt.get("sensor_readings") or {}
        temp = sensor.get("temperature_celsius")
        
        # Check Cold Chain Anomaly
        if is_cold_chain and temp is not None and temp_max is not None:
            if temp > temp_max:
                has_exception = True
                root_cause = f"Cold chain temperature breach: Temp reached {temp}°C (exceeding {temp_max}°C limit). {notes}"
                carrier_fault = True
        
        # Check Documentation / Carrier Anomaly
        if milestone == "DOCUMENTATION_HOLD":
            has_exception = True
            root_cause = f"Port documentation hold / container roll: {notes}"
            carrier_fault = True
            
        # Check Mechanical Anomaly
        if milestone == "TELEMETRY_ALERT" or "mechanical" in notes.lower() or "failure" in notes.lower():
            has_exception = True
            if state.get("is_delivered", False):
                root_cause = f"Recovered past transit delay: {notes}"
            else:
                root_cause = f"Active transit breakdown: {notes}"
            carrier_fault = True
            
    # Check Port / Facility Dwell time if stalled at Berth
    if active_leg and active_leg.get("leg_status") == "IN_PROGRESS":
        actual_dep = active_leg.get("actual_departure")
        plan_arr_str = active_leg.get("planned_arrival")
        plan_dep_str = active_leg.get("planned_departure")
        
        # Case A: Never departed origin/berth and past planned departure by > 12 hours
        if actual_dep is None and plan_dep_str:
            try:
                plan_dt = datetime.fromisoformat(plan_dep_str.replace("Z", ""))
                if NOW > plan_dt:
                    dwell = (NOW - plan_dt).total_seconds() / 3600.0
                    if dwell > 12:
                        accumulated_dwell_hours = dwell
                        has_exception = True
                        if not carrier_fault:
                            root_cause = f"Vessel departure missed: Container stalled at {active_leg.get('from_node')} for {dwell:.1f} hours past scheduled departure."
                            carrier_fault = True
            except Exception:
                pass
        # Case B: Departed but overdue past planned arrival by > 12 hours
        elif actual_dep is not None and plan_arr_str:
            try:
                arr_dt = datetime.fromisoformat(plan_arr_str.replace("Z", ""))
                if NOW > arr_dt + timedelta(hours=12):
                    has_exception = True
                    if not carrier_fault:
                        root_cause = f"Overdue in transit: Leg past planned arrival deadline ({plan_arr_str})."
                        carrier_fault = True
            except Exception:
                pass

    return {
        "telemetry_events": all_events,
        "has_exception": has_exception,
        "root_cause_diagnosis": root_cause,
        "carrier_fault": carrier_fault,
        "customer_fault": customer_fault,
        "is_force_majeure": is_force_majeure,
        "accumulated_dwell_hours": round(accumulated_dwell_hours, 1),
        "tool_failures": tool_failures,
        "stated_data_gaps": stated_gaps,
        "is_degraded": len(tool_failures) > 0
    }

# --- Node 4: Contract & Tariff Assessment ---
def node_contract_and_tariffs(state: ShipmentResolutionState) -> Dict[str, Any]:
    has_exception = state.get("has_exception", False)
    active_leg = state.get("active_or_stalled_leg") or {}
    master = state.get("shipment_master") or {}
    carrier_id = active_leg.get("carrier_id")
    facility_id = active_leg.get("from_node")
    dwell_hours = state.get("accumulated_dwell_hours", 0.0)
    is_cold_chain = master.get("is_cold_chain", False)
    
    tool_failures = list(state.get("tool_failures", []))
    stated_gaps = list(state.get("stated_data_gaps", []))
    
    carrier_rules = None
    dwell_calc = None
    financial_liability = 0.0
    
    if has_exception and carrier_id:
        c_rules, c_err = tools.safe_lookup_carrier_rule(carrier_id)
        if c_err:
            tool_failures.append("lookup_carrier_rule")
            stated_gaps.append(c_err)
        else:
            carrier_rules = c_rules
            
    if has_exception and dwell_hours > 0 and facility_id:
        d_res, d_err = tools.safe_calculate_facility_dwell(facility_id, dwell_hours, is_cold_chain)
        if d_err:
            tool_failures.append("calculate_facility_dwell")
            stated_gaps.append(d_err)
        else:
            dwell_calc = d_res
            financial_liability += d_res.get("total_fee_inr", 0.0)
            
    return {
        "carrier_rules": carrier_rules,
        "dwell_calculations": dwell_calc,
        "financial_liability_inr": financial_liability,
        "tool_failures": tool_failures,
        "stated_data_gaps": stated_gaps,
        "is_degraded": len(tool_failures) > 0
    }

# --- Node 5: Risk Evaluator ---
def node_risk_evaluator(state: ShipmentResolutionState) -> Dict[str, Any]:
    has_exception = state.get("has_exception", False)
    financial_liability = state.get("financial_liability_inr", 0.0)
    master = state.get("shipment_master") or {}
    customer_tier = master.get("customer_tier", "STANDARD")
    declared_value = master.get("declared_value_inr", 0.0)
    
    hitl_required = False
    hitl_reason = None
    drafted_actions = []
    
    if not has_exception:
        return {
            "hitl_required": False,
            "hitl_status": "NO_ACTION_REQUIRED",
            "drafted_actions": ["No corrective actions needed. Normal tracking update provided."],
            "is_high_risk": False
        }
    
    # Financial threshold: > ₹1,00,000 INR
    if financial_liability >= 100000.0:
        hitl_required = True
        hitl_reason = f"High Financial Consequence: Accumulated port demurrage/penalties exceed threshold (₹{financial_liability:,.2f} INR)."
    elif declared_value >= 10000000.0 and state.get("active_or_stalled_leg", {}).get("leg_status") == "IN_PROGRESS":
        hitl_required = True
        hitl_reason = f"High-Value Cargo Risk: Cargo declared at ₹{declared_value:,.2f} INR is stalled on active route."
    elif customer_tier == "VIP_GOLD" and state.get("active_or_stalled_leg", {}).get("leg_status") == "IN_PROGRESS":
        hitl_required = True
        hitl_reason = "Customer Impact: VIP Gold customer account requires supervisor approval on rerouting plans."
        
    # Draft actionable steps tailored to exception context
    carrier_id = state.get("active_or_stalled_leg", {}).get("carrier_id", "Carrier")
    root_cause = state.get("root_cause_diagnosis", "").lower()
    
    if "eir" in root_cause or "manifest" in root_cause or "port" in root_cause:
        drafted_actions.append(f"Direct {carrier_id} to re-file electronic Port Gate EIR manifest to clear gate-in stall.")
        drafted_actions.append("Flag port terminal operations to prevent demurrage accrual beyond free-time window.")
    elif "breakdown" in root_cause or "mechanical" in root_cause or "engine" in root_cause:
        drafted_actions.append(f"Issue emergency rescue vehicle / trailer swap dispatch with {carrier_id}.")
        drafted_actions.append("Re-calculate transit route and intermediate highway checkpoint ETA.")
    else:
        drafted_actions.append(f"Issue priority rebooking / rescue vehicle dispatch with {carrier_id}.")

    if financial_liability > 0:
        drafted_actions.append(f"Lodge ₹{financial_liability:,.2f} INR demurrage indemnity claim against {carrier_id}.")
        
    drafted_actions.append(f"Transmit proactive SLA exception advisory to customer ({master.get('customer_name', 'Consignee')}).")
    
    return {
        "hitl_required": hitl_required,
        "hitl_reason": hitl_reason,
        "hitl_status": "PENDING" if hitl_required else "AUTO_RESOLVED",
        "drafted_actions": drafted_actions,
        "is_high_risk": hitl_required
    }

# --- Node 6: HITL Gate (Interrupt) ---
def node_hitl_gate(state: ShipmentResolutionState) -> Dict[str, Any]:
    # Triggers LangGraph interrupt for human supervisor approval
    approval_request = {
        "shipment_id": state.get("shipment_id"),
        "customer": (state.get("shipment_master") or {}).get("customer_name"),
        "root_cause": state.get("root_cause_diagnosis"),
        "financial_liability_inr": state.get("financial_liability_inr"),
        "drafted_actions": state.get("drafted_actions"),
        "hitl_reason": state.get("hitl_reason"),
        "data_gaps": state.get("stated_data_gaps")
    }
    
    # LangGraph Interrupt: Pauses execution until resumed by supervisor input
    human_input = interrupt(approval_request)
    
    decision = "APPROVED"
    supervisor_notes = "Approved without modifications."
    
    if isinstance(human_input, dict):
        decision = human_input.get("decision", "APPROVED")
        supervisor_notes = human_input.get("notes", supervisor_notes)
    elif isinstance(human_input, str):
        decision = human_input
        
    return {
        "hitl_status": decision,
        "supervisor_notes": supervisor_notes
    }

# --- Node 7: Dispatch & Finalize ---
def node_dispatch_and_finalize(state: ShipmentResolutionState) -> Dict[str, Any]:
    shipment_id = state.get("shipment_id", "")
    has_exception = state.get("has_exception", False)
    hitl_status = state.get("hitl_status", "AUTO_RESOLVED")
    drafted_actions = state.get("drafted_actions", [])
    stated_gaps = state.get("stated_data_gaps", [])
    
    dispatched_res = None
    if has_exception and hitl_status in ["APPROVED", "AUTO_RESOLVED"]:
        dispatched_res, _ = tools.safe_dispatch_resolution(shipment_id, {"actions": drafted_actions})
        
    # Build final response text
    master = state.get("shipment_master") or {}
    lines = []
    lines.append(f"### 📋 Shipment Resolution Report: `{shipment_id}`")
    lines.append(f"**Customer:** {master.get('customer_name', 'N/A')} ({master.get('customer_tier', 'STANDARD')})")
    lines.append(f"**Cargo:** {master.get('cargo_type', 'N/A')}")
    lines.append("")
    
    if not has_exception:
        lines.append("✅ **Diagnosis:** **No Exceptions Detected.**")
        lines.append(f"The shipment is operating normally on schedule. {state.get('root_cause_diagnosis')}")
        if state.get("is_delivered"):
            lines.append(f"**Delivered At:** {master.get('actual_delivered_at')}")
    else:
        lines.append("🚨 **Diagnosis:** **Exception Identified.**")
        lines.append(f"**Root Cause:** {state.get('root_cause_diagnosis')}")
        if state.get("financial_liability_inr", 0) > 0:
            lines.append(f"**Financial Exposure:** ₹{state.get('financial_liability_inr', 0):,.2f} INR (Carrier Liability: {'100%' if state.get('carrier_fault') else 'Under Review'})")
        
        lines.append("\n**Resolution Actions:**")
        for idx, act in enumerate(drafted_actions, 1):
            lines.append(f"  {idx}. {act}")
            
        if state.get("hitl_required"):
            lines.append(f"\n**HITL Gate Status:** `{hitl_status}` (Supervisor Notes: {state.get('supervisor_notes', 'N/A')})")
            
        if dispatched_res:
            lines.append(f"**Dispatch Confirmation:** `{dispatched_res.get('confirmation_code')}`")
            
    if stated_gaps:
        lines.append("\n⚠️ **Degraded Mode / Stated Gaps:**")
        for gap in stated_gaps:
            lines.append(f"- {gap}")
            
    final_text = "\n".join(lines)
    return {
        "dispatched_actions": dispatched_res,
        "final_response": final_text
    }

# --- Conditional Edge Router ---
def route_after_risk_evaluator(state: ShipmentResolutionState) -> str:
    if state.get("hitl_required", False):
        return "node_hitl_gate"
    return "node_dispatch_and_finalize"

# --- StateGraph Assembly with Checkpointer ---
def build_agent_graph(checkpointer=None):
    builder = StateGraph(ShipmentResolutionState)
    
    builder.add_node("node_intake", node_intake)
    builder.add_node("node_journey_inspection", node_journey_inspection)
    builder.add_node("node_telemetry_diagnosis", node_telemetry_diagnosis)
    builder.add_node("node_contract_and_tariffs", node_contract_and_tariffs)
    builder.add_node("node_risk_evaluator", node_risk_evaluator)
    builder.add_node("node_hitl_gate", node_hitl_gate)
    builder.add_node("node_dispatch_and_finalize", node_dispatch_and_finalize)
    
    builder.add_edge(START, "node_intake")
    builder.add_edge("node_intake", "node_journey_inspection")
    builder.add_edge("node_journey_inspection", "node_telemetry_diagnosis")
    builder.add_edge("node_telemetry_diagnosis", "node_contract_and_tariffs")
    builder.add_edge("node_contract_and_tariffs", "node_risk_evaluator")
    
    builder.add_conditional_edges(
        "node_risk_evaluator",
        route_after_risk_evaluator,
        {
            "node_hitl_gate": "node_hitl_gate",
            "node_dispatch_and_finalize": "node_dispatch_and_finalize"
        }
    )
    
    builder.add_edge("node_hitl_gate", "node_dispatch_and_finalize")
    builder.add_edge("node_dispatch_and_finalize", END)
    
    if checkpointer is None:
        checkpointer = MemorySaver()
        
    return builder.compile(checkpointer=checkpointer)

if __name__ == "__main__":
    app = build_agent_graph()
    print("LangGraph Agent StateGraph compiled successfully with checkpointer.")

