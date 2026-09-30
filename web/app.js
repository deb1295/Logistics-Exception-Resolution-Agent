/**
 * Logistics Exception Handler - Autonomous Agent Frontend Engine
 */

let activeThreadId = null;
let networkData = null;
let activeFilter = "ALL";
let searchQuery = "";

document.addEventListener("DOMContentLoaded", () => {
  // Set initial time
  const timeEl = document.getElementById("initTime");
  if (timeEl) {
    const now = new Date();
    timeEl.innerText = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  // Event Delegation for Shipments Status Roster
  const rosterContainer = document.getElementById("shipmentsStatusRoster");
  if (rosterContainer) {
    rosterContainer.addEventListener("click", (e) => {
      const card = e.target.closest(".shipment-status-card");
      if (!card) return;
      const shpId = card.getAttribute("data-shipment-id");
      if (shpId) {
        handleQuickPrompt(`Why is ${shpId} experiencing exceptions? Check root cause, liability, and fees.`);
      }
    });
  }

  // Load initial network status and shipments list
  fetchNetworkSummary();

  // Chat Input Listeners
  const chatInput = document.getElementById("chatInput");
  const btnSend = document.getElementById("btnSend");
  const btnClearChat = document.getElementById("btnClearChat");

  if (btnSend && chatInput) {
    btnSend.addEventListener("click", () => handleSendMessage());
    chatInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        handleSendMessage();
      }
    });
  }

  if (btnClearChat) {
    btnClearChat.addEventListener("click", () => {
      const stream = document.getElementById("chatStream");
      if (stream) {
        stream.innerHTML = `
          <div class="chat-msg agent-msg">
            <div class="msg-avatar">🤖</div>
            <div class="msg-bubble">
              <div class="msg-header">
                <span class="msg-author">Apex Resolution Agent</span>
                <span class="msg-time">Just now</span>
              </div>
              <div class="msg-content">
                <p>Chat cleared. Ready for your next investigation prompt or shipment ID inquiry.</p>
                <div class="chat-prompt-chips">
                  <span class="prompt-chip" onclick="handleQuickPrompt('Why is SHP-1071 not delivered? Diagnose root cause, liability, and fees.')">⚡ Diagnose SHP-1071 (Port Stall)</span>
                  <span class="prompt-chip" onclick="handleQuickPrompt('Check active transit status for SHP-1081 on NH-48.')">⚡ Check SHP-1081 (NH-48 Breakdown)</span>
                  <span class="prompt-chip" onclick="handleQuickPrompt('Was there any exception in SHP-1001?')">⚡ Audit SHP-1001 (On-Time)</span>
                </div>
              </div>
            </div>
          </div>
        `;
      }
    });
  }

  // Roster Filter Pills
  document.querySelectorAll(".filter-pill").forEach(pill => {
    pill.addEventListener("click", () => {
      document.querySelectorAll(".filter-pill").forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      activeFilter = pill.getAttribute("data-filter");
      renderShipmentsRoster();
    });
  });

  // Search Input for Shipments Roster
  const searchInput = document.getElementById("rosterSearch");
  if (searchInput) {
    searchInput.addEventListener("input", (e) => {
      searchQuery = e.target.value.toLowerCase().trim();
      renderShipmentsRoster();
    });
  }
});

/**
 * Fetch Network Summary from Server API
 */
async function fetchNetworkSummary() {
  try {
    const res = await fetch("/api/network-summary");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    networkData = await res.json();
    
    // Update KPI indicators
    if (networkData.kpis) {
      const kpis = networkData.kpis;
      const elStalled = document.getElementById("kpiStalled");
      const elDelay = document.getElementById("kpiDelay");
      const elOnTime = document.getElementById("kpiOnTime");
      
      if (elStalled) elStalled.innerText = kpis.stalled_undelivered || 10;
      if (elDelay) elDelay.innerText = kpis.exceptions_active || 20;
      if (elOnTime) elOnTime.innerText = kpis.on_schedule || 70;
    }

    renderShipmentsRoster();
  } catch (err) {
    console.error("Failed to load network summary:", err);
    const container = document.getElementById("shipmentsStatusRoster");
    if (container) {
      container.innerHTML = `<div class="loading-state" style="color: var(--accent-rose);">Failed to load shipments status (${escapeHtml(err.message)}). Please refresh.</div>`;
    }
  }
}

