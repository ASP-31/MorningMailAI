// MorningMail AI - Single Page Dashboard Javascript Handler

document.addEventListener("DOMContentLoaded", () => {
    // --- Global State ---
    let emailsData = [];
    let preferencesData = {};

    // --- DOM Elements Cache ---
    const gmailStatusBadge = document.getElementById("gmail-status-badge");
    const gmailStatusText = document.getElementById("gmail-status-text");
    const gmailConnectBtn = document.getElementById("gmail-connect-btn");
    const gmailDisconnectBtn = document.getElementById("gmail-disconnect-btn");
    
    const metricTotal = document.getElementById("metric-total");
    const metricImportant = document.getElementById("metric-important");
    const metricIgnored = document.getElementById("metric-ignored");
    const metricSchedule = document.getElementById("metric-schedule");
    
    const emailList = document.getElementById("email-list");
    const emailListLoading = document.getElementById("email-list-loading");
    const emailListEmpty = document.getElementById("email-list-empty");
    const emailSearch = document.getElementById("email-search");
    const emailCategoryFilter = document.getElementById("email-category-filter");
    const filterAllBtn = document.getElementById("filter-all-btn");
    const filterImportantBtn = document.getElementById("filter-important-btn");
    
    const triggerDigestBtn = document.getElementById("trigger-digest-btn");
    const consoleOutputContainer = document.getElementById("console-output-container");
    const consoleOutput = document.getElementById("console-output");
    const clearConsoleBtn = document.getElementById("clear-console-btn");
    
    const whatsappMessageEmpty = document.getElementById("whatsapp-message-empty");
    const whatsappMessageBubble = document.getElementById("whatsapp-message-bubble");
    const whatsappBubbleContent = document.getElementById("whatsapp-bubble-content");
    const whatsappBubbleTime = document.getElementById("whatsapp-bubble-time");
    
    const settingsForm = document.getElementById("settings-form");
    const prefDigestTime = document.getElementById("pref-digest-time");
    const prefTimezone = document.getElementById("pref-timezone");
    const prefWhatsappNumber = document.getElementById("pref-whatsapp-number");
    const prefAiProvider = document.getElementById("pref-ai-provider");
    const prefAiModel = document.getElementById("pref-ai-model");
    const prefWeatherLocation = document.getElementById("pref-weather-location");
    const prefIncludeWeather = document.getElementById("pref-include-weather");
    
    const ruleForm = document.getElementById("rule-form");
    const ruleType = document.getElementById("rule-type");
    const rulePattern = document.getElementById("rule-pattern");
    const ruleAction = document.getElementById("rule-action");
    const rulesTableBody = document.getElementById("rules-table-body");
    const rulesEmptyState = document.getElementById("rules-empty-state");
    
    const muteInput = document.getElementById("mute-input");
    const addMuteBtn = document.getElementById("add-mute-btn");
    const mutesList = document.getElementById("mutes-list");
    const mutesEmptyState = document.getElementById("mutes-empty-state");
    
    const historyTableBody = document.getElementById("history-table-body");
    const historyEmptyState = document.getElementById("history-empty-state");
    
    const digestModal = document.getElementById("digest-modal");
    const modalDigestText = document.getElementById("modal-digest-text");
    const closeModalBtn = document.getElementById("close-modal-btn");
    
    const toast = document.getElementById("toast");
    const toastMessage = document.getElementById("toast-message");

    // --- Toast Notifications Helper ---
    function showToast(message, duration = 3000) {
        toastMessage.innerText = message;
        toast.classList.remove("hide");
        setTimeout(() => {
            toast.classList.add("hide");
        }, duration);
    }

    // --- Tab Switching Logic ---
    const tabButtons = document.querySelectorAll(".tab-btn");
    const tabContents = document.querySelectorAll(".tab-content");

    tabButtons.forEach(btn => {
        btn.addEventListener("click", () => {
            const targetTab = btn.getAttribute("data-tab");
            
            tabButtons.forEach(b => b.classList.remove("active"));
            tabContents.forEach(c => c.classList.remove("active"));
            
            btn.classList.add("active");
            document.getElementById(targetTab).classList.add("active");
            
            // Context reload on tab change
            if (targetTab === "tab-rules") loadRules();
            if (targetTab === "tab-mutes") loadMutes();
            if (targetTab === "tab-history") loadHistory();
        });
    });

    // --- Check URL parameters for Gmail OAuth status ---
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.has("oauth")) {
        const oauthStatus = urlParams.get("oauth");
        if (oauthStatus === "success") {
            showToast("Gmail account successfully linked!", 4000);
        } else {
            const err = urlParams.get("error") || "Unknown error";
            showToast(`Failed to link Gmail: ${err}`, 5000);
        }
        // Clean query parameters from URL history without reloading
        window.history.replaceState({}, document.title, window.location.pathname);
    }

    // --- Gmail OAuth Connection Management ---
    async function checkGmailStatus() {
        try {
            const res = await fetch("/api/auth/gmail/status");
            const data = await res.json();
            
            if (data.connected) {
                gmailStatusBadge.className = "badge status-badge connected";
                gmailStatusText.innerHTML = `<i class="fa-solid fa-circle-check"></i> Connected to ${data.email}`;
                gmailConnectBtn.classList.add("hide");
                gmailDisconnectBtn.classList.remove("hide");
            } else {
                gmailStatusBadge.className = "badge status-badge disconnected";
                gmailStatusText.innerHTML = `<i class="fa-solid fa-circle-xmark"></i> Gmail Disconnected`;
                
                if (data.oauth_configured_in_env) {
                    gmailConnectBtn.classList.remove("hide");
                } else {
                    gmailConnectBtn.classList.add("hide");
                    gmailStatusText.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i> Gmail OAuth not configured in .env`;
                }
                gmailDisconnectBtn.classList.add("hide");
            }
        } catch (err) {
            console.error("Failed to fetch Gmail OAuth status:", err);
        }
    }

    gmailConnectBtn.addEventListener("click", () => {
        window.location.href = "/api/auth/gmail/login";
    });

    gmailDisconnectBtn.addEventListener("click", async () => {
        if (!confirm("Are you sure you want to unlink your Gmail account? MorningMail will fall back to simulation mode.")) return;
        
        try {
            const res = await fetch("/api/auth/gmail/disconnect", { method: "POST" });
            const data = await res.json();
            if (data.status === "success") {
                showToast("Gmail account unlinked.");
                checkGmailStatus();
            }
        } catch (err) {
            showToast("Failed to disconnect Gmail account.");
        }
    });

    // --- Metrics & Dashboard Counter Updates ---
    function updateMetrics(emails) {
        metricTotal.innerText = emails.length;
        const importantCount = emails.filter(e => e.important).length;
        metricImportant.innerText = importantCount;
        metricIgnored.innerText = emails.length - importantCount;
    }

    // --- Processed Emails Log Render ---
    let currentFilterImportant = null; // null = all, true = important only

    async function loadEmails() {
        emailListLoading.classList.remove("hide");
        emailListEmpty.classList.add("hide");
        emailList.innerHTML = "";

        try {
            // Build query params
            let url = "/api/emails?limit=50";
            if (currentFilterImportant !== null) {
                url += `&important_only=${currentFilterImportant}`;
            }
            const cat = emailCategoryFilter.value;
            if (cat && cat !== "All") {
                if (cat === "Unimportant") {
                    url += `&important_only=false`;
                } else {
                    url += `&category=${cat}`;
                }
            }
            const searchVal = emailSearch.value.trim();
            if (searchVal) {
                url += `&search=${encodeURIComponent(searchVal)}`;
            }

            const res = await fetch(url);
            emailsData = await res.json();

            emailListLoading.classList.add("hide");

            if (emailsData.length === 0) {
                emailListEmpty.classList.remove("hide");
                updateMetrics([]);
                return;
            }

            updateMetrics(emailsData);
            renderEmails(emailsData);
        } catch (err) {
            emailListLoading.classList.add("hide");
            emailListEmpty.classList.remove("hide");
            emailListEmpty.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i> Error loading email logs from database.`;
            console.error("Failed to load emails list:", err);
        }
    }

    function renderEmails(emails) {
        emailList.innerHTML = "";
        
        emails.forEach(email => {
            const emailCard = document.createElement("div");
            emailCard.className = `email-card glass ${email.important ? '' : 'unimportant'}`;
            
            // Format Datetime
            const emailDate = new Date(email.timestamp).toLocaleString();
            
            // Priority Tag
            const priorityTag = email.important 
                ? `<span class="priority-badge ${email.priority.toLowerCase()}">${email.priority}</span>` 
                : "";
                
            // Category Tag
            const categoryClass = email.category.toLowerCase();
            const categoryTag = `<span class="cat-badge ${categoryClass}">${email.category}</span>`;
            
            // Action badge
            let actionBadge = "";
            if (email.important && email.action_required) {
                actionBadge = `<span class="priority-badge high" title="Action Required"><i class="fa-solid fa-triangle-exclamation"></i> Action</span>`;
            }

            // Summary or Reason section
            let summarySection = "";
            if (email.important) {
                summarySection = `<div class="email-summary-box"><strong>Summary:</strong> ${email.summary || 'No summary generated.'}</div>`;
            } else {
                summarySection = `<div class="email-reason-box"><strong>Ignored Reason:</strong> ${email.reason || 'Classified as low priority.'}</div>`;
            }

            // Feedback button states
            const thumbUpActive = email.user_feedback === "thumbs_up" ? "active" : "";
            const thumbDownActive = email.user_feedback === "thumbs_down" ? "active" : "";
            const muteActive = email.user_feedback === "muted" ? "active" : "";

            // Deadline badge
            let deadlineBadge = "";
            if (email.important && email.deadline) {
                deadlineBadge = `<span class="deadline-badge"><i class="fa-solid fa-calendar-day"></i> Due: ${email.deadline}</span>`;
            }

            emailCard.innerHTML = `
                <div class="email-card-header">
                    <div class="email-meta">
                        <span class="email-sender" title="${email.sender}">${cleanSenderName(email.sender)}</span>
                        <span class="email-date">${emailDate}</span>
                    </div>
                    <div class="email-labels">
                        ${actionBadge}
                        ${priorityTag}
                        ${categoryTag}
                    </div>
                </div>
                
                <h3 class="email-subject">${email.subject}</h3>
                
                ${summarySection}
                
                <div class="email-body-snippet" onclick="toggleSnippetExpansion(this)">
                    ${email.body_snippet}
                </div>
                
                <div class="email-card-footer">
                    <div>
                        ${deadlineBadge}
                    </div>
                    <div class="feedback-controls">
                        <button class="btn-icon thumbs-up ${thumbUpActive}" title="Mark Important (Thumbs Up)" onclick="submitFeedback(${email.id}, 'thumbs_up')">
                            <i class="fa-solid fa-thumbs-up"></i>
                        </button>
                        <button class="btn-icon thumbs-down ${thumbDownActive}" title="Mark Unimportant (Thumbs Down)" onclick="submitFeedback(${email.id}, 'thumbs_down')">
                            <i class="fa-solid fa-thumbs-down"></i>
                        </button>
                        <button class="btn-icon mute-sender ${muteActive}" title="Mute Sender" onclick="submitFeedback(${email.id}, 'muted')">
                            <i class="fa-solid fa-bell-slash"></i>
                        </button>
                    </div>
                </div>
            `;
            
            emailList.appendChild(emailCard);
        });
    }

    function cleanSenderName(senderStr) {
        if (!senderStr) return "Unknown";
        if (senderStr.includes("<")) {
            return senderStr.split("<")[0].trim().replace(/"/g, "");
        }
        return senderStr;
    }

    // Toggle body snippet collapse/expand
    window.toggleSnippetExpansion = (element) => {
        element.classList.toggle("expanded");
    };

    // Submit user thumbs feedback
    window.submitFeedback = async (emailId, type) => {
        try {
            const res = await fetch(`/api/emails/${emailId}/feedback`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ feedback: type })
            });
            const data = await res.json();
            if (data.status === "success") {
                showToast("Feedback recorded. Rules updated.");
                loadEmails(); // Refresh the list to reflect new feedback indicators
            }
        } catch (err) {
            showToast("Failed to record feedback.");
        }
    };

    // Filter bindings
    filterAllBtn.addEventListener("click", () => {
        filterAllBtn.classList.add("active");
        filterImportantBtn.classList.remove("active");
        currentFilterImportant = null;
        loadEmails();
    });

    filterImportantBtn.addEventListener("click", () => {
        filterImportantBtn.classList.add("active");
        filterAllBtn.classList.remove("active");
        currentFilterImportant = true;
        loadEmails();
    });

    emailCategoryFilter.addEventListener("change", loadEmails);
    
    // Simple debounce search handler
    let searchTimeout;
    emailSearch.addEventListener("input", () => {
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(loadEmails, 400);
    });

    // --- Manual Digest Orchestration Trigger ---
    triggerDigestBtn.addEventListener("click", async () => {
        triggerDigestBtn.disabled = true;
        triggerDigestBtn.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> Checking Inbox & Sending...`;
        
        consoleOutputContainer.classList.remove("hide");
        consoleOutput.innerText = "[STAGGERED START] Triggering Gmail checks and running AI classification pipeline...\n";

        try {
            const res = await fetch("/api/digests/trigger", { method: "POST" });
            const data = await res.json();
            
            consoleOutput.innerText += `Status: ${data.status.toUpperCase()}\n`;
            consoleOutput.innerText += `Checked: ${data.emails_checked} emails\n`;
            consoleOutput.innerText += `Processed & Saved: ${data.emails_processed} new emails\n`;
            consoleOutput.innerText += `Important: ${data.important_count} emails\n`;
            consoleOutput.innerText += `Ignored: ${data.unimportant_count} emails\n\n`;
            consoleOutput.innerText += `--- COMPILED DIGEST PAYLOAD ---\n${data.digest}\n`;
            
            if (data.error) {
                consoleOutput.innerText += `\nError details: ${data.error}\n`;
                showToast("Digest run completed with warnings.");
            } else {
                showToast("Digest sent successfully!");
            }
            
            // Reload UI lists
            loadEmails();
            loadLatestSimulatorMessage();
            loadHistory();
        } catch (err) {
            consoleOutput.innerText += `\nExecution Error: API connection failed or request timed out.\n`;
            showToast("Failed to run digest trigger.");
        } finally {
            triggerDigestBtn.disabled = false;
            triggerDigestBtn.innerHTML = `<i class="fa-solid fa-play"></i> Trigger Daily Digest Now`;
        }
    });

    clearConsoleBtn.addEventListener("click", () => {
        consoleOutputContainer.classList.add("hide");
        consoleOutput.innerText = "";
    });

    // --- WhatsApp Simulator Mobile Screen Sync ---
    async function loadLatestSimulatorMessage() {
        try {
            const res = await fetch("/api/digests/simulator-latest");
            const data = await res.json();
            
            if (data.content) {
                whatsappMessageEmpty.classList.add("hide");
                whatsappMessageBubble.classList.remove("hide");
                
                // Replace *bold* markers with <strong> templates
                let formatted = data.content
                    .replace(/\*(.*?)\*/g, "<strong>$1</strong>")
                    .replace(/_(.*?)_/g, "<em>$1</em>");
                
                whatsappBubbleContent.innerHTML = formatted;
                
                // Format current display time
                const now = new Date();
                whatsappBubbleTime.innerText = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
            } else {
                whatsappMessageEmpty.classList.remove("hide");
                whatsappMessageBubble.classList.add("hide");
            }
        } catch (err) {
            console.error("Failed to load latest simulated WhatsApp message:", err);
        }
    }

    // --- Tab 1: Preferences Settings Form ---
    async function loadPreferences() {
        try {
            const res = await fetch("/api/preferences");
            preferencesData = await res.json();
            
            prefDigestTime.value = preferencesData.digest_time || "07:00";
            prefTimezone.value = preferencesData.timezone || "Asia/Kolkata";
            prefWhatsappNumber.value = preferencesData.whatsapp_number || "";
            prefAiProvider.value = preferencesData.ai_provider || "gemini";
            prefAiModel.value = preferencesData.ai_model || "gemini-1.5-flash";
            prefWeatherLocation.value = preferencesData.weather_location || "Mumbai";
            prefIncludeWeather.checked = preferencesData.include_weather ?? true;
            
            metricSchedule.innerText = preferencesData.digest_time || "07:00";
        } catch (err) {
            showToast("Failed to retrieve user preferences.");
        }
    }

    settingsForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        
        const payload = {
            digest_time: prefDigestTime.value.trim(),
            timezone: prefTimezone.value.trim(),
            whatsapp_number: prefWhatsappNumber.value.trim(),
            ai_provider: prefAiProvider.value,
            ai_model: prefAiModel.value.trim(),
            weather_location: prefWeatherLocation.value.trim(),
            include_weather: prefIncludeWeather.checked
        };
        
        try {
            const res = await fetch("/api/preferences", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (data.status === "success") {
                showToast("Configuration saved successfully.");
                metricSchedule.innerText = payload.digest_time;
                loadPreferences(); // Refresh variables
            }
        } catch (err) {
            showToast("Failed to save configuration settings.");
        }
    });

    // --- Tab 2: Custom Override Rules Management ---
    async function loadRules() {
        rulesTableBody.innerHTML = "";
        
        try {
            const res = await fetch("/api/preferences/rules");
            const rules = await res.json();
            
            if (rules.length === 0) {
                rulesEmptyState.classList.remove("hide");
                return;
            }
            
            rulesEmptyState.classList.add("hide");
            
            rules.forEach((rule, idx) => {
                const tr = document.createElement("tr");
                
                const actionBadgeClass = rule.action === "important" ? "priority-badge high" : "priority-badge low";
                const ruleTypeText = rule.type.toUpperCase();

                tr.innerHTML = `
                    <td><strong>${ruleTypeText}</strong></td>
                    <td><code>${rule.pattern}</code></td>
                    <td><span class="${actionBadgeClass}">${rule.action}</span></td>
                    <td class="col-actions">
                        <button class="btn btn-danger btn-sm" onclick="deleteRule(${idx})">
                            <i class="fa-solid fa-trash-can"></i> Delete
                        </button>
                    </td>
                `;
                rulesTableBody.appendChild(tr);
            });
        } catch (err) {
            console.error("Failed to load rules list:", err);
        }
    }

    ruleForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        
        const payload = {
            type: ruleType.value,
            pattern: rulePattern.value.trim(),
            action: ruleAction.value
        };
        
        try {
            const res = await fetch("/api/preferences/rules", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (data.status === "success") {
                showToast("Custom classification rule added.");
                rulePattern.value = "";
                loadRules();
            }
        } catch (err) {
            showToast("Failed to save custom override rule.");
        }
    });

    window.deleteRule = async (index) => {
        if (!confirm("Delete this rule? Future email classifications will use standard LLM parameters.")) return;
        
        try {
            const res = await fetch(`/api/preferences/rules/${index}`, { method: "DELETE" });
            const data = await res.json();
            if (data.status === "success") {
                showToast("Rule deleted.");
                loadRules();
            }
        } catch (err) {
            showToast("Failed to delete rule.");
        }
    };

    // --- Tab 3: Mute List Management ---
    async function loadMutes() {
        mutesList.innerHTML = "";
        
        try {
            const res = await fetch("/api/preferences/mutes");
            const mutes = await res.json();
            
            if (mutes.length === 0) {
                mutesEmptyState.classList.remove("hide");
                return;
            }
            
            mutesEmptyState.classList.add("hide");
            
            mutes.forEach(sender => {
                const li = document.createElement("li");
                li.className = "mute-item glass";
                li.innerHTML = `
                    <span>${sender}</span>
                    <button class="btn btn-danger btn-sm" onclick="removeMute('${sender}')">
                        <i class="fa-solid fa-trash-can"></i> Unmute
                    </button>
                `;
                mutesList.appendChild(li);
            });
        } catch (err) {
            console.error("Failed to load mute list:", err);
        }
    }

    addMuteBtn.addEventListener("click", async () => {
        const sender = muteInput.value.trim();
        if (!sender) return;
        
        try {
            const res = await fetch("/api/preferences/mutes", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ sender: sender })
            });
            const data = await res.json();
            if (data.status === "success") {
                showToast(`Sender '${sender}' muted successfully.`);
                muteInput.value = "";
                loadMutes();
            }
        } catch (err) {
            showToast("Failed to add sender to mute list.");
        }
    });

    window.removeMute = async (sender) => {
        try {
            const res = await fetch("/api/preferences/mutes", {
                method: "DELETE",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ sender: sender })
            });
            const data = await res.json();
            if (data.status === "success") {
                showToast(`Mute removed for '${sender}'.`);
                loadMutes();
            }
        } catch (err) {
            showToast("Failed to remove sender from mute list.");
        }
    };

    // --- Tab 4: Historic run logs ---
    async function loadHistory() {
        historyTableBody.innerHTML = "";
        
        try {
            const res = await fetch("/api/digests/history?limit=20");
            const history = await res.json();
            
            if (history.length === 0) {
                historyEmptyState.classList.remove("hide");
                return;
            }
            
            historyEmptyState.classList.add("hide");
            
            history.forEach(item => {
                const tr = document.createElement("tr");
                const sentTime = new Date(item.sent_at).toLocaleString();
                const statusBadge = item.status === "success" 
                    ? `<span class="priority-badge low" style="color:var(--color-green); background:rgba(0,230,118,0.1)">SUCCESS</span>` 
                    : `<span class="priority-badge high" style="color:var(--color-red); background:rgba(255,23,68,0.1)">FAILED</span>`;

                tr.innerHTML = `
                    <td>${sentTime}</td>
                    <td>${statusBadge}</td>
                    <td><strong>${item.total_emails_processed}</strong></td>
                    <td><strong>${item.important_count}</strong></td>
                    <td>${item.unimportant_count}</td>
                    <td class="col-actions">
                        <button class="btn btn-primary btn-sm" onclick="viewHistoryContent(${item.id})">
                            <i class="fa-solid fa-eye"></i> View Text
                        </button>
                    </td>
                `;
                historyTableBody.appendChild(tr);
            });
        } catch (err) {
            console.error("Failed to load run history:", err);
        }
    }

    // Modal Trigger for historical logs
    let historyRecords = [];
    window.viewHistoryContent = async (id) => {
        try {
            // Get records
            const res = await fetch("/api/digests/history?limit=20");
            const records = await res.json();
            
            const record = records.find(r => r.id === id);
            if (record) {
                // Populate modal text
                modalDigestText.innerText = record.digest_content;
                if (record.status === "failed" && record.error_message) {
                    modalDigestText.innerText += `\n\n[ERROR LOGS]: ${record.error_message}`;
                }
                
                // Show modal
                digestModal.classList.remove("hide");
            }
        } catch (err) {
            showToast("Failed to read historical digest content.");
        }
    };

    closeModalBtn.addEventListener("click", () => {
        digestModal.classList.add("hide");
    });
    
    // Close modal if user clicks background shadow
    window.addEventListener("click", (e) => {
        if (e.target === digestModal) {
            digestModal.classList.add("hide");
        }
    });

    // --- INITIAL INITIALIZATION SEQUENCES ---
    function initialize() {
        checkGmailStatus();
        loadPreferences();
        loadEmails();
        loadLatestSimulatorMessage();
    }

    initialize();
});
