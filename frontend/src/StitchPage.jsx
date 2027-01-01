
import { useEffect, useRef } from "react";

import dashboard from "./designs/dashboard.html?raw";
import aiChat from "./designs/ai_chat.html?raw";
import documents from "./designs/documents.html?raw";
import history from "./designs/chat_history.html?raw";
import settings from "./designs/settings.html?raw";

const API_BASE = "http://127.0.0.1:8000";
const CURRENT_CHAT_KEY = "aka-current-conversation";
const THEME_KEY = "aka-theme";

const designs = {
  dashboard,
  chat: aiChat,
  documents,
  history,
  settings,
};

const routeMap = {
  "../dashboard/Dashboard.html": "/",
  "../ai-chat/AIChat.html": "/chat",
  "../documents/Documents.html": "/documents",
  "../chat-history/ChatHistory.html": "/history",
  "../settings/Settings.html": "/settings",
};

function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

function formatSize(bytes = 0) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatDate(timestamp) {
  if (!timestamp) return "—";

  const date = Number(timestamp) < 100000000000
    ? new Date(Number(timestamp) * 1000)
    : new Date(timestamp);

  if (Number.isNaN(date.getTime())) return "—";

  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function getDocumentIcon(filename = "") {
  return filename.toLowerCase().endsWith(".pdf")
    ? "picture_as_pdf"
    : "description";
}

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...(options.body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      ...options.headers,
    },
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      data.detail || data.message || `Request failed (${response.status})`
    );
  }

  return data;
}

function getCurrentConversationId() {
  try {
    return localStorage.getItem(CURRENT_CHAT_KEY);
  } catch {
    return null;
  }
}

function setCurrentConversationId(id) {
  try {
    if (id) {
      localStorage.setItem(CURRENT_CHAT_KEY, String(id));
    } else {
      localStorage.removeItem(CURRENT_CHAT_KEY);
    }
  } catch {}
}

export default function StitchPage({ page }) {
  const host = useRef(null);

  useEffect(() => {
    const source = designs[page] || dashboard;

    const body =
      source.match(/<body[^>]*>([\s\S]*?)<\/body>/i)?.[1] || source;

    const html = body.replace(
      /href=["']([^"']+)["']/g,
      (all, href) => {
        const clean = href.replace(/\\/g, "/");

        const target =
          routeMap[clean] ||
          (clean.includes("dashboard") ? "/" :
          clean.includes("ai-chat") || clean.includes("ai_chat") ? "/chat" :
          clean.includes("documents") ? "/documents" :
          clean.includes("chat-history") || clean.includes("chat_history") ? "/history" :
          clean.includes("settings") ? "/settings" : href);

        return `href="${target}"`;
      }
    );

    if (!host.current) return;

    host.current.innerHTML = html;

    // Restore theme on every page.
    const savedTheme = (() => {
      try {
        return localStorage.getItem(THEME_KEY) || "system";
      } catch {
        return "system";
      }
    })();

    window.applyTheme(savedTheme);

    if (page === "documents") {
      initializeDocumentsPage(host.current);
    }

    if (page === "chat") {
      initializeChatPage(host.current);
    }

    if (page === "history") {
      initializeHistoryPage(host.current);
    }

    if (page === "dashboard") {
      initializeDashboardPage(host.current);
    }

    if (page === "settings") {
      initializeSettingsPage(host.current);
    }

    initializeSidebar(host.current);

    return () => {
      if (host.current) {
        host.current.replaceChildren();
      }
    };
  }, [page]);

  return <div ref={host} className="stitch-root min-h-screen" />;
}

// ==========================================
// SIDEBAR AND NAVIGATION
// ==========================================

function initializeSidebar(root) {
  const links = root.querySelectorAll("#app-sidebar a");

  links.forEach(link => {
    const href = link.getAttribute("href");

    if (href === "/chat" && link.textContent.toLowerCase().includes("new chat")) {
      link.addEventListener("click", () => {
        setCurrentConversationId(null);
      });
    }
  });

  // Sidebar recent chats.
  const sidebar = root.querySelector("#app-sidebar");
  if (!sidebar) return;

  loadSidebarChats(sidebar);
}

async function loadSidebarChats(sidebar) {
  try {
    const data = await apiRequest("/conversations/");
    const conversations = data.conversations || [];

    const recentHeading = Array.from(
      sidebar.querySelectorAll("span")
    ).find(el => el.textContent.trim().toLowerCase() === "recent chats");

    if (!recentHeading) return;

    const container = recentHeading.parentElement;
    if (!container) return;

    container.querySelectorAll("[data-dynamic-chat]").forEach(el => el.remove());

    conversations.slice(0, 5).forEach(chat => {
      const link = document.createElement("a");
      link.href = "/chat";
      link.dataset.dynamicChat = "true";
      link.className =
        "flex items-center gap-gutter-sm px-gutter-sm py-1.5 rounded-DEFAULT text-light-on-surface-variant dark:text-dark-on-surface-variant hover:bg-light-surface-container dark:hover:bg-dark-surface-container";

      link.innerHTML = `
        <span class="material-symbols-outlined text-[16px] shrink-0">forum</span>
        <span class="font-body text-body-sm truncate">${escapeHTML(chat.title || "Untitled conversation")}</span>
      `;

      link.addEventListener("click", () => {
        setCurrentConversationId(chat.id);
      });

      container.appendChild(link);
    });
  } catch (error) {
    console.error("Sidebar conversations:", error);
  }
}