/**
 * Render All Shipments Status Roster based on active filter and search query
 */
function renderShipmentsRoster() {
  const container = document.getElementById("shipmentsStatusRoster");
  if (!container || !networkData || !networkData.shipments) return;

  const filtered = networkData.shipments.filter(item => {
    // Tab filter
    if (activeFilter !== "ALL") {
      if (activeFilter === "UNDELIVERED" && item.status_type !== "UNDELIVERED") return false;
      if (activeFilter === "IN_TRANSIT_EXCEPTION" && item.status_type !== "IN_TRANSIT_EXCEPTION") return false;
      if (activeFilter === "RECOVERED_EXCEPTION" && item.status_type !== "RECOVERED_EXCEPTION") return false;
      if (activeFilter === "ON_TIME" && (item.has_exception || item.status_type === "UNDELIVERED")) return false;
    }

    // Search query filter
    if (searchQuery) {
      const matchId = item.shipment_id.toLowerCase().includes(searchQuery);
      const matchCust = (item.customer_name || "").toLowerCase().includes(searchQuery);
      const matchCargo = (item.cargo_type || "").toLowerCase().includes(searchQuery);
      const matchRoute = (item.origin + " " + item.destination).toLowerCase().includes(searchQuery);
      const matchCause = (item.root_cause || "").toLowerCase().includes(searchQuery);
      if (!matchId && !matchCust && !matchCargo && !matchRoute && !matchCause) return false;
    }

    return true;
  });

  const countBadge = document.getElementById("shipmentCountBadge");
  if (countBadge) countBadge.innerText = `${filtered.length} Shipments`;

  if (filtered.length === 0) {
    container.innerHTML = `<div class="loading-state">No matching consignments found for query.</div>`;
    return;
  }

  container.innerHTML = filtered.map(item => {
    let cardBorderClass = "card-ontime";
    let badgeClass = "badge-green";

    if (item.status_type === "UNDELIVERED") {
      cardBorderClass = "card-stalled";
      badgeClass = "badge-red";
    } else if (item.status_type === "IN_TRANSIT_EXCEPTION") {
      cardBorderClass = "card-transit-delay";
      badgeClass = "badge-amber";
    } else if (item.status_type === "RECOVERED_EXCEPTION") {
      cardBorderClass = "card-recovered";
      badgeClass = "badge-amber";
    } else if (item.status_type === "IN_TRANSIT_NOMINAL") {
      cardBorderClass = "card-ontime";
      badgeClass = "badge-blue";
    }

    const valStr = (item.declared_value_inr || 0) >= 10000000 
      ? `₹${((item.declared_value_inr || 0) / 10000000).toFixed(2)} Cr`
      : `₹${((item.declared_value_inr || 0) / 100000).toFixed(1)}L`;

    return `
      <div class="shipment-status-card ${cardBorderClass}" data-shipment-id="${escapeHtml(item.shipment_id)}">
        <div class="card-left-info">
          
          <div class="card-top-row">
            <span class="card-id">${escapeHtml(item.shipment_id)}</span>
            <span class="card-status-badge ${badgeClass}">${escapeHtml(item.status_label)}</span>
            <span class="card-customer-tag">${escapeHtml(item.customer_name || 'Standard Consignee')}</span>
            <span class="card-value-tag">${valStr}</span>
          </div>

          <div class="card-mid-row">
            <span>${escapeHtml(item.origin)}</span>
            <span class="card-route-arrow">➔</span>
            <span>${escapeHtml(item.destination)}</span>
            <span style="color: var(--text-dim); font-size: 10px;">•</span>
            <span class="card-cargo-tag">${escapeHtml(item.cargo_type)}</span>
          </div>

        </div>

        <div class="card-right-action">
          <button class="btn-card-investigate" title="Investigate ${escapeHtml(item.shipment_id)}">Investigate ➔</button>
        </div>
      </div>
    `;
  }).join("");
}

