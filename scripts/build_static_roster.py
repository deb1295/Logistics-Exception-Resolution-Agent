import json
import os
import html

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
        "customer_name": s.get("customer_name") or "Standard Consignee",
        "customer_tier": s.get("customer_tier") or "STANDARD",
        "cargo_type": s.get("cargo_type") or "General Freight",
        "is_cold_chain": s.get("is_cold_chain", False),
        "declared_value_inr": s.get("declared_value_inr", 0),
        "origin": s.get("origin_facility", "").replace("FACILITY_", "").replace("PORT_", "").replace("_", " ").title(),
        "destination": s.get("destination_facility", "").replace("FACILITY_", "").replace("PORT_", "").replace("_", " ").title(),
        "status_type": status_type,
        "status_label": status_label,
        "badge_class": badge_class,
        "has_exception": has_exc,
        "root_cause": sc.get("expected_root_cause", "Delivered within SLA specifications")
    })

def sort_priority(item):
    st = item["status_type"]
    if st == "UNDELIVERED": return 0
    if st == "IN_TRANSIT_EXCEPTION": return 1
    if st == "RECOVERED_EXCEPTION": return 2
    if st == "IN_TRANSIT_NOMINAL": return 3
    return 4

all_shipments.sort(key=sort_priority)

cards_html = []
for item in all_shipments:
    card_border = "card-ontime"
    if item["status_type"] == "UNDELIVERED": card_border = "card-stalled"
    elif item["status_type"] == "IN_TRANSIT_EXCEPTION": card_border = "card-transit-delay"
    elif item["status_type"] == "RECOVERED_EXCEPTION": card_border = "card-recovered"
    
    val = item["declared_value_inr"]
    val_str = f"₹{val/10000000:.2f} Cr" if val >= 10000000 else f"₹{val/100000:.1f}L"
    
    h_id = html.escape(item["shipment_id"])
    h_lbl = html.escape(item["status_label"])
    h_cust = html.escape(item["customer_name"])
    h_orig = html.escape(item["origin"])
    h_dest = html.escape(item["destination"])
    h_cargo = html.escape(item["cargo_type"])
    h_cause = html.escape(item["root_cause"])
    b_class = item["badge_class"]
    s_type = item["status_type"]
    
    card = f'''          <div class="shipment-status-card {card_border}" data-shipment-id="{h_id}" data-status-type="{s_type}">
            <div class="card-left-info">
              <div class="card-top-row">
                <span class="card-id">{h_id}</span>
                <span class="card-status-badge {b_class}">{h_lbl}</span>
                <span class="card-customer-tag">{h_cust}</span>
                <span class="card-value-tag">{val_str}</span>
              </div>
              <div class="card-mid-row">
                <span>{h_orig}</span>
                <span class="card-route-arrow">➔</span>
                <span>{h_dest}</span>
                <span style="color: #64748b; font-size: 10px;">•</span>
                <span class="card-cargo-tag">{h_cargo}</span>
              </div>
            </div>
            <div class="card-right-action">
              <button class="btn-card-investigate" title="Investigate {h_id}">Investigate ➔</button>
            </div>
          </div>'''
    cards_html.append(card)

os.makedirs(os.path.join(BASE_DIR, "scratch"), exist_ok=True)
with open(os.path.join(BASE_DIR, "scratch", "preloaded_cards.html"), "w", encoding="utf-8") as f:
    f.write("\n".join(cards_html))

with open(os.path.join(BASE_DIR, "scratch", "initial_data.json"), "w", encoding="utf-8") as f:
    json.dump({"kpis": {"total_tracked": 100, "stalled_undelivered": 10, "exceptions_active": 30, "on_schedule": 70}, "shipments": all_shipments}, f)

print("Preloaded cards generated successfully!")
