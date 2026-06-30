// Billae Web Assistant Dashboard Controller

let ws;
let speechRecognition;
let browserTTS = false;
let settingsData = {};
const API_URL = window.location.origin;
const WS_URL = `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/ws`;

document.addEventListener("DOMContentLoaded", () => {
    initApp();
    connectWebSocket();
    setupEventListeners();
    loadDashboardData();
});

function initApp() {
    // 1. Clock in Sidebar
    setInterval(() => {
        const now = new Date();
        document.getElementById("system-time").innerText = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    }, 1000);
    
    // 2. Initialize Browser Speech Recognition (STT Fallback)
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRecognition) {
        speechRecognition = new SpeechRecognition();
        speechRecognition.continuous = false;
        speechRecognition.interimResults = false;
        speechRecognition.lang = 'en-US';
        
        speechRecognition.onstart = () => {
            document.getElementById("mic-btn").classList.add("active");
            setVisualizerState("listening");
            updateVisualizerLabel("Listening...");
        };
        
        speechRecognition.onend = () => {
            document.getElementById("mic-btn").classList.remove("active");
        };
        
        speechRecognition.onresult = (event) => {
            const transcript = event.results[0][0].transcript;
            appendMessage("user", transcript);
            sendWSMessage("text_query", transcript);
            setVisualizerState("processing");
            updateVisualizerLabel("Processing...");
        };
        
        speechRecognition.onerror = (e) => {
            console.error("Speech recognition error", e);
            showLog(`STT Error: ${e.error}`);
            setVisualizerState("sleeping");
            updateVisualizerLabel("Error.");
        };
    } else {
        console.warn("Speech Recognition not supported in this browser.");
    }
}

// ----------------- WebSocket Connection -----------------

function connectWebSocket() {
    showLog("Connecting to Billae websocket...");
    ws = new WebSocket(WS_URL);
    
    ws.onopen = () => {
        showLog("WebSocket connected.");
        updateConnectionBadge(true);
    };
    
    ws.onclose = () => {
        showLog("WebSocket disconnected. Retrying in 4 seconds...");
        updateConnectionBadge(false);
        setTimeout(connectWebSocket, 4000);
    };
    
    ws.onerror = (e) => {
        console.error("WebSocket error:", e);
    };
    
    ws.onmessage = (event) => {
        const payload = JSON.parse(event.data);
        const { type, data } = payload;
        
        switch (type) {
            case "log":
                appendTerminalLog(data);
                break;
            case "state_change":
                setVisualizerState(data);
                break;
            case "assistant_status":
                updateAssistantStatus(data);
                break;
            case "user_message":
                appendMessage("user", data);
                break;
            case "assistant_response":
                appendMessage("assistant", data);
                break;
            case "play_sound":
                if (data === "activate") {
                    playActivationChime();
                }
                break;
            case "speak_web":
                speakTextWeb(data);
                break;
            case "play_audio":
                playAudioBuffer(data.audio, data.type);
                break;
            case "reminder_alert":
                triggerReminderAlert(data);
                break;
            case "whatsapp_qr":
                displayWhatsAppQR(data);
                break;
            case "calendar_view":
                displayCalendarView(data);
                break;
            case "search_results":
                displaySearchResults(data);
                break;
            default:
                console.log("Unhandled WS message:", type, data);
        }
    };
}

function sendWSMessage(type, data) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type, data }));
    } else {
        console.error("WebSocket not connected.");
        appendMessage("assistant", "System error: Back-end connection disconnected.");
    }
}

// ----------------- UI Controllers -----------------