// ==========================================
// DOCUMENTS PAGE API INTEGRATION
// ==========================================

function initializeDocumentsPage(root) {
  const uploadInput = root.querySelector('input[type="file"]');

  const uploadSection = root.querySelector(
    'section[aria-label="Upload PDF documents"]'
  );

  const populated = root.querySelector("#documents-populated");
  const empty = root.querySelector("#documents-empty");

  const desktopBody = populated?.querySelector("tbody");
  const mobileCards = populated?.children[1];

  const searchInput = root.querySelector(
    '[aria-label="Search documents by filename"]'
  );

  const filterSelect = root.querySelector(
    '[aria-label="Filter by processing status"]'
  );

  const sortSelect = root.querySelector(
    '[aria-label="Sort documents"]'
  );

  const deleteModal = root.querySelector("#delete-doc-modal");
  const detailsModal = root.querySelector("#details-modal");

  if (
    !uploadInput ||
    !uploadSection ||
    !populated ||
    !empty ||
    !desktopBody ||
    !mobileCards
  ) {
    console.error("Documents page elements could not be found.");
    return;
  }

  let allDocuments = [];
  let selectedDocument = null;

  root.querySelector(
    'section[aria-label="Active upload queue"]'
  )?.remove();

  root.querySelector("#btn-empty-toggle")?.remove();

  uploadInput.accept = ".pdf,.txt";
  uploadInput.multiple = true;

  const uploadParagraphs = uploadSection.querySelectorAll("p");

  if (uploadParagraphs[0]) {
    uploadParagraphs[0].textContent =
      "Drag and drop your PDF or TXT files here, or browse files.";
  }

  if (uploadParagraphs[1]) {
    uploadParagraphs[1].textContent =
      "Accepted formats: PDF and TXT • Single or multiple files";
  }

  const message = document.createElement("p");
  message.className = "text-sm font-medium text-center hidden";
  uploadSection.appendChild(message);

  function showMessage(text, isError = false) {
    message.textContent = text;
    message.className = isError
      ? "text-sm font-medium text-center text-light-error dark:text-dark-error"
      : "text-sm font-medium text-center text-light-success dark:text-dark-success";
  }

  async function fetchDocuments() {
    try {
      const data = await apiRequest("/documents/");
      allDocuments = data.documents || [];
      renderDocuments();
    } catch (error) {
      console.error(error);
      showMessage(
        "Unable to load documents. Check whether the backend is running.",
        true
      );
    }
  }

  function renderDocuments() {
    const searchTerm = (searchInput?.value || "").toLowerCase();
    const selectedStatus = filterSelect?.value || "all";
    const sortBy = sortSelect?.value || "date";

    let filtered = allDocuments.filter(doc => {
      const matchesName = (doc.filename || "")
        .toLowerCase()
        .includes(searchTerm);

      const matchesStatus =
        selectedStatus === "all" ||
        (doc.status || "").toLowerCase() === selectedStatus;

      return matchesName && matchesStatus;
    });

    if (sortBy === "name") {
      filtered.sort((a, b) =>
        a.filename.localeCompare(b.filename)
      );
    } else if (sortBy === "size") {
      filtered.sort((a, b) => b.file_size - a.file_size);
    } else {
      filtered.sort((a, b) => b.uploaded_at - a.uploaded_at);
    }

    if (allDocuments.length === 0) {
      populated.classList.add("hidden");
      empty.classList.remove("hidden");
      return;
    }

    populated.classList.remove("hidden");
    empty.classList.add("hidden");

    if (filtered.length === 0) {
      desktopBody.replaceChildren();
      mobileCards.replaceChildren();

      const row = document.createElement("tr");
      const cell = document.createElement("td");

      cell.colSpan = 7;
      cell.className = "p-8 text-center text-sm";
      cell.textContent = "No matching documents found.";

      row.appendChild(cell);
      desktopBody.appendChild(row);

      const noResults = document.createElement("p");
      noResults.className = "p-6 text-center text-sm";
      noResults.textContent = "No matching documents found.";

      mobileCards.appendChild(noResults);
      return;
    }

    desktopBody.innerHTML = filtered.map(doc => {
      const filename = escapeHTML(doc.filename);
      const id = escapeHTML(doc.document_id);
      const icon = getDocumentIcon(doc.filename);

      return `
        <tr class="hover:bg-light-surface-container-low/40 dark:hover:bg-dark-surface-container/40 transition-colors">
          <td class="py-gutter-sm px-gutter-md">
            <div class="flex items-center gap-gutter-sm">
              <span class="material-symbols-outlined text-[20px] text-light-primary dark:text-dark-primary">${icon}</span>
              <span class="font-body text-title-sm text-light-on-surface dark:text-dark-on-surface">${filename}</span>
            </div>
          </td>
          <td class="py-gutter-sm px-gutter-md font-body text-body-sm">${formatSize(doc.file_size)}</td>
          <td class="py-gutter-sm px-gutter-md font-body text-body-sm">${doc.total_pages ?? 0}</td>
          <td class="py-gutter-sm px-gutter-md font-body text-body-sm">${formatDate(doc.uploaded_at)}</td>
          <td class="py-gutter-sm px-gutter-md">
            <span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-light-success-container dark:bg-dark-success-container text-light-on-success-container dark:text-dark-on-success-container">
              <span class="w-1.5 h-1.5 rounded-full bg-light-success"></span>
              <span class="font-body text-label-sm">Ready</span>
            </span>
          </td>
          <td class="py-gutter-sm px-gutter-md font-body text-body-sm">${formatDate(doc.uploaded_at)}</td>
          <td class="py-gutter-sm px-gutter-md text-right">
            <div class="inline-flex items-center justify-end gap-1">
              <a href="/chat" title="Start chat" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT text-light-primary dark:text-dark-primary hover:bg-light-surface-container-low">
                <span class="material-symbols-outlined text-[18px]">chat_bubble</span>
              </a>
              <button type="button" data-details="${id}" title="View details" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT">
                <span class="material-symbols-outlined text-[18px]">info</span>
              </button>
              <button type="button" data-delete="${id}" title="Delete document" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT text-light-error dark:text-dark-error">
                <span class="material-symbols-outlined text-[18px]">delete</span>
              </button>
            </div>
          </td>
        </tr>
      `;
    }).join("");

    mobileCards.innerHTML = filtered.map(doc => {
      const id = escapeHTML(doc.document_id);
      const filename = escapeHTML(doc.filename);
      const icon = getDocumentIcon(doc.filename);

      return `
        <article class="bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant rounded-md p-gutter-md flex flex-col gap-gutter-sm">
          <div class="flex items-start justify-between gap-gutter-sm">
            <div class="flex items-center gap-gutter-sm min-w-0">
              <span class="material-symbols-outlined text-[20px] shrink-0">${icon}</span>
              <h3 class="font-body text-title-sm truncate">${filename}</h3>
            </div>
            <span class="px-2 py-0.5 rounded-full bg-light-success-container dark:bg-dark-success-container text-light-on-success-container dark:text-dark-on-success-container font-body text-label-sm">Ready</span>
          </div>
          <p class="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            ${formatSize(doc.file_size)} • ${doc.total_pages ?? 0} pages • ${formatDate(doc.uploaded_at)}
          </p>
          <div class="flex items-center justify-end gap-gutter-sm pt-gutter-xs border-t border-light-outline-variant/60">
            <a href="/chat" class="font-body text-label-md text-light-primary dark:text-dark-primary">Start chat</a>
            <button type="button" data-details="${id}" class="font-body text-label-md">Details</button>
            <button type="button" data-delete="${id}" class="font-body text-label-md text-light-error dark:text-dark-error">Delete</button>
          </div>
        </article>
      `;
    }).join("");
  }

  async function uploadFiles(files) {
    if (!files.length) return;

    for (const file of files) {
      const extension = file.name.split(".").pop().toLowerCase();

      if (!["pdf", "txt"].includes(extension)) {
        showMessage(`${file.name}: Only PDF and TXT files are supported.`, true);
        continue;
      }

      try {
        showMessage(`Uploading and processing ${file.name}...`);

        const formData = new FormData();
        formData.append("file", file);

        const result = await apiRequest("/documents/upload", {
          method: "POST",
          body: formData,
        });

        showMessage(`${file.name} uploaded successfully.`);
      } catch (error) {
        console.error(error);
        showMessage(`${file.name}: ${error.message}`, true);
      }
    }

    uploadInput.value = "";
    await fetchDocuments();
  }

  uploadInput.addEventListener("change", event => {
    uploadFiles(Array.from(event.target.files));
  });

  uploadSection.addEventListener("dragover", event => {
    event.preventDefault();
    uploadSection.classList.add("border-light-primary");
  });

  uploadSection.addEventListener("dragleave", () => {
    uploadSection.classList.remove("border-light-primary");
  });

  uploadSection.addEventListener("drop", event => {
    event.preventDefault();
    uploadSection.classList.remove("border-light-primary");
    uploadFiles(Array.from(event.dataTransfer.files));
  });

  searchInput?.addEventListener("input", renderDocuments);
  filterSelect?.addEventListener("change", renderDocuments);
  sortSelect?.addEventListener("change", renderDocuments);

  populated.addEventListener("click", event => {
    const deleteButton = event.target.closest("[data-delete]");
    const detailsButton = event.target.closest("[data-details]");

    if (deleteButton) {
      const id = deleteButton.dataset.delete;
      selectedDocument = allDocuments.find(doc => doc.document_id === id);
      if (selectedDocument) deleteModal?.showModal();
    }

    if (detailsButton) {
      const id = detailsButton.dataset.details;
      const doc = allDocuments.find(item => item.document_id === id);

      if (doc && detailsModal) {
        detailsModal.querySelector("#details-modal-title").textContent =
          doc.filename;

        const values = detailsModal.querySelectorAll(".font-mono");

        if (values[0]) values[0].textContent = "500 characters / 100 overlap";
        if (values[1]) values[1].textContent = `Qdrant (${doc.total_chunks} chunks)`;
        if (values[2]) values[2].textContent = "BM25 lexical ready";

        detailsModal.showModal();
      }
    }
  });

  const deleteConfirmButton =
    deleteModal?.querySelector("footer button:last-child");

  deleteConfirmButton?.addEventListener("click", async () => {
    if (!selectedDocument) return;

    const id = selectedDocument.document_id;

    deleteConfirmButton.disabled = true;
    deleteConfirmButton.textContent = "Deleting...";

    try {
      await apiRequest(`/documents/${encodeURIComponent(id)}`, {
        method: "DELETE",
      });

      deleteModal.close();
      selectedDocument = null;

      showMessage("Document deleted successfully.");
      await fetchDocuments();
    } catch (error) {
      console.error(error);
      showMessage(error.message, true);
    } finally {
      deleteConfirmButton.disabled = false;
      deleteConfirmButton.textContent = "Delete";
    }
  });

  fetchDocuments();
}

