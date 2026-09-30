import json
import os
from typing import Dict, List, Any, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

def _load_json(filename: str) -> Any:
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        return [] if "rules" not in filename else {}
    with open(path, "r") as f:
        return json.load(f)

# Global simulated tool outage flags for chaos testing / graceful degradation
_TOOL_OUTAGES: Dict[str, bool] = {
    "get_shipment_master": False,
    "get_shipment_legs": False,
    "get_leg_telemetry": False,
    "lookup_carrier_rule": False,
    "calculate_facility_dwell": False,
    "dispatch_resolution": False
}

def set_tool_outage(tool_name: str, is_offline: bool) -> None:
    """Toggle tool outage simulation."""
    if tool_name in _TOOL_OUTAGES:
        _TOOL_OUTAGES[tool_name] = is_offline

def get_tool_outages() -> Dict[str, bool]:
    """Get active tool outages."""
    return dict(_TOOL_OUTAGES)

def reset_all_outages() -> None:
    """Reset all outages to online."""
    for k in _TOOL_OUTAGES:
        _TOOL_OUTAGES[k] = False

# --- Core MCP Tool Implementations ---

def get_shipment_master(shipment_id: str) -> Dict[str, Any]:
    """Retrieve master metadata for a shipment by ID."""
    if _TOOL_OUTAGES.get("get_shipment_master", False):
        raise ConnectionError("MCP Service Unavailable: Shipment Master database connection timed out (HTTP 503).")
    
    shipments = _load_json("shipments.json")
    for shp in shipments:
        if shp.get("shipment_id") == shipment_id:
            return {
                "status": "SUCCESS",
                "shipment": shp
            }
    return {"status": "NOT_FOUND", "message": f"Shipment '{shipment_id}' not found."}

def get_shipment_legs(shipment_id: str) -> Dict[str, Any]:
    """Retrieve all ordered transportation legs for a shipment."""
    if _TOOL_OUTAGES.get("get_shipment_legs", False):
        raise ConnectionError("MCP Service Unavailable: Leg routing tracking service unreachable (HTTP 504).")
    
    all_legs = _load_json("shipment_legs.json")
    legs = [l for l in all_legs if l.get("shipment_id") == shipment_id]
    legs.sort(key=lambda x: x.get("sequence", 0))
    
    if not legs:
        return {"status": "NOT_FOUND", "message": f"No legs found for shipment '{shipment_id}'."}
    
    return {
        "status": "SUCCESS",
        "shipment_id": shipment_id,
        "total_legs": len(legs),
        "legs": legs
    }

def get_leg_telemetry(leg_id: str) -> Dict[str, Any]:
    """Retrieve milestone and sensor event logs for a specific transport leg."""
    if _TOOL_OUTAGES.get("get_leg_telemetry", False):
        raise ConnectionError(f"MCP Service Unavailable: IoT Telemetry & Milestone Gateway down for leg '{leg_id}' (HTTP 502).")
    
    events = _load_json("tracking_events.json")
    leg_events = [e for e in events if e.get("leg_id") == leg_id]
    leg_events.sort(key=lambda x: x.get("timestamp", ""))
    
    return {
        "status": "SUCCESS",
        "leg_id": leg_id,
        "event_count": len(leg_events),
        "events": leg_events
    }

def lookup_carrier_rule(carrier_id: str, category: Optional[str] = None) -> Dict[str, Any]:
    """Lookup SLA and liability rules from the carrier contract rulebook."""
    if _TOOL_OUTAGES.get("lookup_carrier_rule", False):
        raise ConnectionError("MCP Service Unavailable: Carrier Contract Legal Repository offline (HTTP 503).")
    
    rules_data = _load_json("carrier_rules.json")
    carriers = rules_data.get("carriers", {})
    
    if carrier_id not in carriers:
        return {"status": "NOT_FOUND", "message": f"Carrier '{carrier_id}' not found in contract directory."}
    
    carrier_info = carriers[carrier_id]
    rules = carrier_info.get("rules", {})
    
    if category and category in rules:
        return {
            "status": "SUCCESS",
            "carrier_id": carrier_id,
            "category": category,
            "rule_details": rules[category]
        }
    
    return {
        "status": "SUCCESS",
        "carrier_id": carrier_id,
        "carrier_name": carrier_info.get("carrier_name"),
        "transport_mode": carrier_info.get("transport_mode"),
        "rules": rules
    }

def calculate_facility_dwell(facility_id: str, dwell_hours: float, is_cold_chain: bool = False) -> Dict[str, Any]:
    """Calculate port / hub dwell charges and check free-time thresholds."""
    if _TOOL_OUTAGES.get("calculate_facility_dwell", False):
        raise ConnectionError(f"MCP Service Unavailable: Port Terminal Billing API for '{facility_id}' timed out (HTTP 504).")
    
    facilities_data = _load_json("facility_rules.json")
    facilities = facilities_data.get("facilities", {})
    
    if facility_id not in facilities:
        return {"status": "NOT_FOUND", "message": f"Facility '{facility_id}' not found in tariff directory."}
    
    fac = facilities[facility_id]
    free_time = fac.get("free_time_hours", 0)
    hourly_rate = fac.get("hourly_dwell_charge_inr", 0.0)
    aux_power_rate = fac.get("auxiliary_power_charge_hourly_inr", 0.0)
    
    billable_hours = max(0.0, dwell_hours - free_time)
    dwell_charge = billable_hours * hourly_rate
    aux_power_charge = dwell_hours * aux_power_rate if is_cold_chain else 0.0
    total_fee = dwell_charge + aux_power_charge
    
    return {
        "status": "SUCCESS",
        "facility_id": facility_id,
        "facility_name": fac.get("name"),
        "free_time_hours": free_time,
        "total_dwell_hours": dwell_hours,
        "billable_dwell_hours": billable_hours,
        "dwell_charge_inr": dwell_charge,
        "aux_power_charge_inr": aux_power_charge,
        "total_fee_inr": total_fee
    }

def dispatch_resolution(shipment_id: str, action_plan: Dict[str, Any]) -> Dict[str, Any]:
    """Execute / dispatch approved resolution actions to external carrier and customer systems."""
    if _TOOL_OUTAGES.get("dispatch_resolution", False):
        raise ConnectionError("MCP Service Unavailable: ERP Resolution Dispatcher gateway offline (HTTP 500).")
    
    return {
        "status": "DISPATCHED",
        "shipment_id": shipment_id,
        "confirmation_code": f"DISP-AUTH-{shipment_id}-{os.urandom(2).hex().upper()}",
        "executed_actions": action_plan,
        "message": f"Resolution actions successfully committed for shipment {shipment_id}."
    }

if __name__ == "__main__":
    print("Logistics MCP Tool Provider initialized.")
    print("Testing get_shipment_master('SHP-1001'):", get_shipment_master("SHP-1001")["status"])
    print("Testing lookup_carrier_rule('BlueOcean_Coastal_Lines'):", lookup_carrier_rule("BlueOcean_Coastal_Lines")["status"])