function setupEventListeners() {
    // 1. Tab Switching
    const navButtons = document.querySelectorAll(".nav-btn");
    navButtons.forEach(btn => {
        btn.addEventListener("click", () => {
            const tabId = btn.getAttribute("data-tab");
            
            // Toggle buttons
            navButtons.forEach(b => b.classList.remove("active"));
            btn.classList.add("active");
            
            // Toggle content
            const tabContents = document.querySelectorAll(".tab-content");
            tabContents.forEach(content => content.classList.remove("active"));
            document.getElementById(`tab-${tabId}`).classList.add("active");
            
            // Load specific tab data
            if (tabId === "tasks") loadTasksAndReminders();
            if (tabId === "memory") loadMemoryBank();
            if (tabId === "settings") loadSettings();
        });
    });

    // 2. Chat Input Send
    const queryInput = document.getElementById("query-input");
    const sendBtn = document.getElementById("send-btn");
    
    const triggerSend = () => {
        const text = queryInput.value.trim();
        if (text) {
            appendMessage("user", text);
            sendWSMessage("text_query", text);
            queryInput.value = "";
            setVisualizerState("processing");
            updateVisualizerLabel("Thinking...");
        }
    };
    
    sendBtn.addEventListener("click", triggerSend);
    queryInput.addEventListener("keypress", (e) => {
        if (e.key === "Enter") triggerSend();
    });

    // 3. Microphone Button
    const micBtn = document.getElementById("mic-btn");
    micBtn.addEventListener("click", () => {
        if (speechRecognition) {
            try {
                speechRecognition.start();
            } catch (e) {
                speechRecognition.stop();
            }
        } else {
            alert("Speech recognition is not supported in this browser. Please type your query.");
        }
    });
    
    // 4. Memory Save Button
    document.getElementById("save-mem-btn").addEventListener("click", () => {
        const key = document.getElementById("mem-key-input").value.trim();
        const val = document.getElementById("mem-val-input").value.trim();
        if (key && val) {
            saveMemory(key, val);
        }
    });

    // 5. LLM Provider Change Listener
    document.getElementById("setting-llm-provider").addEventListener("change", updateLLMSettingsUI);
}

function updateConnectionBadge(connected) {
    const badge = document.getElementById("conn-badge");
    const dot = badge.querySelector(".badge-dot");
    const text = badge.querySelector(".badge-text");
    
    if (connected) {
        dot.className = "badge-dot dot-online";
        text.innerText = "Online";
    } else {
        dot.className = "badge-dot dot-offline";
        text.innerText = "Offline";
    }
}

function setVisualizerState(state) {
    // states: sleeping (idle), listening, processing, speaking
    const container = document.getElementById("visualizer-container");
    const glow = document.getElementById("status-glow");
    const text = document.getElementById("status-text");
    
    container.className = "visualizer-container";
    glow.className = "glow-circle";
    
    if (state === "idle" || state === "sleeping") {
        glow.classList.add("state-sleeping");
        text.innerText = "Sleeping";
        updateVisualizerLabel("Listening for wake word...");
    } else if (state === "listening") {
        container.classList.add("visualizing");
        glow.classList.add("state-listening");
        text.innerText = "Listening";
        updateVisualizerLabel("I'm listening...");
    } else if (state === "processing") {
        glow.classList.add("state-processing");
        text.innerText = "Thinking";
        updateVisualizerLabel("Processing...");
    } else if (state === "speaking") {
        container.classList.add("visualizing");
        glow.classList.add("state-speaking");
        text.innerText = "Speaking";
        updateVisualizerLabel("Billae is speaking...");
    }
}

function updateVisualizerLabel(label) {
    document.getElementById("visualizer-label").innerText = label;
}

function updateAssistantStatus(status) {
    document.getElementById("status-text").innerText = status;
}

// ----------------- Chat UI Helpers -----------------

function appendMessage(role, text) {
    const container = document.getElementById("chat-messages");
    const msgDiv = document.createElement("div");
    msgDiv.className = `message ${role}`;
    
    const avatar = document.createElement("div");
    avatar.className = "msg-avatar";
    avatar.innerText = role === "user" ? "U" : "B";
    
    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    // Render basic markdown formatting links
    bubble.innerHTML = formatMarkdown(text);
    
    msgDiv.appendChild(avatar);
    msgDiv.appendChild(bubble);
    container.appendChild(msgDiv);
    
    // Auto-scroll
    container.scrollTop = container.scrollHeight;
}

function formatMarkdown(text) {
    if (!text) return "";
    // Basic Markdown replacements (links, bold)
    let parsed = text
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
        .replace(/\*(.*?)\*/g, "<em>$1</em>")
        .replace(/\[(.*?)\]\((.*?)\)/g, '<a href="$2" target="_blank">$1</a>')
        .replace(/\n/g, "<br>");
    return parsed;
}

// ----------------- Audio Fallback Syntheses -----------------

