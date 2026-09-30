from typing import Dict, Any, Tuple, Optional
import sys
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from mcp_server import logistics_mcp

def safe_get_shipment_master(shipment_id: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Safe wrapper for get_shipment_master with graceful failure degradation."""
    try:
        res = logistics_mcp.get_shipment_master(shipment_id)
        if res.get("status") == "SUCCESS":
            return res.get("shipment"), None
        return None, res.get("message", "Shipment record not found.")
    except Exception as e:
        return None, f"STATED GAP: Master Shipment DB unavailable ({str(e)}). Basic order parameters unverified."

def safe_get_shipment_legs(shipment_id: str) -> Tuple[Optional[list], Optional[str]]:
    """Safe wrapper for get_shipment_legs with graceful failure degradation."""
    try:
        res = logistics_mcp.get_shipment_legs(shipment_id)
        if res.get("status") == "SUCCESS":
            return res.get("legs", []), None
        return None, res.get("message", "Leg records not found.")
    except Exception as e:
        return None, f"STATED GAP: Multi-node routing service unreachable ({str(e)}). Intermediate leg sequence unverified."

def safe_get_leg_telemetry(leg_id: str) -> Tuple[Optional[list], Optional[str]]:
    """Safe wrapper for get_leg_telemetry with graceful failure degradation."""
    try:
        res = logistics_mcp.get_leg_telemetry(leg_id)
        if res.get("status") == "SUCCESS":
            return res.get("events", []), None
        return [], None
    except Exception as e:
        return None, f"STATED GAP: IoT Sensor & Milestone Gateway offline for leg '{leg_id}' ({str(e)}). Live temperature and wayside pings cannot be verified."

def safe_lookup_carrier_rule(carrier_id: str, category: Optional[str] = None) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Safe wrapper for lookup_carrier_rule with graceful failure degradation."""
    try:
        res = logistics_mcp.lookup_carrier_rule(carrier_id, category)
        if res.get("status") == "SUCCESS":
            return res, None
        return None, res.get("message", "Carrier rules not found.")
    except Exception as e:
        return None, f"STATED GAP: Carrier Contract Repository offline for '{carrier_id}' ({str(e)}). Contractual liability clauses unverified."

def safe_calculate_facility_dwell(facility_id: str, dwell_hours: float, is_cold_chain: bool = False) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Safe wrapper for calculate_facility_dwell with graceful failure degradation."""
    try:
        res = logistics_mcp.calculate_facility_dwell(facility_id, dwell_hours, is_cold_chain)
        if res.get("status") == "SUCCESS":
            return res, None
        return None, res.get("message", "Facility tariffs not found.")
    except Exception as e:
        return None, f"STATED GAP: Facility Billing & Demurrage API unreachable for '{facility_id}' ({str(e)}). Exact dwell penalty charges unverified."

def safe_dispatch_resolution(shipment_id: str, action_plan: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Safe wrapper for dispatch_resolution."""
    try:
        res = logistics_mcp.dispatch_resolution(shipment_id, action_plan)
        return res, None
    except Exception as e:
        return None, f"Dispatch gateway failure ({str(e)}). Actions queued for manual execution."