/**
 * Quick prompt click handler
 */
window.handleQuickPrompt = function(query) {
  const input = document.getElementById("chatInput");
  if (input) {
    input.value = query;
    handleSendMessage();
  }
};

/**
 * Handle Sending Message in Chat
 */
async function handleSendMessage() {
  const input = document.getElementById("chatInput");
  const query = input.value.trim();
  if (!query) return;

  input.value = "";

  // Append user message
  appendUserMessage(query);

  // Extract shipment ID flexibly from natural language input
  let shipmentId = null;
  const matchShp = query.match(/SHP[-_ ]?(\d{4})/i);
  const matchShipmentWord = query.match(/(?:shipment|consignment|order|tracking|no\.?|#)\s*#?\s*(\d{4})/i);
  const matchDigits = query.match(/\b(10\d{2}|1100)\b/);

  if (matchShp) {
    shipmentId = `SHP-${matchShp[1]}`;
  } else if (matchShipmentWord) {
    shipmentId = `SHP-${matchShipmentWord[1]}`;
  } else if (matchDigits) {
    shipmentId = `SHP-${matchDigits[1]}`;
  } else {
    // If no shipment number is referenced at all, fallback to SHP-1071
    shipmentId = "SHP-1071";
  }

  // Append loading indicator
  const loadingId = "loading-" + Math.random().toString(36).substring(7);
  appendLoadingMessage(loadingId);

  try {
    const res = await fetch("/api/triage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ shipment_id: shipmentId, user_query: query })
    });

    const data = await res.json();
    activeThreadId = data.thread_id;

    // Remove loading indicator
    removeElement(loadingId);

    if (data.is_error) {
      appendLlmErrorResponse(data.response_text, data.latency_ms);
    } else {
      appendUnifiedAgentResponse(
        shipmentId,
        data.state || {},
        data.response_text || "",
        data.tool_calls || [],
        data.is_paused,
        data.thread_id,
        data.latency_ms
      );
    }

  } catch (err) {
    console.error("Investigation failed:", err);
    removeElement(loadingId);
    appendErrorMessage(`Failed to communicate with LLM Agent: ${escapeHtml(err.message)}`);
  }
}

/**
 * Append Error Response Bubble
 */
function appendLlmErrorResponse(text, latencyMs) {
  const stream = document.getElementById("chatStream");
  const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  const formattedText = text
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/```([\s\S]*?)```/g, '<pre style="background: #1e293b; color: #f8fafc; padding: 8px; border-radius: 4px; font-size: 11px; overflow-x: auto; margin: 6px 0;"><code>$1</code></pre>')
    .replace(/\n/g, '<br>');

  const html = `
    <div class="chat-msg agent-msg">
      <div class="msg-avatar">⚠️</div>
      <div class="msg-bubble" style="border-color: #fca5a5; background-color: #fef2f2;">
        <div class="msg-header">
          <span class="msg-author" style="color: #991b1b;">LLM API Gateway Failure</span>
          <span class="msg-time">${now} • ${latencyMs || 0}ms</span>
        </div>
        <div class="msg-content">
          <div style="font-size: 12px; line-height: 1.5; color: #7f1d1d;">
            ${formattedText}
          </div>
        </div>
      </div>
    </div>
  `;
  stream.insertAdjacentHTML("beforeend", html);
  scrollToBottom();
}

/**
 * Append Unified Executive Agent Response (Audit Card + Collapsible LLM Reasoning + HITL Gate)
 */