function playActivationChime() {
    // Generate a beautiful synth frequency using Web Audio API
    try {
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        
        const playTone = (freq, start, duration) => {
            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            
            osc.type = "sine";
            osc.frequency.setValueAtTime(freq, start);
            
            gain.gain.setValueAtTime(0.15, start);
            gain.gain.exponentialRampToValueAtTime(0.001, start + duration);
            
            osc.connect(gain);
            gain.connect(audioCtx.destination);
            
            osc.start(start);
            osc.stop(start + duration);
        };
        
        const now = audioCtx.currentTime;
        playTone(523.25, now, 0.12); // C5
        playTone(659.25, now + 0.08, 0.15); // E5
        playTone(783.99, now + 0.16, 0.25); // G5
    } catch (e) {
        console.warn("Web Audio chime failed:", e);
    }
}

function speakTextWeb(text) {
    // Web speech synthesis API fallback
    if ('speechSynthesis' in window) {
        // Clean out commands if present
        const cleanText = text.replace(/\[COMMAND:.*?\]/g, "");
        const utterance = new SpeechSynthesisUtterance(cleanText);
        
        utterance.onstart = () => {
            setVisualizerState("speaking");
        };
        
        utterance.onend = () => {
            setVisualizerState("idle");
        };
        
        window.speechSynthesis.speak(utterance);
    } else {
        console.error("Speech Synthesis not supported in this browser.");
    }
}

function playAudioBuffer(base64Audio, mimeType) {
    try {
        const binaryString = atob(base64Audio);
        const len = binaryString.length;
        const bytes = new Uint8Array(len);
        for (let i = 0; i < len; i++) {
            bytes[i] = binaryString.charCodeAt(i);
        }
        
        const blob = new Blob([bytes.buffer], { type: mimeType });
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        
        audio.onplaying = () => {
            setVisualizerState("speaking");
        };
        
        audio.onended = () => {
            setVisualizerState("idle");
            URL.revokeObjectURL(url);
        };
        
        audio.play();
    } catch (e) {
        console.error("Error playing audio buffer:", e);
    }
}

// ----------------- Load Dashboard Widgets -----------------

async function loadDashboardData() {
    try {
        // 1. Calendar
        const calRes = await fetch(`${API_URL}/api/status`); // Status query check
        
        // Load initial chat history
        const chatRes = await fetch(`${API_URL}/api/chat/history`);
        const history = await chatRes.json();
        history.forEach(msg => {
            appendMessage(msg.role, msg.content);
        });
        
        // Poll status updates dynamically
        setInterval(async () => {
            // Fetch task, reminder states for widgets
            const rRes = await fetch(`${API_URL}/api/reminders`);
            const rems = await rRes.json();
            const widget = document.getElementById("reminder-widget-body");
            if (rems.length === 0) {
                widget.innerHTML = `<p class="loading-text">No pending reminders.</p>`;
            } else {
                widget.innerHTML = rems.map(r => `
                    <div class="reminder-item">
                        <span>${r.message}</span>
                        <span class="reminder-time">${formatShortDate(r.run_time)}</span>
                    </div>
                `).join('');
            }
        }, 15000);
        
    } catch (e) {
        console.error("Error loading dashboard metrics:", e);
    }
}

function formatShortDate(isoStr) {
    try {
        const date = new Date(isoStr);
        return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) + ` (${date.getMonth()+1}/${date.getDate()})`;
    } catch (e) {
        return isoStr;
    }
}

// ----------------- Tasks & Reminders API handlers -----------------