// ==========================================
// AI CHAT PAGE
// ==========================================

function initializeChatPage(root) {
  const emptyState = root.querySelector("#chat-state-empty");
  const activeState = root.querySelector("#chat-state-active");
  const loadingState = root.querySelector("#chat-state-loading");

  const form =
    root.querySelector("main form") ||
    root.querySelector("form");

  const textarea = form?.querySelector("textarea");
  const sourcesPanel = root.querySelector("#sources-panel");

  if (!form || !textarea || !emptyState || !activeState || !loadingState) {
    console.error("AI Chat elements could not be found.");
    return;
  }

  activeState.replaceChildren();

  if (sourcesPanel) {
    sourcesPanel.replaceChildren();
    sourcesPanel.classList.add("hidden");
  }

  root.querySelector("#btn-state-active")?.remove();
  root.querySelector("#btn-state-loading")?.remove();
  root.querySelector("#btn-state-empty")?.remove();

  let isLoading = false;
  let lastQuestion = "";
  let conversationId = getCurrentConversationId();
  let showSources = true;

  function setView(view) {
    emptyState.classList.toggle("hidden", view !== "empty");
    activeState.classList.toggle("hidden", view !== "active");
    loadingState.classList.toggle("hidden", view !== "loading");
  }

  function addMessage(role, content) {
    const wrapper = document.createElement("div");

    wrapper.className = role === "user"
      ? "flex justify-end my-6"
      : "flex justify-start my-6";

    const message = document.createElement("div");

    message.className = role === "user"
      ? "max-w-[85%] rounded-2xl px-5 py-3 bg-light-primary text-white dark:bg-dark-primary"
      : "w-full max-w-full rounded-xl px-5 py-4 bg-light-surface-container-low dark:bg-dark-surface-container";

    const label = document.createElement("p");
    label.className = "text-xs font-semibold mb-2 opacity-70";
    label.textContent = role === "user" ? "You" : "AI Assistant";

    const text = document.createElement("p");
    text.className = "text-sm leading-7 whitespace-pre-wrap break-words";
    text.textContent = content;

    message.append(label, text);
    wrapper.appendChild(message);
    activeState.appendChild(wrapper);

    return wrapper;
  }

  function renderSources(sources) {
    if (!sourcesPanel) return;

    sourcesPanel.replaceChildren();

    if (!showSources || !Array.isArray(sources) || sources.length === 0) {
      sourcesPanel.classList.add("hidden");
      return;
    }

    const heading = document.createElement("h3");
    heading.className = "font-semibold text-sm mb-3";
    heading.textContent = `Retrieved Sources (${sources.length})`;
    sourcesPanel.appendChild(heading);

    sources.forEach((source, index) => {
      const card = document.createElement("div");
      card.className =
        "p-3 mb-2 rounded-lg border border-light-outline-variant dark:border-dark-outline-variant";

      const filename =
        typeof source === "string"
          ? source
          : source.file_name ||
            source.filename ||
            source.source ||
            source.metadata?.file_name ||
            source.metadata?.source ||
            `Source ${index + 1}`;

      const page =
        typeof source === "object"
          ? source.page ?? source.metadata?.page
          : null;

      const snippet =
        typeof source === "object"
          ? source.content ||
            source.page_content ||
            source.snippet ||
            ""
          : "";

      const title = document.createElement("p");
      title.className = "text-sm font-semibold break-words";
      title.textContent = filename;
      card.appendChild(title);

      if (page !== null && page !== undefined) {
        const pageText = document.createElement("p");
        pageText.className = "text-xs opacity-70 mt-1";
        pageText.textContent = `Page ${page}`;
        card.appendChild(pageText);
      }

      if (snippet) {
        const preview = document.createElement("p");
        preview.className = "text-xs opacity-70 mt-2 whitespace-pre-wrap";
        preview.textContent = String(snippet).slice(0, 350);
        card.appendChild(preview);
      }

      sourcesPanel.appendChild(card);
    });

    sourcesPanel.classList.remove("hidden");
  }

  async function loadConversation(id) {
    try {
      const data = await apiRequest(`/conversations/${encodeURIComponent(id)}`);

      conversationId = data.conversation?.id || data.id || id;
      setCurrentConversationId(conversationId);

      activeState.replaceChildren();

      const messages = data.messages || [];

      messages.forEach(message => {
        addMessage(message.role, message.content || "");

        if (message.role === "assistant" && message.sources) {
          try {
            const parsed = typeof message.sources === "string"
              ? JSON.parse(message.sources)
              : message.sources;
            renderSources(parsed);
          } catch {
            renderSources([]);
          }
        }
      });

      setView(messages.length ? "active" : "empty");
      activeState.scrollTop = activeState.scrollHeight;
    } catch (error) {
      console.error("Could not load conversation:", error);
      setCurrentConversationId(null);
      conversationId = null;
      setView("empty");
    }
  }

  async function sendMessage(question) {
    question = question.trim();

    if (!question || isLoading) return;

    isLoading = true;
    lastQuestion = question;

    textarea.value = "";
    textarea.disabled = true;

    const submitButton = form.querySelector(
      'button[type="submit"], button:not([type])'
    );

    if (submitButton) submitButton.disabled = true;

    setView("active");
    addMessage("user", question);

    const loadingMessage = document.createElement("p");
    loadingMessage.className = "text-sm opacity-70 my-4";
    loadingMessage.textContent =
      "Searching your documents and generating an answer...";

    activeState.appendChild(loadingMessage);

    try {
      const payload = { question };

      if (conversationId) {
        payload.conversation_id = conversationId;
      }

      const data = await apiRequest("/chat/", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      if (data.conversation_id) {
        conversationId = data.conversation_id;
        setCurrentConversationId(conversationId);
      }

      loadingMessage.remove();

      addMessage(
        "assistant",
        data.answer || "The AI did not return an answer."
      );

      renderSources(data.sources);
    } catch (error) {
      loadingMessage.remove();

      const errorBox = document.createElement("div");
      errorBox.className =
        "my-4 p-4 rounded-lg border border-red-400 text-sm text-red-600";
      errorBox.textContent = `Error: ${error.message}`;

      activeState.appendChild(errorBox);
      console.error("Chat API error:", error);
    } finally {
      isLoading = false;
      textarea.disabled = false;

      if (submitButton) submitButton.disabled = false;

      textarea.focus();
      activeState.scrollTop = activeState.scrollHeight;
    }
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    sendMessage(textarea.value);
  });

  textarea.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  emptyState.querySelectorAll("button").forEach(button => {
    button.addEventListener("click", () => {
      const question = button.textContent.trim();
      if (!question) return;

      textarea.value = question;
      textarea.focus();
    });
  });

  root.querySelectorAll("button").forEach(button => {
    if (button.textContent.toLowerCase().includes("regenerate")) {
      button.addEventListener("click", () => {
        if (lastQuestion) sendMessage(lastQuestion);
      });
    }
  });

  // Load previously selected conversation, if available.
  if (conversationId) {
    loadConversation(conversationId);
  } else {
    setView("empty");
  }

  // Read source preference.
  apiRequest("/settings/")
    .then(data => {
      const settings = data.settings || data;
      showSources = settings.show_sources !== false;
    })
    .catch(console.error);

  // New chat button.
  root.querySelectorAll('a[href="/chat"]').forEach(link => {
    if (link.textContent.toLowerCase().includes("new chat")) {
      link.addEventListener("click", () => {
        setCurrentConversationId(null);
      });
    }
  });
}

