from typing import TypedDict, Optional, List, Dict, Any

class ShipmentResolutionState(TypedDict, total=False):
    # Core identifiers & inputs
    shipment_id: str
    user_query: str
    
    # Retrieved Raw Facts
    shipment_master: Optional[Dict[str, Any]]
    legs: List[Dict[str, Any]]
    active_or_stalled_leg: Optional[Dict[str, Any]]
    telemetry_events: List[Dict[str, Any]]
    carrier_rules: Optional[Dict[str, Any]]
    dwell_calculations: Optional[Dict[str, Any]]
    
    # Graceful Degradation / Outage Tracking
    tool_failures: List[str]
    stated_data_gaps: List[str]
    is_degraded: bool
    
    # Deduced Diagnostics
    has_exception: bool
    is_delivered: bool
    root_cause_diagnosis: Optional[str]
    carrier_fault: bool
    customer_fault: bool
    is_force_majeure: bool
    
    # Financial & Risk Assessment
    accumulated_dwell_hours: float
    financial_liability_inr: float
    is_high_risk: bool
    hitl_required: bool
    hitl_reason: Optional[str]
    hitl_status: str # "PENDING", "APPROVED", "REJECTED", "AUTO_RESOLVED", "NO_ACTION_REQUIRED"
    supervisor_notes: Optional[str]
    
    # Resolution & Output
    drafted_actions: List[str]
    dispatched_actions: Optional[Dict[str, Any]]
    final_response: Optional[str]