async function loadTasksAndReminders() {
    const listContainer = document.getElementById("task-list-container");
    const remContainer = document.getElementById("reminder-list-container");
    
    listContainer.innerHTML = "<p class='loading-text'>Loading tasks...</p>";
    remContainer.innerHTML = "<p class='loading-text'>Loading reminders...</p>";
    
    try {
        // Fetch Tasks
        const tRes = await fetch(`${API_URL}/api/tasks`);
        const tasks = await tRes.json();
        
        if (tasks.length === 0) {
            listContainer.innerHTML = "<p class='loading-text'>No tasks left! Great job.</p>";
        } else {
            listContainer.innerHTML = tasks.map(t => `
                <div class="list-item">
                    <div class="item-left">
                        <span class="item-title" style="${t.status === 'Completed' ? 'text-decoration: line-through; opacity: 0.6;' : ''}">${t.title}</span>
                        <div class="item-meta">
                            <span class="priority-tag tag-${t.priority.toLowerCase()}">${t.priority}</span>
                            <span>${t.category}</span>
                            ${t.deadline ? `<span><i class="fa-regular fa-clock"></i> ${t.deadline}</span>` : ''}
                        </div>
                    </div>
                    <div class="item-actions">
                        ${t.status === 'Pending' ? `
                            <button class="btn btn-sm btn-success btn-circle" onclick="updateTask(${t.id}, 'Completed')" title="Complete Task"><i class="fa-solid fa-check"></i></button>
                        ` : ''}
                        <button class="btn btn-sm btn-secondary btn-circle" onclick="deleteTask(${t.id})" title="Delete Task"><i class="fa-solid fa-trash"></i></button>
                    </div>
                </div>
            `).join('');
        }
        
        // Fetch Reminders
        const rRes = await fetch(`${API_URL}/api/reminders`);
        const reminders = await rRes.json();
        
        if (reminders.length === 0) {
            remContainer.innerHTML = "<p class='loading-text'>No reminders scheduled.</p>";
        } else {
            remContainer.innerHTML = reminders.map(r => `
                <div class="list-item">
                    <div class="item-left">
                        <span class="item-title">${r.message}</span>
                        <div class="item-meta">
                            <span class="reminder-time">${formatShortDate(r.run_time)}</span>
                            ${r.interval ? `<span><i class="fa-solid fa-arrows-spin"></i> ${r.interval}</span>` : ''}
                        </div>
                    </div>
                    <div class="item-actions">
                        <button class="btn btn-sm btn-secondary btn-circle" onclick="deleteReminder(${r.id})" title="Cancel Reminder"><i class="fa-solid fa-xmark"></i></button>
                    </div>
                </div>
            `).join('');
        }
    } catch (e) {
        console.error("Failed to load tasks:", e);
    }
}

async function updateTask(id, status) {
    await fetch(`${API_URL}/api/tasks/${id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status })
    });
    loadTasksAndReminders();
}

async function deleteTask(id) {
    await fetch(`${API_URL}/api/tasks/${id}`, { method: "DELETE" });
    loadTasksAndReminders();
}

async function deleteReminder(id) {
    await fetch(`${API_URL}/api/reminders/${id}`, { method: "DELETE" });
    loadTasksAndReminders();
}

// Modal actions
function openAddTaskModal() { document.getElementById("task-modal").classList.remove("hidden"); }
function closeTaskModal() { document.getElementById("task-modal").classList.add("hidden"); }

async function submitTask() {
    const title = document.getElementById("task-title-input").value.trim();
    const description = document.getElementById("task-desc-input").value.trim();
    const priority = document.getElementById("task-priority-input").value;
    const category = document.getElementById("task-cat-input").value.trim();
    const deadline = document.getElementById("task-dl-input").value;
    
    if (!title) return;
    
    const res = await fetch(`${API_URL}/api/tasks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, description, priority, category, deadline })
    });
    
    if (res.ok) {
        closeTaskModal();
        loadTasksAndReminders();
        // Clear inputs
        document.getElementById("task-title-input").value = "";
        document.getElementById("task-desc-input").value = "";
    }
}

function openAddReminderModal() { document.getElementById("reminder-modal").classList.remove("hidden"); }
function closeReminderModal() { document.getElementById("reminder-modal").classList.add("hidden"); }

async function submitReminder() {
    const message = document.getElementById("rem-msg-input").value.trim();
    const run_time = document.getElementById("rem-time-input").value;
    const interval = document.getElementById("rem-interval-input").value;
    
    if (!message || !run_time) return;
    
    const res = await fetch(`${API_URL}/api/reminders`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, run_time, interval })
    });
    
    if (res.ok) {
        closeReminderModal();
        loadTasksAndReminders();
        // Clear inputs
        document.getElementById("rem-msg-input").value = "";
        document.getElementById("rem-time-input").value = "";
    }
}

// ----------------- Memory Bank API handlers -----------------