// ==========================================
// CHAT HISTORY PAGE
// ==========================================

function initializeHistoryPage(root) {
  const searchInputs = Array.from(root.querySelectorAll('input[type="search"]'));

  const renameModal = root.querySelector("#rename-modal");
  const deleteModal = root.querySelector("#delete-chat-modal");

  let conversations = [];
  let selectedConversation = null;

  const articles = root.querySelectorAll("main article");
  let listContainer = articles[0]?.parentElement;

  if (!listContainer) {
    const main = root.querySelector("main");
    listContainer = main?.querySelector(".flex.flex-col.gap-gutter-md");
  }

  if (!listContainer) {
    console.error("History list container not found.");
    return;
  }

  const originalCards = Array.from(listContainer.querySelectorAll("article"));

  function getSearchTerm() {
    return (searchInputs[1]?.value || searchInputs[0]?.value || "").toLowerCase();
  }

  function render() {
    const term = getSearchTerm();

    const filtered = conversations.filter(chat =>
      `${chat.title || ""} ${chat.last_message || ""}`
        .toLowerCase()
        .includes(term)
    );

    listContainer.replaceChildren();

    if (!filtered.length) {
      const empty = document.createElement("p");
      empty.className = "p-8 text-center text-sm opacity-70";
      empty.textContent = conversations.length
        ? "No matching conversations found."
        : "No conversations yet. Start a new chat to see it here.";

      listContainer.appendChild(empty);
      return;
    }

    filtered.forEach(chat => {
      const card = document.createElement("article");
      card.className =
        originalCards[0]?.className ||
        "rounded-lg border border-light-outline-variant dark:border-dark-outline-variant p-gutter-md";

      const title = escapeHTML(chat.title || "Untitled conversation");
      const date = formatDate(chat.updated_at || chat.created_at);
      const id = escapeHTML(chat.id);

      card.innerHTML = `
        <div class="flex flex-col gap-gutter-sm">
          <div class="flex items-start justify-between gap-gutter-sm">
            <div class="min-w-0">
              <h3 class="font-body text-title-sm break-words">${title}</h3>
              <p class="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
                ${date}
              </p>
            </div>
            <div class="flex items-center gap-1 shrink-0">
              <button type="button" data-rename="${id}" title="Rename conversation" class="p-2 rounded-DEFAULT hover:bg-light-surface-container dark:hover:bg-dark-surface-container">
                <span class="material-symbols-outlined text-[18px]">edit</span>
              </button>
              <button type="button" data-delete-chat="${id}" title="Delete conversation" class="p-2 rounded-DEFAULT text-light-error dark:text-dark-error hover:bg-light-surface-container dark:hover:bg-dark-surface-container">
                <span class="material-symbols-outlined text-[18px]">delete</span>
              </button>
            </div>
          </div>
          <a href="/chat" data-open-chat="${id}" class="inline-flex items-center gap-2 text-light-primary dark:text-dark-primary font-body text-label-lg">
            Open conversation
            <span class="material-symbols-outlined text-[16px]">arrow_forward</span>
          </a>
        </div>
      `;

      listContainer.appendChild(card);
    });
  }

  async function fetchConversations() {
    try {
      const data = await apiRequest("/conversations/");
      conversations = data.conversations || [];
      render();
    } catch (error) {
      console.error(error);
      listContainer.textContent = "Unable to load conversation history.";
    }
  }

  searchInputs.forEach(input => {
    input.addEventListener("input", render);
  });

  listContainer.addEventListener("click", async event => {
    const openButton = event.target.closest("[data-open-chat]");
    const renameButton = event.target.closest("[data-rename]");
    const deleteButton = event.target.closest("[data-delete-chat]");

    if (openButton) {
      setCurrentConversationId(openButton.dataset.openChat);
      return;
    }

    if (renameButton) {
      selectedConversation = conversations.find(
        chat => String(chat.id) === renameButton.dataset.rename
      );

      if (!selectedConversation || !renameModal) return;

      const input = renameModal.querySelector("input");
      if (input) input.value = selectedConversation.title || "";

      renameModal.showModal();
    }

    if (deleteButton) {
      selectedConversation = conversations.find(
        chat => String(chat.id) === deleteButton.dataset.deleteChat
      );

      if (selectedConversation) deleteModal?.showModal();
    }
  });

  const renameSave = renameModal?.querySelector("footer button:last-child");

  renameSave?.addEventListener("click", async event => {
    event.preventDefault();

    if (!selectedConversation) return;

    const input = renameModal.querySelector("input");
    const title = input?.value.trim();

    if (!title) {
      input?.focus();
      return;
    }

    renameSave.disabled = true;

    try {
      await apiRequest(`/conversations/${encodeURIComponent(selectedConversation.id)}`, {
        method: "PATCH",
        body: JSON.stringify({ title }),
      });

      renameModal.close();
      await fetchConversations();
    } catch (error) {
      alert(error.message);
    } finally {
      renameSave.disabled = false;
    }
  });

  const deleteConfirm = deleteModal?.querySelector("footer button:last-child");

  deleteConfirm?.addEventListener("click", async event => {
    event.preventDefault();

    if (!selectedConversation) return;

    deleteConfirm.disabled = true;

    try {
      await apiRequest(
        `/conversations/${encodeURIComponent(selectedConversation.id)}`,
        { method: "DELETE" }
      );

      if (String(getCurrentConversationId()) === String(selectedConversation.id)) {
        setCurrentConversationId(null);
      }

      deleteModal.close();
      selectedConversation = null;
      await fetchConversations();
    } catch (error) {
      alert(error.message);
    } finally {
      deleteConfirm.disabled = false;
    }
  });

  fetchConversations();
}

