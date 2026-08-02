const chat = document.getElementById("chat");
const form = document.getElementById("input-form");
const input = document.getElementById("input");

function scrollToBottom() {
  chat.scrollTop = chat.scrollHeight;
}

function addUserBubble(text) {
  const div = document.createElement("div");
  div.className = "msg-user";
  div.textContent = text;
  chat.appendChild(div);
  scrollToBottom();
  return div;
}

function addResponse(text, cls, label) {
  const div = document.createElement("div");
  div.className = `msg-response ${cls}`;
  if (label) {
    const l = document.createElement("span");
    l.className = "label";
    l.textContent = label;
    div.appendChild(l);
  }
  const body = document.createElement("span");
  body.textContent = text;
  div.appendChild(body);
  chat.appendChild(div);
  scrollToBottom();
  return div;
}

function addPending() {
  const div = document.createElement("div");
  div.className = "msg-response pending";
  const spinner = document.createElement("span");
  spinner.className = "spinner";
  const label = document.createElement("span");
  label.id = "pending-label";
  label.textContent = "En cours...";
  div.appendChild(spinner);
  div.appendChild(label);
  chat.appendChild(div);
  scrollToBottom();
  return div;
}

function addSources(container, sources) {
  if (!sources || sources.length === 0) return;
  const box = document.createElement("div");
  box.className = "sources";
  sources.forEach((s) => {
    const line = document.createElement("div");
    const score = typeof s.score === "number" ? s.score.toFixed(2) : "?";
    line.innerHTML = `source : ${s.title} (score=${score}) — <a href="${s.url}" target="_blank">${s.url}</a>`;
    box.appendChild(line);
  });
  container.appendChild(box);
  scrollToBottom();
}

async function handleSubmit(text) {
  addUserBubble(text);
  const pending = addPending();

  try {
    const result = await window.pywebview.api.handle_input(text);
    pending.remove();

    if (result.kind === "shell") {
      addResponse(result.text || "(aucune sortie)", "shell");
    } else if (result.kind === "answer") {
      const node = addResponse(result.text, "answer");
      addSources(node, result.sources);
    } else if (result.kind === "suggestion") {
      const node = addResponse("Commande proposée :", "response");
      const code = document.createElement("div");
      code.className = "suggestion-cmd";
      code.textContent = result.text;
      node.appendChild(code);
      // Pré-remplit la barre de saisie pour validation/édition avant exécution
      input.value = result.text;
    } else if (result.kind === "error") {
      addResponse(result.text, "error", "Erreur");
    }
  } catch (err) {
    pending.remove();
    addResponse(String(err), "error", "Erreur");
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = input.value;
  if (!text.trim()) return;
  input.value = "";
  handleSubmit(text);
});

window.addEventListener("pywebviewready", () => {
  input.disabled = false;
  input.focus();
  loadModels();
});

// ---------------------------------------------------------------------------
// Sélecteur de modèle custom (topbar)
// ---------------------------------------------------------------------------

const modelBtn = document.getElementById("model-selector-btn");
const modelLabel = document.getElementById("model-selector-label");
const modelDropdown = document.getElementById("model-dropdown");

let modelsCache = [];

function renderModels() {
  modelDropdown.innerHTML = "";

  modelsCache.forEach((m) => {
    const item = document.createElement("div");
    item.className = `model-item ${m.downloaded ? "downloaded" : "locked"} ${m.active ? "active" : ""}`;

    const row = document.createElement("div");
    row.className = "row";

    const nameSpan = document.createElement("span");
    nameSpan.className = "model-name";
    nameSpan.textContent = m.name;
    row.appendChild(nameSpan);

    if (m.downloaded) {
      const sizeSpan = document.createElement("span");
      sizeSpan.className = "model-size";
      sizeSpan.textContent = m.active ? "actif" : m.size_label;
      row.appendChild(sizeSpan);
      item.addEventListener("click", () => selectModel(m.name));
    } else {
      const sizeSpan = document.createElement("span");
      sizeSpan.className = "model-size";
      sizeSpan.textContent = m.size_label;
      row.appendChild(sizeSpan);

      const btn = document.createElement("button");
      btn.className = "download-btn";
      btn.type = "button";
      btn.textContent = "Télécharger";
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        startDownload(m.name);
      });
      row.appendChild(btn);
    }

    item.appendChild(row);

    const track = document.createElement("div");
    track.className = "progress-track hidden";
    track.id = `progress-track-${m.name}`;
    const fill = document.createElement("div");
    fill.className = "progress-fill";
    fill.id = `progress-fill-${m.name}`;
    track.appendChild(fill);
    item.appendChild(track);

    modelDropdown.appendChild(item);
  });
}

async function loadModels() {
  try {
    modelsCache = await window.pywebview.api.list_models();
  } catch (err) {
    return;
  }
  const active = modelsCache.find((m) => m.active);
  modelLabel.textContent = active ? active.name : "Modèle";
  renderModels();
}

async function selectModel(name) {
  const result = await window.pywebview.api.select_model(name);
  if (result.ok) {
    modelsCache.forEach((m) => (m.active = m.name === name));
    modelLabel.textContent = name;
    renderModels();
    modelDropdown.classList.add("hidden");
  }
}

async function startDownload(name) {
  const track = document.getElementById(`progress-track-${name}`);
  if (track) track.classList.remove("hidden");
  await window.pywebview.api.download_model(name);
}

modelBtn.addEventListener("click", () => {
  modelDropdown.classList.toggle("hidden");
});

document.addEventListener("click", (e) => {
  if (!document.getElementById("model-selector").contains(e.target)) {
    modelDropdown.classList.add("hidden");
  }
});

// --- Fonctions appelées depuis Python (evaluate_js) pendant un téléchargement ---

window.updateDownloadProgress = (name, pct) => {
  const track = document.getElementById(`progress-track-${name}`);
  const fill = document.getElementById(`progress-fill-${name}`);
  if (!track || !fill) return;
  track.classList.remove("hidden");
  fill.style.width = `${pct}%`;
};

window.modelDownloadComplete = () => {
  loadModels();
};

window.modelDownloadError = (name, message) => {
  addResponse(`Échec du téléchargement du modèle ${name} : ${message}`, "error", "Erreur");
  loadModels();
};

window.setPendingLabel = (text) => {
  const label = document.getElementById("pending-label");
  if (label) label.textContent = text;
};