async function loadMemoryBank() {
    const grid = document.getElementById("memory-grid-container");
    grid.innerHTML = "<p class='loading-text'>Loading memories...</p>";
    
    try {
        const res = await fetch(`${API_URL}/api/memory`);
        const memories = await res.json();
        
        if (memories.length === 0) {
            grid.innerHTML = "<p class='loading-text'>Billae's memory is empty. Tell me facts like 'my girlfriend is Anjali'.</p>";
        } else {
            grid.innerHTML = memories.map(m => `
                <div class="memory-card glass-card">
                    <div class="memory-info">
                        <h4>${m.entity_key}</h4>
                        <p>${m.entity_value}</p>
                    </div>
                    <button class="btn btn-sm btn-secondary btn-circle" onclick="deleteMemory('${m.entity_key}')" title="Forget fact"><i class="fa-solid fa-trash"></i></button>
                </div>
            `).join('');
        }
    } catch (e) {
        console.error("Failed to load memory grid:", e);
    }
}

async function saveMemory(key, value) {
    const res = await fetch(`${API_URL}/api/memory`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key, value })
    });
    
    if (res.ok) {
        document.getElementById("mem-key-input").value = "";
        document.getElementById("mem-val-input").value = "";
        loadMemoryBank();
    }
}

async function deleteMemory(key) {
    await fetch(`${API_URL}/api/memory/${key}`, { method: "DELETE" });
    loadMemoryBank();
}

// ----------------- Settings Panel handlers -----------------

function updateLLMSettingsUI() {
    const provider = document.getElementById("setting-llm-provider").value;
    const baseInput = document.getElementById("setting-openai-base");
    const modelInput = document.getElementById("setting-llm-model");
    const keyInput = document.getElementById("setting-openai-key");
    
    if (provider === "openai") {
        baseInput.disabled = false;
        baseInput.placeholder = "https://api.openai.com/v1";
        baseInput.value = settingsData.openai_api_base || "https://api.openai.com/v1";
        
        modelInput.placeholder = "gpt-4o-mini";
        modelInput.value = settingsData.llm_model || "gpt-4o-mini";
        
        keyInput.disabled = false;
        keyInput.placeholder = "Enter OpenAI API Key";
        keyInput.value = settingsData.openai_api_key || "";
    } else if (provider === "ollama") {
        baseInput.disabled = false;
        baseInput.placeholder = "http://localhost:11434";
        baseInput.value = settingsData.ollama_api_base || "http://localhost:11434";
        
        modelInput.placeholder = "llama3";
        modelInput.value = settingsData.llm_model || "llama3";
        
        keyInput.disabled = true;
        keyInput.placeholder = "Not required for local Ollama";
        keyInput.value = "";
    } else if (provider === "gemini") {
        baseInput.disabled = false;
        baseInput.placeholder = "https://generativelanguage.googleapis.com/v1beta";
        baseInput.value = settingsData.gemini_api_base || "https://generativelanguage.googleapis.com/v1beta";
        
        modelInput.placeholder = "gemini-1.5-flash";
        modelInput.value = settingsData.llm_model || "gemini-1.5-flash";
        
        keyInput.disabled = false;
        keyInput.placeholder = "Enter Gemini API Key";
        keyInput.value = settingsData.gemini_api_key || "";
    }
}

async function loadSettings() {
    try {
        const res = await fetch(`${API_URL}/api/settings`);
        settingsData = await res.json();
        
        // Set forms values
        document.getElementById("setting-llm-provider").value = settingsData.llm_provider || "openai";
        
        updateLLMSettingsUI();
        
        document.getElementById("setting-tts-provider").value = settingsData.tts_provider || "sapi5";
        document.getElementById("setting-elevenlabs-key").value = settingsData.elevenlabs_api_key || "";
        document.getElementById("setting-stt-provider").value = settingsData.stt_provider || "google";
        
        document.getElementById("setting-whatsapp-enabled").checked = settingsData.whatsapp_enabled === "true";
        
        // Show QR if whatsapp is checked but not authenticated
        toggleWhatsAppQRDisplay(settingsData.whatsapp_enabled === "true");
        
    } catch (e) {
        console.error("Failed to load settings:", e);
    }
}