// ==========================================
// DASHBOARD PAGE
// ==========================================

function initializeDashboardPage(root) {
  async function loadDashboard() {
    try {
      const [statsData, docsData, chatsData] = await Promise.all([
        apiRequest("/dashboard/stats"),
        apiRequest("/documents/"),
        apiRequest("/conversations/"),
      ]);

      const stats = statsData.stats || statsData;
      const docs = docsData.documents || [];
      const chats = chatsData.conversations || [];

      const sections = Array.from(root.querySelectorAll("section"));

      function updateMetric(headingText, value, description) {
        const section = sections.find(section =>
          section.textContent.toLowerCase().includes(headingText.toLowerCase())
        );

        if (!section) return;

        const heading = Array.from(section.querySelectorAll("h3")).find(
          el => el.textContent.trim().toLowerCase() === headingText.toLowerCase()
        );

        if (!heading) return;

        const parent = heading.parentElement?.parentElement || heading.parentElement;
        const paragraphs = parent?.querySelectorAll("p, span");

        if (paragraphs?.length > 0) {
          paragraphs[0].textContent = String(value ?? 0);
        }

        if (description && paragraphs?.length > 1) {
          paragraphs[1].textContent = description;
        }
      }

      updateMetric(
        "Total Documents",
        stats.total_documents ?? docs.length,
        `${stats.total_pages ?? 0} pages indexed`
      );

      updateMetric(
        "Processed Documents",
        stats.processed_documents ?? docs.length,
        "Documents ready for retrieval"
      );

      updateMetric(
        "Total Conversations",
        stats.total_chats ?? chats.length,
        "Saved conversations"
      );

      updateMetric(
        "Questions Asked",
        stats.total_questions ?? stats.total_messages ?? 0,
        "Questions submitted to the assistant"
      );

      // Recent documents.
      const recentDocsSection = sections.find(section =>
        section.querySelector("h3")?.textContent.trim() === "Recent Documents"
      );

      const recentDocsContainer =
        recentDocsSection?.querySelector("div.flex.flex-col.divide-y");

      if (recentDocsContainer) {
        recentDocsContainer.replaceChildren();

        if (!docs.length) {
          recentDocsContainer.textContent = "No documents uploaded yet.";
        } else {
          docs.slice(0, 5).forEach(doc => {
            const row = document.createElement("div");
            row.className = "flex items-center justify-between gap-gutter-md py-gutter-sm";

            row.innerHTML = `
              <div class="flex items-center gap-gutter-sm min-w-0">
                <span class="material-symbols-outlined text-light-primary dark:text-dark-primary">${getDocumentIcon(doc.filename)}</span>
                <div class="min-w-0">
                  <p class="font-body text-title-sm truncate">${escapeHTML(doc.filename)}</p>
                  <p class="font-body text-body-sm opacity-70">${doc.total_pages ?? 0} pages • ${formatDate(doc.uploaded_at)}</p>
                </div>
              </div>
              <span class="font-body text-label-sm text-light-success dark:text-dark-success">Ready</span>
            `;

            recentDocsContainer.appendChild(row);
          });
        }
      }

      // Recent conversations.
      const recentChatsSection = sections.find(section =>
        section.querySelector("h3")?.textContent.trim() === "Recent Conversations"
      );

      const recentChatsContainer =
        recentChatsSection?.querySelector("div.flex.flex-col.gap-gutter-sm");

      if (recentChatsContainer) {
        recentChatsContainer.replaceChildren();

        if (!chats.length) {
          recentChatsContainer.textContent = "No conversations yet.";
        } else {
          chats.slice(0, 5).forEach(chat => {
            const link = document.createElement("a");
            link.href = "/chat";
            link.className =
              "flex items-center justify-between gap-gutter-sm py-gutter-sm";

            link.innerHTML = `
              <span class="font-body text-body-sm truncate">${escapeHTML(chat.title || "Untitled conversation")}</span>
              <span class="font-body text-label-sm opacity-70 shrink-0">${formatDate(chat.updated_at || chat.created_at)}</span>
            `;

            link.addEventListener("click", () => {
              setCurrentConversationId(chat.id);
            });

            recentChatsContainer.appendChild(link);
          });
        }
      }
    } catch (error) {
      console.error("Dashboard loading failed:", error);
    }
  }

  loadDashboard();
}

