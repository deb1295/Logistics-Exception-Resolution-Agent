import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

with open(os.path.join(BASE_DIR, "scratch", "preloaded_cards.html"), "r", encoding="utf-8") as f:
    cards_html = f.read()

with open(os.path.join(BASE_DIR, "scratch", "initial_data.json"), "r", encoding="utf-8") as f:
    json_data = f.read()

index_html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Apex Logistics - Exception Resolution Agent</title>
  <link rel="stylesheet" href="style.css?v=3.0">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&display=swap" rel="stylesheet">
</head>
<body>

  <!-- Top Header (Dark Theme) -->
  <header>
    <div class="brand">
      <div class="brand-title">Logistics Exception Handler</div>
      <span class="brand-divider">|</span>
      <div class="brand-subtitle">Autonomous Shipment Exception Resolution Agent</div>
    </div>
    <div class="system-status">
      <div class="status-pill"><span class="status-dot"></span> LangGraph</div>
      <div class="status-pill"><span class="status-dot"></span> FastMCP</div>
      <a href="data.html" class="btn-data-catalog">Knowledge Base</a>
    </div>
  </header>

  <!-- Main Split Dashboard (50% Left / 50% Right) -->
  <main class="dashboard-split-layout">

    <!-- LEFT HALF (50%): Full-Height Minimal Executive Chat Window -->
    <section class="half-pane left-pane">
      <div class="dash-card chat-card-full">
        <div class="dash-card-header">
          <div class="dash-card-title">
            <span class="header-icon">💬</span>
            <span>Autonomous Agent Dialogue</span>
            <span class="agent-live-badge"><span class="pulse-dot"></span> Active</span>
          </div>
          <button id="btnClearChat" class="btn-ghost-sm" title="Clear current dialogue history">Clear Chat</button>
        </div>

        <!-- Chat Stream -->
        <div class="chat-stream" id="chatStream">
          
          <!-- Welcome Message -->
          <div class="chat-msg agent-msg">
            <div class="msg-avatar">🤖</div>
            <div class="msg-bubble">
              <div class="msg-header">
                <span class="msg-author">Apex Resolution Agent</span>
                <span class="msg-time" id="initTime">Just now</span>
              </div>
              <div class="msg-content">
                <p>Hello Supervisor. I am actively monitoring the nationwide multi-modal freight network across <strong>100 consignments</strong>.</p>
                <p style="margin-top: 6px; font-size: 12.5px; color: var(--text-muted);">
                  Currently tracking <strong>30 exceptions</strong> (10 port-stalled at JNPT Nhava Sheva, 10 in-transit breakdowns on NH-48, and 10 recovered delays). Select any shipment from the live status roster on the right or type a custom query below.
                </p>
                <div class="chat-prompt-chips">
                  <span class="prompt-chip" onclick="handleQuickPrompt('Why is SHP-1071 not delivered? Diagnose root cause, liability, and fees.')">⚡ Diagnose SHP-1071 (Port Stall)</span>
                  <span class="prompt-chip" onclick="handleQuickPrompt('Check active transit status for SHP-1081 on NH-48.')">⚡ Check SHP-1081 (NH-48 Breakdown)</span>
                  <span class="prompt-chip" onclick="handleQuickPrompt('Was there any exception in SHP-1001?')">⚡ Audit SHP-1001 (On-Time)</span>
                </div>
              </div>
            </div>
          </div>

        </div>

        <!-- Chat Input Bar -->
        <div class="chat-input-bar">
          <div class="input-wrapper">
            <input type="text" id="chatInput" placeholder="Ask a question or enter Shipment ID (e.g. Why is SHP-1071 delayed?)..." autocomplete="off">
            <button id="btnSend" class="btn-send-msg" title="Send to Agent">
              <span>Send</span>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>
            </button>
          </div>
        </div>
      </div>
    </section>

    <!-- RIGHT HALF (50%): Active Shipments & Full Status Update -->
    <section class="half-pane right-pane">
      <div class="dash-card status-card-full">
        <div class="dash-card-header">
          <div class="dash-card-title">
            <span>Active Shipments - Network Status</span>
          </div>
        </div>

        <!-- Filter & Search Toolbar -->
        <div class="roster-toolbar">
          <div class="search-mini-wrapper">
            <span class="search-mini-icon">🔍</span>
            <input type="text" id="rosterSearch" placeholder="Search by ID (e.g. SHP-1071), customer, cargo, or origin/dest...">
          </div>
          
          <div class="filter-tabs-row">
            <button class="filter-pill active" data-filter="ALL">All (100)</button>
            <button class="filter-pill pill-tab-red" data-filter="UNDELIVERED">🔴 Stalled / Undelivered (10)</button>
            <button class="filter-pill pill-tab-amber" data-filter="IN_TRANSIT_EXCEPTION">🟠 In-Transit Delay (10)</button>
            <button class="filter-pill pill-tab-recovered" data-filter="RECOVERED_EXCEPTION">🟡 Recovered (10)</button>
            <button class="filter-pill pill-tab-green" data-filter="ON_TIME">🟢 On-Time (70)</button>
          </div>
        </div>

        <!-- Full Height Status Update Roster (Pre-rendered for Instant Display) -->
        <div class="shipments-status-roster" id="shipmentsStatusRoster">
{cards_html}
        </div>

      </div>
    </section>

  </main>

  <script>
    // Embedded Initial Data for 0ms Zero-Latency Execution
    window.INITIAL_NETWORK_DATA = {json_data};
  </script>
  <script src="app.js?v=3.0"></script>
</body>
</html>
"""

with open(os.path.join(BASE_DIR, "web", "index.html"), "w", encoding="utf-8") as f:
    f.write(index_html_content)

print("index.html compiled with preloaded cards and embedded data!")