async function saveLLMSettings() {
    const provider = document.getElementById("setting-llm-provider").value;
    const base = document.getElementById("setting-openai-base").value;
    const model = document.getElementById("setting-llm-model").value;
    const key = document.getElementById("setting-openai-key").value;
    
    await updateSingleSetting("llm_provider", provider);
    await updateSingleSetting("llm_model", model);
    
    if (provider === "openai") {
        await updateSingleSetting("openai_api_base", base);
        if (key && key !== "********") {
            await updateSingleSetting("openai_api_key", key, true);
            settingsData.openai_api_key = key;
        }
        settingsData.openai_api_base = base;
    } else if (provider === "ollama") {
        await updateSingleSetting("ollama_api_base", base);
        settingsData.ollama_api_base = base;
    } else if (provider === "gemini") {
        await updateSingleSetting("gemini_api_base", base);
        if (key && key !== "********") {
            await updateSingleSetting("gemini_api_key", key, true);
            settingsData.gemini_api_key = key;
        }
        settingsData.gemini_api_base = base;
    }
    
    settingsData.llm_provider = provider;
    settingsData.llm_model = model;
    
    alert("LLM Configurations Saved Successfully.");
}

async function testLLMConnection() {
    const provider = document.getElementById("setting-llm-provider").value;
    const base = document.getElementById("setting-openai-base").value;
    const model = document.getElementById("setting-llm-model").value;
    const key = document.getElementById("setting-openai-key").value;
    
    const resultDiv = document.getElementById("test-connection-result");
    resultDiv.style.display = "block";
    resultDiv.style.color = "var(--text-muted)";
    resultDiv.innerText = "Testing connection...";
    
    try {
        const res = await fetch(`${API_URL}/api/settings/test`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                provider: provider,
                base_url: base,
                model: model,
                api_key: key
            })
        });
        
        if (res.ok) {
            const data = await res.json();
            if (data.status === "success") {
                resultDiv.style.color = "#22c55e"; // Success green
                resultDiv.innerText = `${data.message} Response preview: "${data.response}"`;
            } else {
                resultDiv.style.color = "#ef4444"; // Error red
                resultDiv.innerText = `Connection Failed: ${data.message}`;
            }
        } else {
            resultDiv.style.color = "#ef4444";
            resultDiv.innerText = `HTTP Error ${res.status}: ${res.statusText}`;
        }
    } catch (e) {
        resultDiv.style.color = "#ef4444";
        resultDiv.innerText = `Network Error: ${e.message}`;
    }
}

async function saveVoiceSettings() {
    const tts = document.getElementById("setting-tts-provider").value;
    const elKey = document.getElementById("setting-elevenlabs-key").value;
    const stt = document.getElementById("setting-stt-provider").value;
    
    await updateSingleSetting("tts_provider", tts);
    await updateSingleSetting("stt_provider", stt);
    if (elKey && elKey !== "********") {
        await updateSingleSetting("elevenlabs_api_key", elKey, true);
    }
    
    alert("Voice Configurations Saved Successfully.");
}

async function saveWhatsAppSettings() {
    const enabled = document.getElementById("setting-whatsapp-enabled").checked ? "true" : "false";
    await updateSingleSetting("whatsapp_enabled", enabled);
    toggleWhatsAppQRDisplay(enabled === "true");
    alert("WhatsApp settings updated.");
}

async function updateSingleSetting(key, value, encrypt = false) {
    return fetch(`${API_URL}/api/settings`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key, value, encrypt })
    });
}

function toggleWhatsAppQRDisplay(enabled) {
    const container = document.getElementById("whatsapp-qr-container");
    if (enabled) {
        container.classList.remove("hidden");
    } else {
        container.classList.add("hidden");
    }
}

function displayWhatsAppQR(qrPath) {
    const qrImg = document.getElementById("whatsapp-qr-img");
    qrImg.src = `${qrPath}?t=${new Date().getTime()}`; // bust cache
    document.getElementById("whatsapp-qr-container").classList.remove("hidden");
}

function refreshWhatsAppQR() {
    showLog("Requesting WhatsApp QR refresh...");
    // WhatsApp automatically saves screenshot to assets path. Just reload image.
    displayWhatsAppQR("/assets/whatsapp_qr.png");
}

// Google Calendar Actions
async function startGoogleCalendarAuth() {
    // We fetch Google Calendar URL or start auth
    // First we check if calendar auth is requested
    const box = document.getElementById("cal-code-entry");
    box.classList.remove("hidden");
    // Show user instructions link
    document.getElementById("cal-auth-url").href = "https://console.cloud.google.com"; // default
}