// ==========================================
// SETTINGS PAGE
// ==========================================

function initializeSettingsPage(root) {
  const themeButtons = Array.from(
    root.querySelectorAll('button[onclick^="applyTheme"]')
  );

  const selects = root.querySelectorAll("main select");

  const clearModal = root.querySelector("#clear-history-modal");
  const clearButton = clearModal?.querySelector("footer button:last-child");

  let currentSettings = {
    theme: "system",
    language: "en",
    streaming: true,
    save_chat_history: true,
    show_sources: true,
  };

  let conversations = [];

  function updateThemeSelection(theme) {
    themeButtons.forEach(button => {
      const active = button.getAttribute("onclick")?.includes(`'${theme}'`);

      button.classList.toggle("border-light-primary", !!active);
      button.classList.toggle("dark:border-dark-primary", !!active);
    });
  }

  async function saveSettings(changes) {
    currentSettings = { ...currentSettings, ...changes };

    try {
      const data = await apiRequest("/settings/", {
        method: "PUT",
        body: JSON.stringify(currentSettings),
      });

      currentSettings = data.settings || currentSettings;
    } catch (error) {
      console.error("Settings save failed:", error);
      alert(`Could not save settings: ${error.message}`);
    }
  }

  async function loadSettings() {
    try {
      const [settingsData, chatsData, docsData] = await Promise.all([
        apiRequest("/settings/"),
        apiRequest("/conversations/"),
        apiRequest("/documents/"),
      ]);

      currentSettings = {
        ...currentSettings,
        ...(settingsData.settings || settingsData),
      };

      conversations = chatsData.conversations || [];

      window.applyTheme(currentSettings.theme || "system");
      updateThemeSelection(currentSettings.theme || "system");

      // Map available citation preference selector to show_sources.
      if (selects[1]) {
        selects[1].selectedIndex = currentSettings.show_sources === false ? 1 : 0;
      }

      const dataSection = Array.from(root.querySelectorAll("section")).find(
        section => section.textContent.includes("Clear conversation history")
      );

      if (dataSection) {
        const paragraphs = dataSection.querySelectorAll("p");

        const docs = docsData.documents || [];
        const totalPages = docs.reduce(
          (sum, doc) => sum + Number(doc.total_pages || 0),
          0
        );

        if (paragraphs[1]) {
          paragraphs[1].textContent =
            `${docs.length} documents currently indexed across ${totalPages} pages.`;
        }

        if (paragraphs[2]) {
          paragraphs[2].textContent =
            `Permanently remove all ${conversations.length} saved chat sessions. Documents remain intact.`;
        }
      }

      const modalText = clearModal?.querySelector("p");
      if (modalText) {
        modalText.textContent =
          `All ${conversations.length} conversations will be permanently deleted. Documents remain intact. This action cannot be undone.`;
      }
    } catch (error) {
      console.error("Could not load settings:", error);
    }
  }

  themeButtons.forEach(button => {
    button.addEventListener("click", async () => {
      const match = button.getAttribute("onclick")?.match(/applyTheme\('([^']+)'\)/);
      if (!match) return;

      const theme = match[1];

      window.applyTheme(theme);
      updateThemeSelection(theme);
      await saveSettings({ theme });
    });
  });

  // Source citation preference.
  if (selects[1]) {
    selects[1].addEventListener("change", async () => {
      await saveSettings({
        show_sources: selects[1].selectedIndex !== 1,
      });
    });
  }

  // Clear history: delete each saved conversation using the existing API.
  clearButton?.addEventListener("click", async event => {
    event.preventDefault();

    if (!conversations.length) {
      clearModal?.close();
      return;
    }

    const originalText = clearButton.textContent;
    clearButton.disabled = true;
    clearButton.textContent = "Clearing...";

    try {
      for (const chat of conversations) {
        await apiRequest(`/conversations/${encodeURIComponent(chat.id)}`, {
          method: "DELETE",
        });

        if (String(getCurrentConversationId()) === String(chat.id)) {
          setCurrentConversationId(null);
        }
      }

      clearModal?.close();
      conversations = [];

      const dataSection = Array.from(root.querySelectorAll("section")).find(
        section => section.textContent.includes("Clear conversation history")
      );

      const paragraph = dataSection?.querySelectorAll("p")[2];

      if (paragraph) {
        paragraph.textContent =
          "Permanently remove all 0 saved chat sessions. Documents remain intact.";
      }

      const modalText = clearModal?.querySelector("p");
      if (modalText) {
        modalText.textContent =
          "All 0 conversations will be permanently deleted. Documents remain intact.";
      }

      alert("Conversation history cleared successfully.");
    } catch (error) {
      alert(`Could not clear all conversations: ${error.message}`);
    } finally {
      clearButton.disabled = false;
      clearButton.textContent = originalText;
    }
  });

  loadSettings();
}