function appendUnifiedAgentResponse(shipmentId, state, llmNarrative, toolCalls, isPaused, threadId, latencyMs) {
  const stream = document.getElementById("chatStream");
  const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  const hasException = state.has_exception;
  const isStalled = state.shipment_master?.current_status === "UNDELIVERED";
  
  let verdictBadge = `<span class="analysis-badge badge-green">ON-TIME DELIVERY</span>`;
  if (isStalled) {
    verdictBadge = `<span class="analysis-badge badge-red">CRITICAL PORT STALL</span>`;
  } else if (hasException) {
    verdictBadge = `<span class="analysis-badge badge-amber">TRANSIT EXCEPTION</span>`;
  }

  // Format currency
  const dwellFee = state.dwell_charges?.demurrage_inr || state.financial_liability_inr || 0;
  const dwellFeeStr = dwellFee > 0 ? `₹${dwellFee.toLocaleString('en-IN')}` : "₹0";
  const cargoVal = (state.shipment_master?.declared_value_inr || 0).toLocaleString('en-IN');

  const drawerId = "drawer-" + Math.random().toString(36).substring(7);
  const hitlBoxId = "hitl-" + Math.random().toString(36).substring(7);

  // Format LLM narrative markdown
  const formattedLlmText = (llmNarrative || "")
    .replace(/^### (.*$)/gim, '<strong style="font-size: 12.5px; display:block; margin: 8px 0 3px; color: var(--text-main);">$1</strong>')
    .replace(/^## (.*$)/gim, '<strong style="font-size: 13.5px; display:block; margin: 10px 0 4px; color: var(--text-main);">$1</strong>')
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/^\* (.*$)/gim, '<li style="margin-left: 14px; margin-bottom: 2px;">$1</li>')
    .replace(/```([\s\S]*?)```/g, '<pre style="background: #1e293b; color: #f8fafc; padding: 8px; border-radius: 4px; font-size: 10.5px; overflow-x: auto; margin: 6px 0;"><code>$1</code></pre>')
    .replace(/\n/g, '<br>');

  let toolsListHtml = "";
  if (toolCalls && toolCalls.length > 0) {
    toolsListHtml = `
      <div style="margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--border-color);">
        <strong style="font-size: 11px; color: var(--text-dim); text-transform: uppercase; font-family: var(--font-mono); display: block; margin-bottom: 6px;">
          FastMCP Tool Invocations (${toolCalls.length} calls):
        </strong>
        ${toolCalls.map((tc, idx) => `
          <div class="mcp-step-item" style="margin-bottom: 4px;">
            <div class="mcp-step-head"><span>STEP ${idx + 1}: ${escapeHtml(tc.tool)}</span></div>
            <div style="font-size: 10px; font-family: var(--font-mono); color: var(--text-muted); margin-top: 2px;">
              Args: ${escapeHtml(JSON.stringify(tc.args))}
            </div>
          </div>
        `).join("")}
      </div>
    `;
  }

  const html = `
    <div class="chat-msg agent-msg">
      <div class="msg-avatar">🧠</div>
      <div class="msg-bubble">
        <div class="msg-header">
          <span class="msg-author">Apex Resolution Agent (Live LLM + FastMCP)</span>
          <span class="msg-time">${now} • ${latencyMs || 85}ms</span>
        </div>
        <div class="msg-content">
          
          <!-- Diagnosis Header Box -->
          <div class="analysis-box">
            <div class="analysis-header">
              <strong style="font-size: 11.5px; color: var(--text-main); font-family: var(--font-mono);">${shipmentId} Executive Audit</strong>
              ${verdictBadge}
            </div>
            
            <div class="analysis-body">
              <div class="analysis-row">
                <span class="analysis-lbl">Customer:</span>
                <span class="analysis-val">${escapeHtml(state.shipment_master?.customer_name || "N/A")} (${escapeHtml(state.shipment_master?.customer_tier || "STANDARD")})</span>
              </div>
              <div class="analysis-row">
                <span class="analysis-lbl">Cargo / Value:</span>
                <span class="analysis-val">${escapeHtml(state.shipment_master?.cargo_type || "General")} • ₹${cargoVal} INR</span>
              </div>
              <div class="analysis-row">
                <span class="analysis-lbl">Root Cause:</span>
                <span class="analysis-val" style="font-weight: 600; color: ${hasException ? '#b91c1c' : '#166534'};">
                  ${escapeHtml(state.root_cause_diagnosis || state.root_cause || "All legs completed within SLA specs.")}
                </span>
              </div>
              <div class="analysis-row">
                <span class="analysis-lbl">Demurrage / Dwell:</span>
                <span class="analysis-val analysis-exposure">${dwellFeeStr} INR (${escapeHtml(state.dwell_charges?.facility_id || state.dwell_charges?.facility || "None")})</span>
              </div>
              <div class="analysis-row">
                <span class="analysis-lbl">Contract Liability:</span>
                <span class="analysis-val">${escapeHtml(state.carrier_liability?.liability_party || "None")} — ${escapeHtml(state.carrier_liability?.applied_clause || "Standard Terms")}</span>
              </div>
            </div>

            <!-- Collapsible Multi-Step LLM Reasoning & FastMCP Drawer -->
            <div class="mcp-accordion">
              <button class="mcp-accordion-btn" onclick="toggleDrawerById('${drawerId}')">
                <span>▸ View Detailed LLM Investigation & FastMCP Telemetry</span>
                <span style="font-family: var(--font-mono); font-size: 9.5px;">ReAct Agent</span>
              </button>
              <div id="${drawerId}" class="mcp-steps-drawer" style="display: none; background: #ffffff; padding: 10px 12px; border-top: 1px solid var(--border-color);">
                <div style="font-size: 11.5px; line-height: 1.55; color: var(--text-muted); margin-bottom: 8px;">
                  ${formattedLlmText}
                </div>
                ${toolsListHtml}
              </div>
            </div>
          </div>

          <!-- Supervisor HITL Authorization Gate -->
          ${isPaused ? `
            <div class="hitl-chat-box" id="${hitlBoxId}" style="margin-top: 10px;">
              <div class="hitl-chat-title">
                <span>🛡️</span>
                <span>Supervisor Authorization Required</span>
              </div>
              <div class="hitl-chat-desc" style="margin-bottom: 8px;">
                <strong style="color: var(--accent-rose);">Trigger:</strong> ${escapeHtml(state.hitl_reason || "High Financial Consequence / VIP Cold-Chain Risk Threshold Met.")}
              </div>
              
              ${(state.drafted_actions && state.drafted_actions.length > 0) ? `
                <div style="background: rgba(0,0,0,0.03); border: 1px solid var(--border-light); border-radius: 4px; padding: 6px 10px; margin-bottom: 10px; font-size: 11px;">
                  <strong style="color: var(--text-main); font-size: 11px; display: block; margin-bottom: 4px;">Proposed Resolution Plan:</strong>
                  <ul style="margin: 0; padding-left: 16px; color: var(--text-muted); line-height: 1.4;">
                    ${state.drafted_actions.map(act => `<li>${escapeHtml(act)}</li>`).join("")}
                  </ul>
                </div>
              ` : ''}

              <div class="hitl-btn-group">
                <button class="btn-hitl-approve" onclick="resumeHitl('${threadId}', 'APPROVED', '${hitlBoxId}')">
                  ✅ Authorize Proposed Actions & Dispatch
                </button>
                <button class="btn-hitl-escalate" onclick="resumeHitl('${threadId}', 'REJECTED', '${hitlBoxId}')">
                  ❌ Escalate to Operations Supervisor
                </button>
              </div>
            </div>
          ` : `
            <div style="margin-top: 6px; font-size: 11px; color: var(--text-dim);">
              <strong>Status:</strong> Autonomous triage complete. Dispatch memo published to event stream.
            </div>
          `}

        </div>
      </div>
    </div>
  `;

  stream.insertAdjacentHTML("beforeend", html);
  scrollToBottom();
}

/**
 * Append User Message Bubble
 */
function appendUserMessage(text) {
  const stream = document.getElementById("chatStream");
  const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const msgHtml = `
    <div class="chat-msg user-msg">
      <div class="msg-avatar">👤</div>
      <div class="msg-bubble">
        <div class="msg-header">
          <span class="msg-author">You (Supervisor)</span>
          <span class="msg-time">${now}</span>
        </div>
        <div class="msg-content">
          <p>${escapeHtml(text)}</p>
        </div>
      </div>
    </div>
  `;
  stream.insertAdjacentHTML("beforeend", msgHtml);
  scrollToBottom();
}

/**
 * Append Loading Message
 */
function appendLoadingMessage(id) {
  const stream = document.getElementById("chatStream");
  const msgHtml = `
    <div class="chat-msg agent-msg" id="${id}">
      <div class="msg-avatar">🤖</div>
      <div class="msg-bubble">
        <div style="display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-dim);">
          <div class="pulse-dot"></div>
          <span>LangGraph stateful graph running FastMCP tool inspection...</span>
        </div>
      </div>
    </div>
  `;
  stream.insertAdjacentHTML("beforeend", msgHtml);
  scrollToBottom();
}

/**
 * Handle Resuming LangGraph from HITL Gate
 */
window.resumeHitl = async function(threadId, decision, boxId) {
  const box = document.getElementById(boxId);
  if (box) {
    box.innerHTML = `
      <div style="font-size: 11.5px; color: var(--text-muted); display: flex; align-items: center; gap: 6px;">
        <div class="pulse-dot"></div>
        <span>Submitting supervisor decision [${decision}] to LangGraph checkpointer...</span>
      </div>
    `;
  }

  try {
    const res = await fetch("/api/hitl-resume", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        thread_id: threadId,
        decision: decision,
        notes: `Supervisor decision via Web UI: ${decision}`
      })
    });

    const data = await res.json();
    if (box) {
      box.className = "hitl-chat-box";
      box.style.backgroundColor = decision === "APPROVED" ? "#f0fdf4" : "#fef2f2";
      box.style.borderColor = decision === "APPROVED" ? "#bbf7d0" : "#fecaca";
      box.innerHTML = `
        <div style="font-size: 11.5px; font-weight: 700; color: ${decision === 'APPROVED' ? '#166534' : '#991b1b'}; display: flex; align-items: center; gap: 5px;">
          <span>${decision === 'APPROVED' ? '✅' : '❌'}</span>
          <span>Supervisor Decision Logged: ${decision}</span>
        </div>
        <div style="font-size: 11px; color: var(--text-muted); margin-top: 3px;">
          LangGraph state resumed successfully in ${data.latency_ms}ms. Final dispatch action executed.
        </div>
      `;
    }
  } catch (err) {
    console.error("Failed to resume HITL:", err);
    if (box) box.innerHTML = `<div style="color: var(--accent-rose); font-size: 11px;">Error submitting approval.</div>`;
  }
};

/**
 * Toggle FastMCP Drawer Accordion
 */
window.toggleDrawerById = function(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.style.display = (el.style.display === "none" || el.style.display === "") ? "flex" : "none";
};

function appendErrorMessage(msg) {
  const stream = document.getElementById("chatStream");
  const html = `
    <div class="chat-msg agent-msg">
      <div class="msg-avatar" style="color: var(--accent-rose);">⚠️</div>
      <div class="msg-bubble" style="border-color: #fecaca; background-color: #fef2f2;">
        <div style="font-size: 11.5px; color: #991b1b;">${escapeHtml(msg)}</div>
      </div>
    </div>
  `;
  stream.insertAdjacentHTML("beforeend", html);
  scrollToBottom();
}

function scrollToBottom() {
  const stream = document.getElementById("chatStream");
  if (stream) stream.scrollTop = stream.scrollHeight;
}

function removeElement(id) {
  const el = document.getElementById(id);
  if (el) el.remove();
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