async function submitGoogleCalendarCode() {
    const code = document.getElementById("cal-auth-code").value.trim();
    if (!code) return;
    
    // We can POST key to settings or hit custom OAuth check
    await updateSingleSetting("google_calendar_auth_code", code, true);
    alert("Google Calendar authentication code submitted. Billae will sync shortly.");
}

// ----------------- Logs Terminal streaming -----------------

function appendTerminalLog(logText) {
    const term = document.getElementById("log-terminal");
    const line = document.createElement("div");
    
    // Colorize logs based on type
    if (logText.includes("ERROR")) {
        line.style.color = "#ef4444";
    } else if (logText.includes("WARNING")) {
        line.style.color = "#f59e0b";
    } else if (logText.includes("dispatched") || logText.includes("woke up")) {
        line.style.color = "#38bdf8"; // Neon accent
    }
    
    line.innerText = logText;
    term.appendChild(line);
    
    // Auto-scroll terminal
    term.scrollTop = term.scrollHeight;
}

function clearTerminalLogs() {
    document.getElementById("log-terminal").innerHTML = "";
}

function showLog(text) {
    appendTerminalLog(`${new Date().toLocaleTimeString()} - INFO - [UI Client] ${text}`);
}

// ----------------- Additional Widgets widgets -----------------

function displayCalendarView(summaryText) {
    const widget = document.getElementById("calendar-widget-body");
    // format as bullet lists
    const lines = summaryText.split("\n");
    widget.innerHTML = lines.map(line => {
        if (line.startsWith("- ")) {
            const timeAndTitle = line.replace("- ", "").split(": ");
            const time = timeAndTitle[0];
            const title = timeAndTitle.slice(1).join(": ");
            return `
                <div class="calendar-item">
                    <span>${title}</span>
                    <span class="calendar-time">${time}</span>
                </div>
            `;
        } else {
            return `<div style="font-size: 13px; color: var(--text-muted);">${line}</div>`;
        }
    }).join("");
}

function displaySearchResults(resultsMarkdown) {
    // Append Google Search snippet to chat window directly as custom card
    const container = document.getElementById("chat-messages");
    const msgDiv = document.createElement("div");
    msgDiv.className = "message assistant";
    
    const avatar = document.createElement("div");
    avatar.className = "msg-avatar";
    avatar.innerText = "B";
    
    const bubble = document.createElement("div");
    bubble.className = "msg-bubble search-results-bubble";
    bubble.innerHTML = formatMarkdown(resultsMarkdown);
    
    msgDiv.appendChild(avatar);
    msgDiv.appendChild(bubble);
    container.appendChild(msgDiv);
    container.scrollTop = container.scrollHeight;
}

function triggerReminderAlert(message) {
    // Play sound and trigger alarm banner
    playActivationChime();
    
    // Create floating warning badge
    const alertDiv = document.createElement("div");
    alertDiv.style.cssText = `
        position: fixed;
        top: 20px;
        right: 20px;
        background: rgba(255, 0, 127, 0.95);
        backdrop-filter: blur(10px);
        border: 1px solid rgba(255, 255, 255, 0.2);
        box-shadow: 0 0 20px rgba(255, 0, 127, 0.4);
        padding: 20px;
        border-radius: 12px;
        z-index: 1000;
        max-width: 320px;
        animation: slideIn 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        color: #fff;
    `;
    alertDiv.innerHTML = `
        <div style="font-weight: 700; margin-bottom: 6px; display: flex; align-items: center; gap: 8px;">
            <i class="fa-solid fa-bell animate-bounce"></i> ALARM ALERT
        </div>
        <div style="font-size: 14px;">${message}</div>
        <button style="margin-top: 12px; background: #fff; color: #000; border: none; padding: 6px 12px; border-radius: 4px; font-weight: 600; cursor: pointer;" onclick="this.parentElement.remove()">Dismiss</button>
    `;
    
    // CSS Keyframe Injection for notification slide in
    if (!document.getElementById("alert-slide-keyframes")) {
        const style = document.createElement("style");
        style.id = "alert-slide-keyframes";
        style.innerHTML = `@keyframes slideIn { from { transform: translateX(100%); opacity: 0; } to { transform: translateX(0); opacity: 1; } }`;
        document.head.appendChild(style);
    }
    
    document.body.appendChild(alertDiv);
    
    // Auto remove after 20 seconds
    setTimeout(() => {
        if (alertDiv.parentElement) alertDiv.remove();
    }, 20000);
}