// ==========================================
// GLOBAL UI HELPERS
// ==========================================

window.toggleTheme = () => {
  const dark = !document.documentElement.classList.contains("dark");
  window.applyTheme(dark ? "dark" : "light");
};

window.toggleMobileDrawer = open => {
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("mobile-drawer-backdrop");

  if (!sidebar || !backdrop) return;

  sidebar.classList.toggle("-translate-x-full", !open);
  backdrop.classList.toggle("hidden", !open);
};

window.toggleDesktopSidebar = () => {
  document.getElementById("app-sidebar")?.classList.toggle("lg:hidden");
};

window.applyTheme = mode => {
  const dark =
    mode === "dark" ||
    (mode === "system" &&
      window.matchMedia?.("(prefers-color-scheme: dark)").matches);

  document.documentElement.classList.toggle("dark", !!dark);

  try {
    localStorage.setItem(THEME_KEY, mode);
  } catch {}

  document.querySelectorAll("#theme-icon").forEach(el => {
    el.textContent = dark ? "light_mode" : "dark_mode";
  });
};

window.setChatView = view => {
  document.querySelectorAll("[data-chat-view]").forEach(el => {
    el.classList.toggle("hidden", el.dataset.chatView !== view);
  });
};

window.toggleDocSelector = () => {
  document.getElementById("doc-selector")?.classList.toggle("hidden");
};

window.toggleSourcesPanel = () => {
  document.getElementById("sources-panel")?.classList.toggle("hidden");
};

window.selectAllDocs = () => {
  document.querySelectorAll("input[type=checkbox]").forEach(el => {
    el.checked = true;
  });
};

window.toggleEmptyState = () => {
  document.getElementById("empty-state")?.classList.toggle("hidden");
};

window.triggerPdfExport = () => window.print();
