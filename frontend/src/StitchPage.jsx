import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import dashboard from "./designs/dashboard.html?raw";
import aiChat from "./designs/ai_chat.html?raw";
import documents from "./designs/documents.html?raw";
import history from "./designs/chat_history.html?raw";
import settings from "./designs/settings.html?raw";

const API_BASE = (
  import.meta.env.VITE_API_BASE_URL ||
  "https://ai-knowledge-assistant-1-z3yg.onrender.com"
).replace(/\/+$/, "");
const CURRENT_CHAT_KEY = "aka-current-conversation";
const SELECTED_DOCS_KEY = "aka-selected-documents";
const THEME_KEY = "aka-theme";
const MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024;
const NEW_CHAT_EVENT = "aka:new-chat";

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
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

function formatSize(bytes = 0) {
  const num = Number(bytes) || 0;
  if (num < 1024) return `${num} B`;
  if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
  return `${(num / (1024 * 1024)).toFixed(2)} MB`;
}

function formatDate(timestamp) {
  if (!timestamp) return "—";

  const asNum = Number(timestamp);
  const date =
    !Number.isNaN(asNum) && asNum > 0 && asNum < 100000000000
      ? new Date(asNum * 1000)
      : new Date(timestamp);

  if (Number.isNaN(date.getTime())) return "—";

  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function formatRelativeTime(timestamp) {
  if (!timestamp) return "—";
  const asNum = Number(timestamp);
  const date =
    !Number.isNaN(asNum) && asNum > 0 && asNum < 100000000000
      ? new Date(asNum * 1000)
      : new Date(timestamp);

  if (Number.isNaN(date.getTime())) return "—";

  const diffSec = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSec < 60) return "Just now";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay === 1) return "Yesterday";
  if (diffDay < 7) return `${diffDay}d ago`;
  return formatDate(timestamp);
}

function formatTimeOnly(timestamp) {
  const date = timestamp ? new Date(timestamp) : new Date();
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function getDocumentIcon(filename = "") {
  return filename.toLowerCase().endsWith(".pdf")
    ? "picture_as_pdf"
    : "description";
}

function formatInlineMarkdown(rawLine = "") {
  let line = rawLine;

  // Extract inline code spans first so markdown symbols inside them stay untouched
  const inlineCodes = [];
  line = line.replace(/`([^`\n]+)`/g, (_, code) => {
    const idx = inlineCodes.length;
    inlineCodes.push(
      `<code class="font-mono text-mono-sm px-1.5 py-0.5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container border border-light-outline-variant/50 dark:border-dark-outline-variant/50 text-light-on-surface dark:text-dark-on-surface">${code}</code>`
    );
    return `@@INLINE_CODE_${idx}@@`;
  });

  // Expand grouped citations like [Source 1, Source 2] or [Source 1, 2]
  line = line.replace(
    /(?:\[|【)Source[\s\u00a0\u202f]+(\d+(?:[\s\u00a0\u202f]*[,;][\s\u00a0\u202f]*(?:Source[\s\u00a0\u202f]+)?\d+)*)(?:\]|】)/gi,
    (_, group) => {
      const nums = group.match(/\d+/g) || [];
      return nums
        .map(
          (n) =>
            `<span class="inline-flex items-center px-1.5 py-0.5 mx-0.5 rounded-sm bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container font-mono text-[11px] font-medium align-middle">Source ${n}</span>`
        )
        .join("");
    }
  );

  // Bold + italic, bold, italic
  line = line.replace(/\*\*\*([^*]+)\*\*\*/g, "<strong><em>$1</em></strong>");
  line = line.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  line = line.replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>");

  // Restore inline code spans
  line = line.replace(/@@INLINE_CODE_(\d+)@@/g, (_, idx) => inlineCodes[Number(idx)]);

  return line;
}

function splitTableRow(line) {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function isTableSeparator(line) {
  const trimmed = line.trim();
  if (!trimmed.includes("|") && !trimmed.includes("-")) return false;
  const cells = splitTableRow(trimmed);
  return cells.length > 0 && cells.every((cell) => /^:?-{2,}:?$/.test(cell));
}

function renderFormattedAnswer(rawText = "") {
  const normalized = String(rawText ?? "").replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  const escaped = escapeHTML(normalized);

  // Extract fenced code blocks first
  const codeBlocks = [];
  const text = escaped.replace(/```([^\n`]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const idx = codeBlocks.length;
    const cleanLang = (lang || "").trim();
    const langHeader = cleanLang
      ? `<div class="px-gutter-md py-1.5 border-b border-light-outline-variant/60 dark:border-dark-outline-variant/60 bg-light-surface-container dark:bg-dark-surface-container-high text-light-on-surface-variant dark:text-dark-on-surface-variant font-mono text-[11px] uppercase tracking-wider">${cleanLang}</div>`
      : "";
    codeBlocks.push(
      `<div class="rounded-DEFAULT overflow-hidden border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container my-2">${langHeader}<pre class="p-gutter-md overflow-x-auto"><code class="font-mono text-mono-md text-light-on-surface dark:text-dark-on-surface whitespace-pre">${code.replace(/\n$/, "")}</code></pre></div>`
    );
    return `\n@@CODE_BLOCK_${idx}@@\n`;
  });

  const lines = text.split("\n");
  const htmlParts = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) {
      htmlParts.push("</ul>");
      inUl = false;
    }
    if (inOl) {
      htmlParts.push("</ol>");
      inOl = false;
    }
  };

  for (let i = 0; i < lines.length; i += 1) {
    const rawLine = lines[i];
    const trimmed = rawLine.trim();

    if (!trimmed) {
      closeLists();
      continue;
    }

    const blockMatch = trimmed.match(/^@@CODE_BLOCK_(\d+)@@$/);
    if (blockMatch) {
      closeLists();
      htmlParts.push(codeBlocks[Number(blockMatch[1])]);
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      closeLists();
      htmlParts.push(
        '<hr class="my-2 border-light-outline-variant/60 dark:border-dark-outline-variant/60" />'
      );
      continue;
    }

    // Markdown Table: header line followed by separator line
    if (
      trimmed.includes("|") &&
      i + 1 < lines.length &&
      isTableSeparator(lines[i + 1])
    ) {
      closeLists();
      const headers = splitTableRow(trimmed);
      const bodyRows = [];
      let j = i + 2;
      while (j < lines.length) {
        const nextTrimmed = lines[j].trim();
        if (!nextTrimmed || !nextTrimmed.includes("|")) break;
        bodyRows.push(splitTableRow(nextTrimmed));
        j += 1;
      }

      const thead = headers
        .map(
          (cell) =>
            `<th class="px-gutter-sm py-2 text-left font-headline text-label-md text-light-on-surface dark:text-dark-on-surface border-b border-light-outline-variant dark:border-dark-outline-variant whitespace-nowrap">${formatInlineMarkdown(cell)}</th>`
        )
        .join("");

      const tbody = bodyRows
        .map(
          (row) =>
            `<tr class="border-b border-light-outline-variant/50 dark:border-dark-outline-variant/50 last:border-b-0">${headers
              .map(
                (_, colIdx) =>
                  `<td class="px-gutter-sm py-2 align-top font-body text-body-sm text-light-on-surface dark:text-dark-on-surface">${formatInlineMarkdown(row[colIdx] ?? "")}</td>`
              )
              .join("")}</tr>`
        )
        .join("");

      htmlParts.push(
        `<div class="overflow-x-auto my-2 rounded-DEFAULT border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-lowest dark:bg-dark-surface-container"><table class="w-full border-collapse"><thead class="bg-light-surface-container-low dark:bg-dark-surface-container-high"><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table></div>`
      );

      i = j - 1;
      continue;
    }

    // Headings (# to ####)
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
    if (headingMatch) {
      closeLists();
      const level = headingMatch[1].length;
      const content = formatInlineMarkdown(headingMatch[2]);
      const headingClasses =
        level === 1
          ? "font-headline text-headline-md text-light-on-surface dark:text-dark-on-surface mt-3 mb-1"
          : level === 2
          ? "font-headline text-title-md text-light-on-surface dark:text-dark-on-surface mt-3 mb-0.5"
          : "font-headline text-title-sm text-light-on-surface dark:text-dark-on-surface mt-2 mb-0.5";
      const tag = level <= 2 ? "h3" : "h4";
      htmlParts.push(`<${tag} class="${headingClasses}">${content}</${tag}>`);
      continue;
    }

    // Blockquote
    const quoteMatch = trimmed.match(/^&gt;\s?(.*)$/);
    if (quoteMatch) {
      closeLists();
      htmlParts.push(
        `<blockquote class="border-l-2 border-light-primary dark:border-dark-primary pl-3 py-0.5 text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant italic">${formatInlineMarkdown(quoteMatch[1])}</blockquote>`
      );
      continue;
    }

    // Unordered list
    const ulMatch = trimmed.match(/^[-*•]\s+(.*)$/);
    if (ulMatch) {
      if (inOl) {
        htmlParts.push("</ol>");
        inOl = false;
      }
      if (!inUl) {
        htmlParts.push(
          '<ul class="list-disc pl-5 flex flex-col gap-gutter-xs font-body text-body-md">'
        );
        inUl = true;
      }
      htmlParts.push(`<li>${formatInlineMarkdown(ulMatch[1])}</li>`);
      continue;
    }

    // Ordered list
    const olMatch = trimmed.match(/^\d+\.\s+(.*)$/);
    if (olMatch) {
      if (inUl) {
        htmlParts.push("</ul>");
        inUl = false;
      }
      if (!inOl) {
        htmlParts.push(
          '<ol class="list-decimal pl-5 flex flex-col gap-gutter-xs font-body text-body-md">'
        );
        inOl = true;
      }
      htmlParts.push(`<li>${formatInlineMarkdown(olMatch[1])}</li>`);
      continue;
    }

    closeLists();
    htmlParts.push(
      `<p class="font-body text-body-md leading-relaxed text-pretty">${formatInlineMarkdown(trimmed)}</p>`
    );
  }

  closeLists();
  return htmlParts.join("");
}

async function apiRequest(path, options = {}) {
  const hasBody = options.body !== undefined && options.body !== null;
  const isFormData = hasBody && options.body instanceof FormData;
  const headers = {
    ...(hasBody && !isFormData ? { "Content-Type": "application/json" } : {}),
    ...options.headers,
  };

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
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
  } catch {
    // ignore storage errors
  }
}

function getSelectedDocumentIds() {
  try {
    const raw = localStorage.getItem(SELECTED_DOCS_KEY);
    if (raw === null) return null; // null = default (all documents)
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.map(String) : null;
  } catch {
    return null;
  }
}

function setSelectedDocumentIds(ids) {
  try {
    if (ids === null) {
      localStorage.removeItem(SELECTED_DOCS_KEY);
    } else {
      localStorage.setItem(SELECTED_DOCS_KEY, JSON.stringify(ids));
    }
  } catch {
    // ignore storage errors
  }
}

function getStoredTheme() {
  try {
    return localStorage.getItem(THEME_KEY) || "system";
  } catch {
    return "system";
  }
}

function showInlineBanner(el, text, kind = "success") {
  if (!el) return;
  const styles = {
    success:
      "flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded-md border bg-light-success-container dark:bg-dark-success-container text-light-on-success-container dark:text-dark-on-success-container border-light-success/30 text-body-sm",
    error:
      "flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded-md border bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container border-light-error/30 text-body-sm",
    info:
      "flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded-md border bg-light-surface-container-low dark:bg-dark-surface-container text-light-on-surface dark:text-dark-on-surface border-light-outline-variant dark:border-dark-outline-variant text-body-sm",
  };
  el.className = styles[kind] || styles.info;
  el.textContent = text;
}

function getStatusBadgeClasses(status = "Ready") {
  const normalized = String(status).toLowerCase();
  if (normalized === "indexing" || normalized === "processing") {
    return {
      wrapper:
        "bg-light-warning-container dark:bg-dark-warning-container text-light-on-warning-container dark:text-dark-on-warning-container",
      dot: "bg-light-warning dark:bg-dark-warning",
    };
  }
  if (normalized === "failed" || normalized === "error") {
    return {
      wrapper:
        "bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container",
      dot: "bg-light-error dark:bg-dark-error",
    };
  }
  return {
    wrapper:
      "bg-light-success-container dark:bg-dark-success-container text-light-on-success-container dark:text-dark-on-success-container",
    dot: "bg-light-success dark:bg-dark-success",
  };
}

let themeSyncedFromBackend = false;

export default function StitchPage({ page }) {
  const host = useRef(null);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    const source = designs[page] || dashboard;
    const body =
      source.match(/<body[^>]*>([\s\S]*?)<\/body>/i)?.[1] || source;

    const html = body.replace(/href=["']([^"']+)["']/g, (all, href) => {
      const clean = href.replace(/\\/g, "/");
      const target =
        routeMap[clean] ||
        (clean.includes("dashboard")
          ? "/"
          : clean.includes("ai-chat") || clean.includes("ai_chat")
          ? "/chat"
          : clean.includes("documents")
          ? "/documents"
          : clean.includes("chat-history") || clean.includes("chat_history")
          ? "/history"
          : clean.includes("settings")
          ? "/settings"
          : href);
      return `href="${target}"`;
    });

    const root = host.current;
    if (!root) return;

    root.innerHTML = html;

    // Apply current theme immediately
    window.applyTheme(getStoredTheme(), { persist: false });

    // Sync theme once from backend settings on app load
    if (!themeSyncedFromBackend) {
      themeSyncedFromBackend = true;
      apiRequest("/settings/")
        .then((data) => {
          const serverTheme = data?.settings?.theme;
          if (serverTheme && ["light", "dark", "system"].includes(serverTheme)) {
            window.applyTheme(serverTheme, { persist: false });
          }
        })
        .catch(() => {});
    }

    // Intercept internal links for SPA navigation (no full page reloads)
    const handleInternalClick = (event) => {
      if (event.defaultPrevented) return;
      const link = event.target.closest("a[href]");
      if (!link) return;
      if (link.target === "_blank" || link.hasAttribute("download")) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

      const href = link.getAttribute("href");
      if (!href || !href.startsWith("/")) return;

      event.preventDefault();

      const isFreshChatLink =
        href === "/chat" &&
        !link.hasAttribute("data-open-chat") &&
        !link.dataset.dynamicChat;

      if (isFreshChatLink) {
        setCurrentConversationId(null);
        if (window.location.pathname === "/chat") {
          window.dispatchEvent(new CustomEvent(NEW_CHAT_EVENT));
          window.toggleMobileDrawer(false);
          return;
        }
      }

      window.toggleMobileDrawer(false);
      navigate(href);
    };

    root.addEventListener("click", handleInternalClick);

    // Initialize shared sidebar + global search
    const cleanupFns = [initializeSidebar(root, navigate)];

    if (page === "dashboard") {
      cleanupFns.push(initializeDashboardPage(root, navigate));
    } else if (page === "documents") {
      cleanupFns.push(initializeDocumentsPage(root, navigate));
    } else if (page === "chat") {
      cleanupFns.push(initializeChatPage(root));
    } else if (page === "history") {
      const params = new URLSearchParams(location.search);
      cleanupFns.push(initializeHistoryPage(root, navigate, params.get("q") || ""));
    } else if (page === "settings") {
      cleanupFns.push(initializeSettingsPage(root, navigate));
    }

    return () => {
      root.removeEventListener("click", handleInternalClick);
      cleanupFns.forEach((fn) => {
        if (typeof fn === "function") fn();
      });
      root.replaceChildren();
    };
  }, [page, location.search, navigate]);

  return <div ref={host} className="stitch-root min-h-screen" />;
}

// ==========================================
// SIDEBAR AND GLOBAL SEARCH
// ==========================================

function initializeSidebar(root, navigate) {
  const sidebar = root.querySelector("#app-sidebar");
  let allSidebarChats = [];

  const sidebarSearch = sidebar?.querySelector('input[type="search"]');
  const headerSearch = root.querySelector('header input[type="search"]');

  function renderSidebarChats(filter = "") {
    const container = root.querySelector("#sidebar-recent-chats");
    if (!container) return;

    container.querySelectorAll("[data-dynamic-chat]").forEach((el) => el.remove());

    const term = filter.trim().toLowerCase();
    const list = term
      ? allSidebarChats.filter((chat) =>
          (chat.title || "").toLowerCase().includes(term)
        )
      : allSidebarChats;

    if (!list.length) {
      const empty = document.createElement("p");
      empty.dataset.dynamicChat = "true";
      empty.className =
        "px-gutter-sm py-1.5 font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant opacity-75";
      empty.textContent = term ? "No matching chats" : "No chats yet";
      container.appendChild(empty);
      return;
    }

    const activeChatId = String(getCurrentConversationId() || "");

    list.slice(0, 6).forEach((chat) => {
      const isActive =
        window.location.pathname === "/chat" && String(chat.id) === activeChatId;

      const link = document.createElement("a");
      link.href = "/chat";
      link.dataset.dynamicChat = "true";
      link.className = isActive
        ? "flex items-center gap-gutter-sm px-gutter-sm py-1.5 rounded-DEFAULT bg-light-surface-container dark:bg-dark-surface-container text-light-on-surface dark:text-dark-on-surface"
        : "flex items-center gap-gutter-sm px-gutter-sm py-1.5 rounded-DEFAULT text-light-on-surface-variant dark:text-dark-on-surface-variant hover:bg-light-surface-container dark:hover:bg-dark-surface-container";

      link.innerHTML = `
        <span class="material-symbols-outlined text-[16px] ${
          isActive ? "text-light-primary dark:text-dark-primary" : ""
        } shrink-0" aria-hidden="true">forum</span>
        <span class="font-body text-body-sm truncate">${escapeHTML(
          chat.title || "Untitled conversation"
        )}</span>
      `;

      link.addEventListener("click", (event) => {
        event.preventDefault();
        setCurrentConversationId(chat.id);
        window.toggleMobileDrawer(false);
        if (window.location.pathname === "/chat") {
          window.dispatchEvent(new CustomEvent("aka:load-chat", { detail: chat.id }));
        } else {
          navigate("/chat");
        }
      });

      container.appendChild(link);
    });
  }

  async function refreshSidebarChats() {
    try {
      const data = await apiRequest("/conversations/");
      allSidebarChats = data.conversations || [];
      renderSidebarChats(sidebarSearch?.value || "");
    } catch {
      const container = root.querySelector("#sidebar-recent-chats");
      if (!container) return;
      container.querySelectorAll("[data-dynamic-chat]").forEach((el) => el.remove());
      const offline = document.createElement("p");
      offline.dataset.dynamicChat = "true";
      offline.className =
        "px-gutter-sm py-1.5 font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant opacity-75";
      offline.textContent = "Backend unavailable";
      container.appendChild(offline);
    }
  }

  const onSidebarSearch = () => renderSidebarChats(sidebarSearch?.value || "");
  const onSidebarKeydown = (event) => {
    if (event.key === "Enter" && sidebarSearch?.value.trim()) {
      navigate(`/history?q=${encodeURIComponent(sidebarSearch.value.trim())}`);
    }
  };
  const onHeaderKeydown = (event) => {
    if (event.key === "Enter" && headerSearch?.value.trim()) {
      navigate(`/history?q=${encodeURIComponent(headerSearch.value.trim())}`);
    }
  };
  const onRefreshEvent = () => refreshSidebarChats();

  sidebarSearch?.addEventListener("input", onSidebarSearch);
  sidebarSearch?.addEventListener("keydown", onSidebarKeydown);
  headerSearch?.addEventListener("keydown", onHeaderKeydown);
  window.addEventListener("aka:refresh-sidebar", onRefreshEvent);

  refreshSidebarChats();

  return () => {
    sidebarSearch?.removeEventListener("input", onSidebarSearch);
    sidebarSearch?.removeEventListener("keydown", onSidebarKeydown);
    headerSearch?.removeEventListener("keydown", onHeaderKeydown);
    window.removeEventListener("aka:refresh-sidebar", onRefreshEvent);
  };
}

// ==========================================
// DASHBOARD PAGE
// ==========================================

function initializeDashboardPage(root, navigate) {
  let cancelled = false;

  async function loadDashboard() {
    const docsContainer = root.querySelector("#dashboard-recent-docs");
    const chatsContainer = root.querySelector("#dashboard-recent-chats");

    try {
      const data = await apiRequest("/dashboard/stats");
      if (cancelled) return;

      const stats = data.stats || {};
      const recentDocs = data.recent_documents || [];
      const recentChats = data.recent_conversations || [];

      const totalDocs = Number(stats.total_documents ?? recentDocs.length);
      const processedDocs = Number(stats.processed_documents ?? totalDocs);
      const totalPages = Number(stats.total_pages ?? 0);
      const totalChats = Number(stats.total_chats ?? recentChats.length);
      const chatsThisWeek = Number(stats.chats_this_week ?? 0);
      const totalQuestions = Number(stats.total_questions ?? 0);
      const avgSources = Number(stats.avg_sources_per_answer ?? 0);

      const pct = totalDocs > 0 ? ((processedDocs / totalDocs) * 100).toFixed(1) : "0";

      const setText = (selector, text) => {
        const el = root.querySelector(selector);
        if (el) el.textContent = text;
      };

      setText("#stat-total-documents", String(totalDocs));
      setText("#stat-total-pages", `${totalPages} ${totalPages === 1 ? "page" : "pages"}`);

      setText("#stat-processed-documents", String(processedDocs));
      setText("#stat-processed-pct", totalDocs > 0 ? `${pct}% ready` : "None uploaded");

      setText("#stat-total-chats", String(totalChats));
      setText("#stat-chats-week", `${chatsThisWeek} this week`);

      setText("#stat-total-questions", String(totalQuestions));
      setText(
        "#stat-avg-sources",
        avgSources > 0 ? `Avg ${avgSources} sources` : "No citations yet"
      );

      if (docsContainer) {
        docsContainer.replaceChildren();
        if (!recentDocs.length) {
          docsContainer.innerHTML =
            '<p class="py-gutter-md font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">No documents uploaded yet. Upload a PDF or TXT file to get started.</p>';
        } else {
          recentDocs.forEach((doc) => {
            const badge = getStatusBadgeClasses(doc.status);
            const row = document.createElement("div");
            row.className = "py-gutter-sm flex items-center justify-between gap-gutter-md";
            row.innerHTML = `
              <div class="flex items-center gap-gutter-sm min-w-0">
                <span class="w-9 h-9 rounded-DEFAULT bg-light-surface-container-low dark:bg-dark-surface-container text-light-primary dark:text-dark-primary flex items-center justify-center shrink-0">
                  <span class="material-symbols-outlined text-[20px]" aria-hidden="true">${getDocumentIcon(doc.filename)}</span>
                </span>
                <div class="min-w-0">
                  <p class="font-body text-title-sm text-light-on-surface dark:text-dark-on-surface truncate">${escapeHTML(doc.filename)}</p>
                  <p class="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${formatSize(doc.file_size)} • ${doc.total_pages ?? 0} ${doc.total_pages === 1 ? "page" : "pages"} • ${formatDate(doc.uploaded_at)}</p>
                </div>
              </div>
              <div class="flex items-center gap-gutter-sm shrink-0">
                <span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full ${badge.wrapper}">
                  <span class="w-1.5 h-1.5 rounded-full ${badge.dot}" aria-hidden="true"></span>
                  <span class="font-body text-label-sm">${escapeHTML(doc.status || "Ready")}</span>
                </span>
                <button type="button" data-chat-doc="${escapeHTML(doc.document_id)}" title="Chat with this document" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-primary dark:hover:text-dark-primary hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container">
                  <span class="material-symbols-outlined text-[18px]">chat_bubble</span>
                </button>
              </div>
            `;
            row
              .querySelector("[data-chat-doc]")
              ?.addEventListener("click", () => {
                setCurrentConversationId(null);
                setSelectedDocumentIds([doc.document_id]);
                navigate("/chat");
              });
            docsContainer.appendChild(row);
          });
        }
      }

      if (chatsContainer) {
        chatsContainer.replaceChildren();
        if (!recentChats.length) {
          chatsContainer.innerHTML =
            '<p class="py-gutter-sm font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">No conversations yet. Start a new chat to begin.</p>';
        } else {
          recentChats.forEach((chat) => {
            const docCount = Array.isArray(chat.documents) ? chat.documents.length : 0;
            const msgCount = Number(chat.message_count ?? 0);
            const docSummary =
              docCount > 0
                ? ` • ${docCount} ${docCount === 1 ? "doc" : "docs"} cited`
                : "";

            const link = document.createElement("a");
            link.href = "/chat";
            link.className =
              "p-gutter-sm rounded-md border border-light-outline-variant/60 dark:border-dark-outline-variant/60 hover:border-light-primary dark:hover:border-dark-primary hover:bg-light-surface-container-low/50 dark:hover:bg-dark-surface-container transition-colors duration-state-change flex flex-col gap-1";
            link.innerHTML = `
              <div class="flex items-center justify-between gap-gutter-sm">
                <h4 class="font-body text-title-sm text-light-on-surface dark:text-dark-on-surface truncate">${escapeHTML(chat.title || "Untitled conversation")}</h4>
                <span class="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant shrink-0 tabular-nums">${formatRelativeTime(chat.updated_at || chat.created_at)}</span>
              </div>
              <p class="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${msgCount} ${msgCount === 1 ? "message" : "messages"}${docSummary}</p>
            `;
            link.addEventListener("click", (event) => {
              event.preventDefault();
              setCurrentConversationId(chat.id);
              navigate("/chat");
            });
            chatsContainer.appendChild(link);
          });
        }
      }
    } catch (error) {
      if (cancelled) return;
      console.error("Dashboard loading failed:", error);
      const setErr = (selector, text) => {
        const el = root.querySelector(selector);
        if (el) el.textContent = text;
      };
      setErr("#stat-total-pages", "Offline");
      setErr("#stat-processed-pct", "Offline");
      setErr("#stat-chats-week", "Offline");
      setErr("#stat-avg-sources", "Offline");
      if (docsContainer) {
        docsContainer.innerHTML =
          '<p class="py-gutter-md font-body text-body-sm text-light-error dark:text-dark-error">Unable to reach backend API. Please check your connection or server status.</p>';
      }
      if (chatsContainer) {
        chatsContainer.innerHTML =
          '<p class="py-gutter-sm font-body text-body-sm text-light-error dark:text-dark-error">Unable to load conversations.</p>';
      }
    }
  }

  loadDashboard();
  return () => {
    cancelled = true;
  };
}

// ==========================================
// DOCUMENTS PAGE
// ==========================================

function initializeDocumentsPage(root, navigate) {
  const uploadInput = root.querySelector('input[type="file"]');
  const uploadSection = root.querySelector('section[aria-label="Upload PDF documents"]');
  const queueSection = root.querySelector("#upload-queue-section");
  const queueTitle = root.querySelector("#upload-queue-title");
  const queueList = root.querySelector("#upload-queue-list");
  const populated = root.querySelector("#documents-populated");
  const empty = root.querySelector("#documents-empty");
  const desktopBody = root.querySelector("#documents-table-body");
  const mobileCards = root.querySelector("#documents-mobile-list");
  const searchInput = root.querySelector('[aria-label="Search documents by filename"]');
  const filterSelect = root.querySelector('[aria-label="Filter by processing status"]');
  const sortSelect = root.querySelector('[aria-label="Sort documents"]');
  const deleteModal = root.querySelector("#delete-doc-modal");
  const detailsModal = root.querySelector("#details-modal");
  const detailsStartChat = root.querySelector("#details-start-chat-btn");
  const deleteConfirmButton = root.querySelector("#delete-doc-confirm-btn");

  if (!uploadInput || !uploadSection || !populated || !empty || !desktopBody || !mobileCards) {
    console.error("Documents page elements could not be found.");
    return;
  }

  let allDocuments = [];
  let selectedDocument = null;
  let detailsDocument = null;

  const message = document.createElement("p");
  message.className = "hidden text-sm font-medium text-center";
  uploadSection.appendChild(message);

  function showMessage(text, isError = false) {
    if (!text) {
      message.className = "hidden";
      message.textContent = "";
      return;
    }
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
      allDocuments = [];
      populated.classList.remove("hidden");
      empty.classList.add("hidden");
      desktopBody.innerHTML =
        '<tr><td colspan="7" class="p-8 text-center text-sm text-light-error dark:text-dark-error">Unable to load documents. Check whether the backend is running.</td></tr>';
      mobileCards.innerHTML =
        '<p class="p-6 text-center text-sm text-light-error dark:text-dark-error">Unable to load documents.</p>';
      showMessage("Unable to load documents. Check whether the backend is running.", true);
    }
  }

  function renderDocuments() {
    const searchTerm = (searchInput?.value || "").trim().toLowerCase();
    const selectedStatus = (filterSelect?.value || "all").toLowerCase();
    const sortBy = sortSelect?.value || "date";

    if (allDocuments.length === 0) {
      populated.classList.add("hidden");
      empty.classList.remove("hidden");
      return;
    }

    const filtered = allDocuments
      .filter((doc) => {
        const matchesName = (doc.filename || "").toLowerCase().includes(searchTerm);
        const matchesStatus =
          selectedStatus === "all" ||
          (doc.status || "ready").toLowerCase() === selectedStatus;
        return matchesName && matchesStatus;
      })
      .sort((a, b) => {
        if (sortBy === "name") return (a.filename || "").localeCompare(b.filename || "");
        if (sortBy === "size") return Number(b.file_size || 0) - Number(a.file_size || 0);
        return Number(b.uploaded_at || 0) - Number(a.uploaded_at || 0);
      });

    populated.classList.remove("hidden");
    empty.classList.add("hidden");

    if (filtered.length === 0) {
      desktopBody.innerHTML =
        '<tr><td colspan="7" class="p-8 text-center text-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">No matching documents found.</td></tr>';
      mobileCards.innerHTML =
        '<p class="p-6 text-center text-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">No matching documents found.</p>';
      return;
    }

    desktopBody.innerHTML = filtered
      .map((doc) => {
        const filename = escapeHTML(doc.filename);
        const id = escapeHTML(doc.document_id);
        const status = doc.status || "Ready";
        const badge = getStatusBadgeClasses(status);
        const icon = getDocumentIcon(doc.filename);

        return `
          <tr class="hover:bg-light-surface-container-low/40 dark:hover:bg-dark-surface-container/40 transition-colors">
            <td class="py-gutter-sm px-gutter-md">
              <div class="flex items-center gap-gutter-sm min-w-0">
                <span class="material-symbols-outlined text-[20px] text-light-primary dark:text-dark-primary shrink-0" aria-hidden="true">${icon}</span>
                <span class="font-body text-title-sm text-light-on-surface dark:text-dark-on-surface truncate">${filename}</span>
              </div>
            </td>
            <td class="py-gutter-sm px-gutter-md font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${formatSize(doc.file_size)}</td>
            <td class="py-gutter-sm px-gutter-md font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${doc.total_pages ?? 0}</td>
            <td class="py-gutter-sm px-gutter-md font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${formatDate(doc.uploaded_at)}</td>
            <td class="py-gutter-sm px-gutter-md">
              <span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full ${badge.wrapper}">
                <span class="w-1.5 h-1.5 rounded-full ${badge.dot}" aria-hidden="true"></span>
                <span class="font-body text-label-sm">${escapeHTML(status)}</span>
              </span>
            </td>
            <td class="py-gutter-sm px-gutter-md font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${doc.total_chunks ?? 0}</td>
            <td class="py-gutter-sm px-gutter-md text-right">
              <div class="inline-flex items-center justify-end gap-1">
                <button type="button" data-chat-doc="${id}" title="Start chat with this document" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT text-light-primary dark:text-dark-primary hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container">
                  <span class="material-symbols-outlined text-[18px]">chat_bubble</span>
                </button>
                <button type="button" data-details="${id}" title="View processing details" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT text-light-on-surface-variant dark:text-dark-on-surface-variant hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container">
                  <span class="material-symbols-outlined text-[18px]">info</span>
                </button>
                <button type="button" data-delete="${id}" title="Delete document" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-error dark:hover:text-dark-error hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container">
                  <span class="material-symbols-outlined text-[18px]">delete</span>
                </button>
              </div>
            </td>
          </tr>
        `;
      })
      .join("");

    mobileCards.innerHTML = filtered
      .map((doc) => {
        const id = escapeHTML(doc.document_id);
        const filename = escapeHTML(doc.filename);
        const status = doc.status || "Ready";
        const badge = getStatusBadgeClasses(status);
        const icon = getDocumentIcon(doc.filename);

        return `
          <article class="bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant rounded-md p-gutter-md flex flex-col gap-gutter-sm">
            <div class="flex items-start justify-between gap-gutter-sm">
              <div class="flex items-center gap-gutter-sm min-w-0">
                <span class="material-symbols-outlined text-[20px] text-light-primary dark:text-dark-primary shrink-0" aria-hidden="true">${icon}</span>
                <h3 class="font-body text-title-sm text-light-on-surface dark:text-dark-on-surface truncate">${filename}</h3>
              </div>
              <span class="px-2 py-0.5 rounded-full ${badge.wrapper} font-body text-label-sm shrink-0">${escapeHTML(status)}</span>
            </div>
            <p class="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">
              ${formatSize(doc.file_size)} • ${doc.total_pages ?? 0} pages • ${doc.total_chunks ?? 0} chunks • ${formatDate(doc.uploaded_at)}
            </p>
            <div class="flex items-center justify-end gap-gutter-sm pt-gutter-xs border-t border-light-outline-variant/60 dark:border-dark-outline-variant/60">
              <button type="button" data-chat-doc="${id}" class="font-body text-label-md text-light-primary dark:text-dark-primary">Start chat</button>
              <button type="button" data-details="${id}" class="font-body text-label-md text-light-on-surface-variant dark:text-dark-on-surface-variant">Details</button>
              <button type="button" data-delete="${id}" class="font-body text-label-md text-light-error dark:text-dark-error">Delete</button>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function renderQueue(items) {
    if (!queueSection || !queueList || !queueTitle) return;
    if (!items.length) {
      queueSection.classList.add("hidden");
      return;
    }
    const active = items.filter((i) => i.state === "uploading").length;
    queueTitle.textContent = active
      ? `Processing Queue (${active} active)`
      : "Processing Queue (Complete)";

    queueList.innerHTML = items
      .map((item) => {
        const barColor =
          item.state === "error"
            ? "bg-light-error dark:bg-dark-error w-full"
            : item.state === "done"
            ? "bg-light-success dark:bg-dark-success w-full"
            : "bg-light-primary dark:bg-dark-primary w-2/3 animate-pulse";
        const labelColor =
          item.state === "error"
            ? "text-light-error dark:text-dark-error"
            : item.state === "done"
            ? "text-light-success dark:text-dark-success"
            : "text-light-primary dark:text-dark-primary";
        return `
          <div class="p-gutter-sm rounded-DEFAULT bg-light-surface-container-low dark:bg-dark-surface-container border border-light-outline-variant/60 dark:border-dark-outline-variant/60 flex flex-col gap-gutter-xs">
            <div class="flex items-center justify-between gap-gutter-sm">
              <span class="font-body text-label-md text-light-on-surface dark:text-dark-on-surface truncate">${escapeHTML(item.name)}</span>
              <span class="font-mono text-mono-sm ${labelColor} shrink-0">${escapeHTML(item.status)}</span>
            </div>
            <div class="w-full h-1.5 rounded-full bg-light-surface-container-highest dark:bg-dark-surface-container-highest overflow-hidden">
              <div class="h-full rounded-full transition-all ${barColor}"></div>
            </div>
          </div>
        `;
      })
      .join("");
    queueSection.classList.remove("hidden");
  }

  async function uploadFiles(files) {
    if (!files.length) return;
    showMessage("");

    const queueItems = files.map((file) => ({
      name: file.name,
      state: "uploading",
      status: "Queued",
    }));
    renderQueue(queueItems);

    let successCount = 0;
    let errorCount = 0;

    for (let i = 0; i < files.length; i += 1) {
      const file = files[i];
      const ext = file.name.split(".").pop()?.toLowerCase() || "";

      if (!["pdf", "txt"].includes(ext)) {
        queueItems[i].state = "error";
        queueItems[i].status = "Unsupported type";
        errorCount += 1;
        renderQueue(queueItems);
        continue;
      }

      if (file.size > MAX_FILE_SIZE_BYTES) {
        queueItems[i].state = "error";
        queueItems[i].status = "Exceeds 50 MB";
        errorCount += 1;
        renderQueue(queueItems);
        continue;
      }

      queueItems[i].state = "uploading";
      queueItems[i].status = "Indexing...";
      renderQueue(queueItems);

      try {
        const formData = new FormData();
        formData.append("file", file);
        await apiRequest("/documents/upload", {
          method: "POST",
          body: formData,
        });
        queueItems[i].state = "done";
        queueItems[i].status = "Ready";
        successCount += 1;
      } catch (error) {
        console.error(error);
        queueItems[i].state = "error";
        queueItems[i].status = "Failed";
        errorCount += 1;
        showMessage(`${file.name}: ${error.message}`, true);
      }

      renderQueue(queueItems);
    }

    uploadInput.value = "";
    if (errorCount === 0 && successCount > 0) {
      showMessage(
        `${successCount} ${successCount === 1 ? "document" : "documents"} uploaded and indexed successfully.`
      );
    }
    await fetchDocuments();
  }

  uploadInput.addEventListener("change", (event) => {
    uploadFiles(Array.from(event.target.files || []));
  });

  uploadSection.addEventListener("dragover", (event) => {
    event.preventDefault();
    uploadSection.classList.add("border-light-primary", "dark:border-dark-primary");
  });

  uploadSection.addEventListener("dragleave", () => {
    uploadSection.classList.remove("border-light-primary", "dark:border-dark-primary");
  });

  uploadSection.addEventListener("drop", (event) => {
    event.preventDefault();
    uploadSection.classList.remove("border-light-primary", "dark:border-dark-primary");
    uploadFiles(Array.from(event.dataTransfer?.files || []));
  });

  searchInput?.addEventListener("input", renderDocuments);
  filterSelect?.addEventListener("change", renderDocuments);
  sortSelect?.addEventListener("change", renderDocuments);

  populated.addEventListener("click", (event) => {
    const chatButton = event.target.closest("[data-chat-doc]");
    const deleteButton = event.target.closest("[data-delete]");
    const detailsButton = event.target.closest("[data-details]");

    if (chatButton) {
      const id = chatButton.dataset.chatDoc;
      setCurrentConversationId(null);
      setSelectedDocumentIds([id]);
      navigate("/chat");
      return;
    }

    if (deleteButton) {
      const id = deleteButton.dataset.delete;
      selectedDocument = allDocuments.find((doc) => doc.document_id === id);
      if (selectedDocument) deleteModal?.showModal();
      return;
    }

    if (detailsButton) {
      const id = detailsButton.dataset.details;
      detailsDocument = allDocuments.find((item) => item.document_id === id);
      if (detailsDocument && detailsModal) {
        detailsModal.querySelector("#details-modal-title").textContent =
          detailsDocument.filename;
        const chunking = detailsModal.querySelector("#details-chunking");
        const vectorStore = detailsModal.querySelector("#details-vector-store");
        const sparse = detailsModal.querySelector("#details-sparse-index");

        if (chunking) {
          chunking.textContent = `${detailsDocument.chunk_size ?? 500} chars / ${detailsDocument.chunk_overlap ?? 100} overlap`;
        }
        if (vectorStore) {
          vectorStore.textContent = `Qdrant (${detailsDocument.total_chunks ?? 0} chunks)`;
        }
        if (sparse) {
          sparse.textContent = `BM25 indexed (${formatSize(detailsDocument.file_size)})`;
        }
        detailsModal.showModal();
      }
    }
  });

  detailsStartChat?.addEventListener("click", (event) => {
    event.preventDefault();
    if (!detailsDocument) return;
    detailsModal?.close();
    setCurrentConversationId(null);
    setSelectedDocumentIds([detailsDocument.document_id]);
    navigate("/chat");
  });

  deleteConfirmButton?.addEventListener("click", async () => {
    if (!selectedDocument) return;
    const id = selectedDocument.document_id;

    deleteConfirmButton.disabled = true;
    deleteConfirmButton.textContent = "Deleting...";

    try {
      await apiRequest(`/documents/${encodeURIComponent(id)}`, {
        method: "DELETE",
      });

      // Prune from saved selected docs
      const selected = getSelectedDocumentIds();
      if (selected) {
        setSelectedDocumentIds(selected.filter((docId) => docId !== id));
      }

      deleteModal?.close();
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
  const loadingLabel = root.querySelector("#chat-loading-label");
  const titleEl = root.querySelector("#chat-conversation-title");
  const modelBadge = root.querySelector("#chat-model-badge");
  const selectorList = root.querySelector("#doc-selector-list");
  const chipsContainer = root.querySelector("#selected-doc-chips");
  const selectedCountEl = root.querySelector("#chat-selected-count");
  const selectAllBtn = root.querySelector("#btn-select-all-docs");
  const clearAllBtn = root.querySelector("#btn-clear-all-docs");
  const form = root.querySelector("#chat-form");
  const textarea = root.querySelector("#chat-input");
  const sendButton = root.querySelector("#chat-send-btn");
  const openInNewChatBtn = root.querySelector("#open-in-new-chat-btn");
  const openInNewChatLabel = root.querySelector("#open-in-new-chat-label");
  const chatActionToast = root.querySelector("#chat-action-toast");

  if (!form || !textarea || !emptyState || !activeState || !loadingState) {
    console.error("AI Chat elements could not be found.");
    return;
  }

  let cancelled = false;
  let isLoading = false;
  let isCloning = false;
  let chatSessionToken = 0;
  let toastTimer = null;
  let lastQuestion = "";
  const urlConvId = new URLSearchParams(window.location.search).get("conversation");
  let conversationId = urlConvId || getCurrentConversationId();
  if (urlConvId) setCurrentConversationId(urlConvId);
  let availableDocs = [];
  let selectedDocIds = [];
  let citationDisplay = "expanded";
  let showSources = true;

  function showChatToast(text, kind = "success") {
    if (!chatActionToast) return;
    const base =
      "fixed top-20 right-6 z-50 flex items-center gap-gutter-sm px-gutter-md py-gutter-sm rounded-md border shadow-md font-body text-label-md";
    const styles = {
      success:
        "bg-light-success-container dark:bg-dark-success-container text-light-on-success-container dark:text-dark-on-success-container border-light-success/30",
      error:
        "bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container border-light-error/30",
    };
    chatActionToast.className = `${base} ${styles[kind] || styles.success}`;
    chatActionToast.textContent = text;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      chatActionToast.classList.add("hidden");
    }, 3500);
  }

  function updateOpenInNewChatState() {
    if (!openInNewChatBtn) return;
    const canBranch =
      Boolean(conversationId) &&
      activeState.children.length > 0 &&
      !isLoading &&
      !isCloning;
    openInNewChatBtn.disabled = !canBranch;
    openInNewChatBtn.classList.toggle("opacity-50", !canBranch);
    openInNewChatBtn.classList.toggle("cursor-not-allowed", !canBranch);
    if (openInNewChatLabel) {
      openInNewChatLabel.textContent = isCloning
        ? "Creating..."
        : "Open in New Chat";
    }
  }

  function setView(view) {
    emptyState.classList.toggle("hidden", view !== "empty");
    activeState.classList.toggle("hidden", view !== "active");
    loadingState.classList.toggle("hidden", view !== "loading");
  }

  function setTitle(title) {
    if (titleEl) titleEl.textContent = title || "New chat";
  }

  function updateComposerDocSummary() {
    if (!selectedCountEl) return;
    const label =
      selectedDocIds.length === 0
        ? "General AI chat"
        : `${selectedDocIds.length} ${
            selectedDocIds.length === 1 ? "document" : "documents"
          } selected`;
    selectedCountEl.innerHTML = `
      <span class="material-symbols-outlined text-[15px] text-light-primary dark:text-dark-primary" aria-hidden="true">description</span>
      ${escapeHTML(label)}
    `;
  }

  function renderDocSelector() {
    if (selectorList) {
      selectorList.replaceChildren();
      if (!availableDocs.length) {
        selectorList.innerHTML =
          '<p class="px-gutter-xs py-2 font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">No documents uploaded yet. Upload files on the Documents page for RAG chat.</p>';
      } else {
        availableDocs.forEach((doc) => {
          const checked = selectedDocIds.includes(doc.document_id);
          const label = document.createElement("label");
          label.className =
            "flex items-center gap-gutter-sm px-gutter-xs py-1 rounded-sm hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container cursor-pointer";
          label.innerHTML = `
            <input type="checkbox" value="${escapeHTML(doc.document_id)}" ${
              checked ? "checked" : ""
            } class="rounded-sm border-light-outline-variant text-light-primary focus:ring-light-primary">
            <span class="font-body text-body-sm truncate">${escapeHTML(doc.filename)}</span>
          `;
          label.querySelector("input")?.addEventListener("change", (event) => {
            const id = doc.document_id;
            if (event.target.checked) {
              if (!selectedDocIds.includes(id)) selectedDocIds.push(id);
            } else {
              selectedDocIds = selectedDocIds.filter((item) => item !== id);
            }
            setSelectedDocumentIds(selectedDocIds);
            renderDocChips();
            updateComposerDocSummary();
          });
          selectorList.appendChild(label);
        });
      }
    }
    renderDocChips();
    updateComposerDocSummary();
  }

  function renderDocChips() {
    if (!chipsContainer) return;
    chipsContainer.innerHTML =
      '<span class="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mr-1">Sources active:</span>';

    const selectedDocs = availableDocs.filter((doc) =>
      selectedDocIds.includes(doc.document_id)
    );

    if (!selectedDocs.length) {
      const span = document.createElement("span");
      span.className =
        "font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant";
      span.textContent = availableDocs.length
        ? "General chat mode (no documents selected)"
        : "General chat mode (upload documents to enable RAG citations)";
      chipsContainer.appendChild(span);
      return;
    }

    selectedDocs.forEach((doc) => {
      const chip = document.createElement("span");
      chip.className =
        "inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface dark:text-dark-on-surface";
      chip.innerHTML = `
        <span class="material-symbols-outlined text-[14px] text-light-primary dark:text-dark-primary" aria-hidden="true">${getDocumentIcon(doc.filename)}</span>
        <span class="font-body text-label-sm max-w-[180px] truncate">${escapeHTML(doc.filename)}</span>
        <button type="button" aria-label="Remove ${escapeHTML(doc.filename)}" class="text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface">
          <span class="material-symbols-outlined text-[14px]">close</span>
        </button>
      `;
      chip.querySelector("button")?.addEventListener("click", () => {
        selectedDocIds = selectedDocIds.filter((id) => id !== doc.document_id);
        setSelectedDocumentIds(selectedDocIds);
        renderDocSelector();
      });
      chipsContainer.appendChild(chip);
    });
  }

  function buildSourcesMarkup(sources, panelId) {
    if (!showSources || !Array.isArray(sources) || sources.length === 0) {
      return "";
    }

    const isCollapsed = citationDisplay === "collapsed";
    const pagesOnly = citationDisplay === "pages_only";

    const cardsHtml = sources
      .map((source, index) => {
        const filename =
          typeof source === "string"
            ? source
            : source.file_name ||
              source.filename ||
              source.source ||
              source.metadata?.file_name ||
              `Source ${index + 1}`;
        const docId =
          typeof source === "object"
            ? source.document_id || source.metadata?.document_id
            : null;
        const page =
          typeof source === "object"
            ? source.page ?? source.metadata?.page
            : null;
        const score =
          typeof source === "object" &&
          source.rerank_score !== null &&
          source.rerank_score !== undefined
            ? Number(source.rerank_score)
            : null;
        const snippet =
          typeof source === "object"
            ? source.content || source.page_content || source.snippet || ""
            : "";

        const metaParts = [];
        if (
          page !== null &&
          page !== undefined &&
          String(page).trim() !== "" &&
          String(page).trim().toLowerCase() !== "unknown"
        ) {
          metaParts.push(`Page ${page}`);
        }
        if (!pagesOnly && score !== null && !Number.isNaN(score)) {
          metaParts.push(`Relevance ${score.toFixed(2)}`);
        }

        const openLink = docId
          ? `<a href="${API_BASE}/documents/${encodeURIComponent(docId)}/file" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 px-2 py-0.5 rounded-sm bg-light-surface-container-lowest dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant text-light-primary dark:text-dark-primary hover:border-light-primary dark:hover:border-dark-primary font-body text-label-sm">Open source</a>`
          : "";

        return `
          <article class="bg-light-surface-container-low dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant rounded-md p-gutter-md flex flex-col gap-gutter-xs">
            <header class="flex flex-wrap items-center justify-between gap-gutter-sm">
              <div class="flex items-center gap-gutter-xs min-w-0">
                <span class="material-symbols-outlined text-[16px] text-light-primary dark:text-dark-primary" aria-hidden="true">${getDocumentIcon(filename)}</span>
                <h4 class="font-body text-title-sm text-light-on-surface dark:text-dark-on-surface truncate">[Source ${index + 1}] ${escapeHTML(filename)}</h4>
              </div>
              <div class="flex items-center gap-gutter-sm">
                ${
                  metaParts.length
                    ? `<span class="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${escapeHTML(metaParts.join(" • "))}</span>`
                    : ""
                }
                ${openLink}
              </div>
            </header>
            ${
              !pagesOnly && snippet
                ? `<p class="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant whitespace-pre-wrap">${escapeHTML(String(snippet).slice(0, 420))}</p>`
                : ""
            }
          </article>
        `;
      })
      .join("");

    return `
      <div class="flex items-center justify-end pt-gutter-sm border-t border-light-outline-variant/60 dark:border-dark-outline-variant/60">
        <button type="button" data-toggle-sources="${panelId}" class="inline-flex items-center gap-gutter-xs px-gutter-sm py-1 rounded-DEFAULT bg-light-surface-container-low dark:bg-dark-surface-container text-light-primary dark:text-dark-primary hover:bg-light-secondary-container dark:hover:bg-dark-secondary-container transition-colors duration-state-change">
          <span class="material-symbols-outlined text-[16px]" aria-hidden="true">menu_book</span>
          <span class="font-body text-label-md">${sources.length} ${sources.length === 1 ? "source" : "sources"} cited</span>
          <span data-chevron class="material-symbols-outlined text-[16px]">${isCollapsed ? "expand_more" : "expand_less"}</span>
        </button>
      </div>
      <div id="${panelId}" class="${isCollapsed ? "hidden " : ""}grid grid-cols-1 gap-gutter-sm pt-gutter-xs">
        ${cardsHtml}
      </div>
    `;
  }

  let messageSeq = 0;

  function addMessage(role, content, options = {}) {
    const {
      sources = [],
      timestamp = null,
      questionForRegen = "",
      mode = null,
    } = options;

    if (role === "user") {
      lastQuestion = content;
      const wrapper = document.createElement("div");
      wrapper.className = "flex flex-col items-end gap-gutter-xs";
      wrapper.innerHTML = `
        <div class="max-w-xl rounded-lg rounded-br-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary px-gutter-md py-gutter-sm">
          <p class="font-body text-body-md text-pretty whitespace-pre-wrap break-words">${escapeHTML(content)}</p>
        </div>
        <span class="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${escapeHTML(formatTimeOnly(timestamp))}</span>
      `;
      activeState.appendChild(wrapper);
      return wrapper;
    }

    messageSeq += 1;
    const panelId = `sources-panel-${messageSeq}`;
    const article = document.createElement("article");
    article.className =
      "bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-md";

    const sourcesHtml = buildSourcesMarkup(sources, panelId);

    const effectiveMode =
      mode || (Array.isArray(sources) && sources.length > 0 ? "rag" : null);
    let modeBadgeHtml = "";
    if (effectiveMode === "rag") {
      modeBadgeHtml =
        '<span class="px-2 py-0.5 rounded-full bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container font-body text-[11px] font-medium">From documents</span>';
    } else if (effectiveMode === "general") {
      modeBadgeHtml =
        '<span class="px-2 py-0.5 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container border border-light-outline-variant/60 dark:border-dark-outline-variant/60 text-light-on-surface-variant dark:text-dark-on-surface-variant font-body text-[11px] font-medium">General knowledge</span>';
    }

    article.innerHTML = `
      <header class="flex items-center justify-between gap-gutter-sm">
        <div class="flex flex-wrap items-center gap-gutter-sm">
          <span class="w-7 h-7 rounded-DEFAULT bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container flex items-center justify-center">
            <span class="material-symbols-outlined text-[16px]" aria-hidden="true">auto_awesome</span>
          </span>
          <span class="font-body text-title-sm text-light-on-surface dark:text-dark-on-surface">AI Knowledge Assistant</span>
          ${modeBadgeHtml}
          <span class="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums">${escapeHTML(formatTimeOnly(timestamp))}</span>
        </div>
        <div class="flex items-center gap-gutter-xs">
          <button type="button" data-copy-btn aria-label="Copy answer" title="Copy answer" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT text-light-on-surface-variant dark:text-dark-on-surface-variant hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container">
            <span class="material-symbols-outlined text-[18px]">content_copy</span>
          </button>
          <button type="button" data-regen-btn aria-label="Regenerate response" title="Regenerate response" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT text-light-on-surface-variant dark:text-dark-on-surface-variant hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container">
            <span class="material-symbols-outlined text-[18px]">refresh</span>
          </button>
          <button type="button" data-export-btn aria-label="Export answer as PDF" title="Export answer as PDF" class="inline-flex items-center justify-center w-8 h-8 rounded-DEFAULT text-light-on-surface-variant dark:text-dark-on-surface-variant hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container">
            <span class="material-symbols-outlined text-[18px]">download</span>
          </button>
        </div>
      </header>
      <div class="flex flex-col gap-gutter-sm text-light-on-surface dark:text-dark-on-surface break-words">
        ${renderFormattedAnswer(content)}
      </div>
      ${sourcesHtml}
    `;

    const copyBtn = article.querySelector("[data-copy-btn]");
    copyBtn?.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(content);
        const icon = copyBtn.querySelector("span");
        if (icon) {
          icon.textContent = "check";
          setTimeout(() => {
            icon.textContent = "content_copy";
          }, 1500);
        }
      } catch {
        // clipboard unavailable
      }
    });

    article.querySelector("[data-regen-btn]")?.addEventListener("click", () => {
      const q = questionForRegen || lastQuestion;
      if (q && !isLoading) sendMessage(q);
    });

    article.querySelector("[data-export-btn]")?.addEventListener("click", () => {
      window.triggerPdfExport();
    });

    const toggleBtn = article.querySelector("[data-toggle-sources]");
    toggleBtn?.addEventListener("click", () => {
      const target = article.querySelector(`#${panelId}`);
      const chevron = toggleBtn.querySelector("[data-chevron]");
      if (!target) return;
      const isHidden = target.classList.toggle("hidden");
      if (chevron) chevron.textContent = isHidden ? "expand_more" : "expand_less";
    });

    activeState.appendChild(article);
    return article;
  }

  function resetToNewChat() {
    chatSessionToken += 1;
    conversationId = null;
    isLoading = false;
    isCloning = false;
    lastQuestion = "";
    setCurrentConversationId(null);
    if (window.location.search) {
      window.history.replaceState({}, "", window.location.pathname);
    }
    activeState.replaceChildren();
    loadingState.classList.add("hidden");
    root.querySelector("#doc-selector-menu")?.classList.add("hidden");
    clearTimeout(toastTimer);
    chatActionToast?.classList.add("hidden");
    setTitle("New chat");
    setView("empty");
    textarea.disabled = false;
    if (sendButton) sendButton.disabled = false;
    textarea.value = "";
    textarea.focus();
    updateOpenInNewChatState();
    window.dispatchEvent(new CustomEvent("aka:refresh-sidebar"));
  }

  function renderConversationMessages(messages = []) {
    activeState.replaceChildren();
    let prevUserQ = "";
    messages.forEach((msg) => {
      if (msg.role === "user") {
        prevUserQ = msg.content || "";
        addMessage("user", prevUserQ, { timestamp: msg.created_at });
      } else {
        let parsedSources = [];
        if (msg.sources) {
          try {
            parsedSources =
              typeof msg.sources === "string"
                ? JSON.parse(msg.sources)
                : msg.sources;
          } catch {
            parsedSources = [];
          }
        }
        addMessage("assistant", msg.content || "", {
          sources: Array.isArray(parsedSources) ? parsedSources : [],
          timestamp: msg.created_at,
          questionForRegen: prevUserQ,
        });
      }
    });
    setView(messages.length ? "active" : "empty");
  }

  async function loadConversation(id) {
    if (!id) {
      resetToNewChat();
      return;
    }

    const myToken = ++chatSessionToken;
    try {
      const data = await apiRequest(`/conversations/${encodeURIComponent(id)}`);
      if (cancelled || myToken !== chatSessionToken) return;
      conversationId = data.conversation?.id || id;
      setCurrentConversationId(conversationId);
      setTitle(data.conversation?.title || "Conversation");
      renderConversationMessages(data.messages || []);
      updateOpenInNewChatState();
      window.dispatchEvent(new CustomEvent("aka:refresh-sidebar"));
      window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
    } catch (error) {
      if (cancelled || myToken !== chatSessionToken) return;
      console.error("Could not load conversation:", error);
      resetToNewChat();
    }
  }

  async function handleOpenInNewChat() {
    if (!conversationId || isLoading || isCloning || activeState.children.length === 0) {
      return;
    }

    const sourceId = conversationId;
    const myToken = chatSessionToken;
    isCloning = true;
    updateOpenInNewChatState();

    // Keep the existing chat open and completely unchanged until cloning succeeds
    try {
      const data = await apiRequest(
        `/conversations/${encodeURIComponent(sourceId)}/open-in-new-chat`,
        {
          method: "POST",
          body: JSON.stringify({}),
        }
      );

      if (cancelled || myToken !== chatSessionToken) return;
      if (!data?.conversation_id) {
        throw new Error("Server did not return a new conversation ID.");
      }

      conversationId = data.conversation_id;
      setCurrentConversationId(conversationId);
      setTitle(data.conversation?.title || "Conversation (Copy)");
      renderConversationMessages(data.messages || []);

      window.dispatchEvent(new CustomEvent("aka:refresh-sidebar"));
      showChatToast(
        "Opened in a new chat. Your original conversation is preserved.",
        "success"
      );
      textarea.focus();
      window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
    } catch (error) {
      if (cancelled || myToken !== chatSessionToken) return;
      console.error("Open in New Chat failed:", error);
      showChatToast(
        `Could not open in a new chat: ${error.message}`,
        "error"
      );
    } finally {
      if (!cancelled && myToken === chatSessionToken) {
        isCloning = false;
        updateOpenInNewChatState();
      }
    }
  }

  async function sendMessage(rawQuestion) {
    const question = rawQuestion.trim();
    if (!question || isLoading) return;

    const myToken = chatSessionToken;
    isLoading = true;
    lastQuestion = question;
    textarea.value = "";
    textarea.disabled = true;
    if (sendButton) sendButton.disabled = true;
    updateOpenInNewChatState();

    const wasEmpty = activeState.children.length === 0;
    setView("active");
    addMessage("user", question);

    if (loadingLabel) {
      loadingLabel.textContent = "Thinking...";
    }
    loadingState.classList.remove("hidden");
    window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });

    try {
      const payload = {
        question,
        document_ids: selectedDocIds,
      };
      if (conversationId) {
        payload.conversation_id = conversationId;
      }

      const data = await apiRequest("/chat/", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      if (cancelled || myToken !== chatSessionToken) return;

      if (data.conversation_id) {
        conversationId = data.conversation_id;
        setCurrentConversationId(conversationId);
      }
      if (data.conversation_title && (wasEmpty || titleEl?.textContent === "New chat")) {
        setTitle(data.conversation_title);
      }
      if (data.model && modelBadge) {
        modelBadge.textContent = data.model;
      }

      loadingState.classList.add("hidden");
      addMessage("assistant", data.answer || "No answer returned.", {
        sources: data.sources || [],
        questionForRegen: question,
        mode: data.mode || null,
      });

      window.dispatchEvent(new CustomEvent("aka:refresh-sidebar"));
    } catch (error) {
      if (cancelled || myToken !== chatSessionToken) return;
      loadingState.classList.add("hidden");
      const errorBox = document.createElement("div");
      errorBox.className =
        "p-4 rounded-lg border border-light-error/40 bg-light-error-container/40 dark:bg-dark-error-container/40 text-sm text-light-error dark:text-dark-error";
      errorBox.textContent = `Error: ${error.message}`;
      activeState.appendChild(errorBox);
      console.error("Chat API error:", error);
    } finally {
      if (!cancelled && myToken === chatSessionToken) {
        isLoading = false;
        textarea.disabled = false;
        if (sendButton) sendButton.disabled = false;
        updateOpenInNewChatState();
        textarea.focus();
        window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
      }
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    sendMessage(textarea.value);
  });

  textarea.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  emptyState.querySelectorAll("button[data-prompt]").forEach((button) => {
    button.addEventListener("click", () => {
      const prompt = button.dataset.prompt || "";
      if (!prompt) return;
      textarea.value = prompt;
      textarea.focus();
    });
  });

  openInNewChatBtn?.addEventListener("click", handleOpenInNewChat);

  selectAllBtn?.addEventListener("click", () => {
    selectedDocIds = availableDocs.map((doc) => doc.document_id);
    setSelectedDocumentIds(selectedDocIds);
    renderDocSelector();
  });

  clearAllBtn?.addEventListener("click", () => {
    selectedDocIds = [];
    setSelectedDocumentIds(selectedDocIds);
    renderDocSelector();
  });

  // Close doc selector when clicking outside
  const onDocClick = (event) => {
    const menu = root.querySelector("#doc-selector-menu");
    const trigger = root.querySelector("#doc-selector-trigger");
    if (!menu || menu.classList.contains("hidden")) return;
    if (!menu.contains(event.target) && !trigger?.contains(event.target)) {
      menu.classList.add("hidden");
    }
  };
  document.addEventListener("click", onDocClick);

  const onNewChat = () => resetToNewChat();
  const onLoadChat = (event) => loadConversation(event.detail);
  window.addEventListener(NEW_CHAT_EVENT, onNewChat);
  window.addEventListener("aka:load-chat", onLoadChat);

  // Load settings, runtime model info, and documents in parallel
  Promise.allSettled([
    apiRequest("/settings/"),
    apiRequest("/settings/info"),
    apiRequest("/documents/"),
  ]).then(([settingsRes, infoRes, docsRes]) => {
    if (cancelled) return;
    if (settingsRes.status === "fulfilled") {
      const s = settingsRes.value?.settings || {};
      showSources = s.show_sources !== false && String(s.show_sources).toLowerCase() !== "false";
      citationDisplay = s.citation_display || "expanded";
    }
    if (infoRes.status === "fulfilled" && modelBadge) {
      const info = infoRes.value?.info || {};
      modelBadge.textContent = info.model || "Not configured";
    }
    if (docsRes.status === "fulfilled") {
      availableDocs = docsRes.value?.documents || [];
      const savedIds = getSelectedDocumentIds();
      const validIds = new Set(availableDocs.map((d) => d.document_id));
      if (savedIds === null) {
        selectedDocIds = availableDocs.map((d) => d.document_id);
      } else {
        selectedDocIds = savedIds.filter((id) => validIds.has(id));
        setSelectedDocumentIds(selectedDocIds);
      }
      renderDocSelector();
    } else if (selectorList) {
      selectorList.innerHTML =
        '<p class="px-gutter-xs py-2 font-body text-body-sm text-light-error dark:text-dark-error">Unable to load documents.</p>';
    }

    if (chatSessionToken !== 0) {
      return;
    }

    if (conversationId) {
      loadConversation(conversationId);
    } else {
      setTitle("New chat");
      setView("empty");
      updateOpenInNewChatState();
    }
  });

  // Ensure clicking "New chat" inside other areas works cleanly
  root.querySelectorAll('a[href="/chat"]').forEach((link) => {
    if (link.textContent.toLowerCase().includes("new chat")) {
      link.addEventListener("click", () => {
        // Handled globally by internal click handler -> NEW_CHAT_EVENT
      });
    }
  });

  return () => {
    cancelled = true;
    clearTimeout(toastTimer);
    document.removeEventListener("click", onDocClick);
    window.removeEventListener(NEW_CHAT_EVENT, onNewChat);
    window.removeEventListener("aka:load-chat", onLoadChat);
  };
}

// ==========================================
// CHAT HISTORY PAGE
// ==========================================

function initializeHistoryPage(root, navigate, initialQuery = "") {
  const listContainer = root.querySelector("#history-list");
  const mainSearchInput = root.querySelector("#history-search-input");
  const sidebarSearch = root.querySelector('#app-sidebar input[type="search"]');
  const headerSearch = root.querySelector('header input[type="search"]');
  const renameModal = root.querySelector("#rename-modal");
  const renameInput = root.querySelector("#rename-input");
  const renameSave = root.querySelector("#rename-save-btn");
  const deleteModal = root.querySelector("#delete-chat-modal");
  const deleteConfirm = root.querySelector("#delete-chat-confirm-btn");

  if (!listContainer) {
    console.error("History list container not found.");
    return;
  }

  let conversations = [];
  let selectedConversation = null;

  if (mainSearchInput && initialQuery) {
    mainSearchInput.value = initialQuery;
  }

  function getSearchTerm() {
    return (
      mainSearchInput?.value ||
      headerSearch?.value ||
      sidebarSearch?.value ||
      ""
    )
      .trim()
      .toLowerCase();
  }

  function render() {
    const term = getSearchTerm();
    const filtered = conversations.filter((chat) => {
      const docsText = Array.isArray(chat.documents) ? chat.documents.join(" ") : "";
      return `${chat.title || ""} ${chat.last_message || ""} ${docsText}`
        .toLowerCase()
        .includes(term);
    });

    listContainer.replaceChildren();

    if (!filtered.length) {
      const empty = document.createElement("p");
      empty.className =
        "p-8 text-center font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant rounded-lg";
      empty.textContent = conversations.length
        ? "No matching conversations found."
        : "No conversations yet. Start a new chat to see it here.";
      listContainer.appendChild(empty);
      return;
    }

    filtered.forEach((chat) => {
      const title = escapeHTML(chat.title || "Untitled conversation");
      const id = escapeHTML(chat.id);
      const when = formatRelativeTime(chat.updated_at || chat.created_at);
      const msgCount = Number(chat.message_count ?? 0);
      const docs = Array.isArray(chat.documents) ? chat.documents : [];
      const snippet = chat.last_message
        ? escapeHTML(String(chat.last_message).slice(0, 220))
        : "";

      const visibleDocs = docs.slice(0, 2);
      const extraDocs = docs.length - visibleDocs.length;
      const docChipsHtml = [
        ...visibleDocs.map(
          (name) =>
            `<span class="px-2 py-0.5 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container text-light-on-surface-variant dark:text-dark-on-surface-variant font-body text-label-sm">${escapeHTML(name)}</span>`
        ),
        ...(extraDocs > 0
          ? [
              `<span class="px-2 py-0.5 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container text-light-on-surface-variant dark:text-dark-on-surface-variant font-body text-label-sm">+${extraDocs} more</span>`,
            ]
          : []),
      ].join("");

      const card = document.createElement("article");
      card.className =
        "bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-sm";
      card.innerHTML = `
        <header class="flex flex-wrap items-start justify-between gap-gutter-sm">
          <div class="flex flex-col gap-1 min-w-0">
            <a href="/chat" data-open-chat="${id}" class="font-headline text-title-md text-light-on-surface dark:text-dark-on-surface hover:text-light-primary dark:hover:text-dark-primary transition-colors break-words">${title}</a>
            ${docChipsHtml ? `<div class="flex flex-wrap items-center gap-gutter-xs">${docChipsHtml}</div>` : ""}
          </div>
          <span class="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant tabular-nums shrink-0">${escapeHTML(when)} • ${msgCount} ${msgCount === 1 ? "message" : "messages"}</span>
        </header>
        ${
          snippet
            ? `<p class="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant line-clamp-2">${snippet}</p>`
            : ""
        }
        <footer class="flex items-center justify-end gap-gutter-sm pt-gutter-sm border-t border-light-outline-variant/60 dark:border-dark-outline-variant/60">
          <button type="button" data-rename="${id}" class="px-gutter-sm py-1 rounded-DEFAULT text-light-on-surface-variant dark:text-dark-on-surface-variant hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container font-body text-label-md">Rename</button>
          <button type="button" data-delete-chat="${id}" class="px-gutter-sm py-1 rounded-DEFAULT text-light-error dark:text-dark-error hover:bg-light-error-container/40 dark:hover:bg-dark-error-container/40 font-body text-label-md">Delete</button>
          <a href="/chat" data-open-chat="${id}" class="inline-flex items-center gap-1 px-gutter-md py-1 rounded-DEFAULT bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container font-body text-label-md">Open conversation</a>
        </footer>
      `;
      listContainer.appendChild(card);
    });
  }

  async function fetchConversations() {
    try {
      const data = await apiRequest("/conversations/");
      conversations = data.conversations || [];
      render();
      window.dispatchEvent(new CustomEvent("aka:refresh-sidebar"));
    } catch (error) {
      console.error(error);
      listContainer.innerHTML =
        '<p class="p-8 text-center font-body text-body-sm text-light-error dark:text-dark-error">Unable to load conversation history. Check whether the backend is running.</p>';
    }
  }

  const onSearch = () => render();
  mainSearchInput?.addEventListener("input", onSearch);
  headerSearch?.addEventListener("input", onSearch);

  listContainer.addEventListener("click", (event) => {
    const openButton = event.target.closest("[data-open-chat]");
    const renameButton = event.target.closest("[data-rename]");
    const deleteButton = event.target.closest("[data-delete-chat]");

    if (openButton) {
      event.preventDefault();
      setCurrentConversationId(openButton.dataset.openChat);
      navigate("/chat");
      return;
    }

    if (renameButton) {
      selectedConversation = conversations.find(
        (chat) => String(chat.id) === renameButton.dataset.rename
      );
      if (!selectedConversation || !renameModal) return;
      if (renameInput) renameInput.value = selectedConversation.title || "";
      renameModal.showModal();
      renameInput?.focus();
      return;
    }

    if (deleteButton) {
      selectedConversation = conversations.find(
        (chat) => String(chat.id) === deleteButton.dataset.deleteChat
      );
      if (selectedConversation) deleteModal?.showModal();
    }
  });

  async function submitRename() {
    if (!selectedConversation || !renameInput) return;
    const title = renameInput.value.trim();
    if (!title) {
      renameInput.focus();
      return;
    }

    if (renameSave) renameSave.disabled = true;
    try {
      await apiRequest(
        `/conversations/${encodeURIComponent(selectedConversation.id)}`,
        {
          method: "PATCH",
          body: JSON.stringify({ title }),
        }
      );
      renameModal?.close();
      selectedConversation = null;
      await fetchConversations();
    } catch (error) {
      console.error("Rename failed:", error);
      listContainer.insertAdjacentHTML(
        "afterbegin",
        `<p class="p-3 rounded-md bg-light-error-container text-light-on-error-container text-body-sm">${escapeHTML(error.message)}</p>`
      );
    } finally {
      if (renameSave) renameSave.disabled = false;
    }
  }

  renameSave?.addEventListener("click", submitRename);
  renameInput?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      submitRename();
    }
  });

  deleteConfirm?.addEventListener("click", async () => {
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
      deleteModal?.close();
      selectedConversation = null;
      await fetchConversations();
    } catch (error) {
      console.error("Delete failed:", error);
    } finally {
      deleteConfirm.disabled = false;
    }
  });

  fetchConversations();

  return () => {
    mainSearchInput?.removeEventListener("input", onSearch);
    headerSearch?.removeEventListener("input", onSearch);
  };
}

// ==========================================
// SETTINGS PAGE
// ==========================================

function initializeSettingsPage(root) {
  const themeButtons = Array.from(root.querySelectorAll("[data-theme-option]"));
  const answerStyleSelect = root.querySelector("#settings-answer-style");
  const citationSelect = root.querySelector("#settings-citation-display");
  const modelStackEl = root.querySelector("#settings-model-stack");
  const connectionBadgeEl = root.querySelector("#settings-connection-badge");
  const docsSummaryEl = root.querySelector("#settings-docs-summary");
  const chatsSummaryEl = root.querySelector("#settings-chats-summary");
  const clearModal = root.querySelector("#clear-history-modal");
  const clearModalSummary = root.querySelector("#settings-clear-modal-summary");
  const clearConfirmBtn = root.querySelector("#clear-history-confirm-btn");
  const toast = root.querySelector("#settings-toast");

  let currentSettings = {
    theme: getStoredTheme(),
    language: "en",
    streaming: true,
    save_chat_history: true,
    show_sources: true,
    answer_style: "balanced",
    citation_display: "expanded",
  };
  let toastTimer = null;

  function notify(text, kind = "success") {
    showInlineBanner(toast, text, kind);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      if (toast) toast.classList.add("hidden");
    }, 3500);
  }

  function updateThemeSelection(theme) {
    themeButtons.forEach((button) => {
      const isActive = button.dataset.themeOption === theme;
      const icon = button.querySelector(".material-symbols-outlined");

      button.classList.toggle("border-light-primary", isActive);
      button.classList.toggle("dark:border-dark-primary", isActive);
      button.classList.toggle("bg-light-surface-container-low/50", isActive);
      button.classList.toggle("border-light-outline-variant", !isActive);
      button.classList.toggle("dark:border-dark-outline-variant", !isActive);
      button.classList.toggle("bg-light-surface-container-lowest", !isActive);
      button.setAttribute("aria-pressed", String(isActive));

      if (icon) {
        icon.classList.toggle("text-light-primary", isActive);
        icon.classList.toggle("dark:text-dark-primary", isActive);
        icon.classList.toggle("text-light-on-surface-variant", !isActive);
        icon.classList.toggle("dark:text-dark-on-surface-variant", !isActive);
      }
    });
  }

  async function saveSettings(changes, successMsg = "Settings saved.") {
    try {
      const data = await apiRequest("/settings/", {
        method: "PUT",
        body: JSON.stringify(changes),
      });
      currentSettings = {
        ...currentSettings,
        ...(data.settings || changes),
      };
      notify(successMsg, "success");
    } catch (error) {
      console.error("Settings save failed:", error);
      notify(`Could not save settings: ${error.message}`, "error");
    }
  }

  function updateCounts(totalDocs, totalPages, totalChats) {
    if (docsSummaryEl) {
      docsSummaryEl.textContent = `${totalDocs} ${
        totalDocs === 1 ? "document" : "documents"
      } currently indexed across ${totalPages} ${
        totalPages === 1 ? "page" : "pages"
      }.`;
    }
    if (chatsSummaryEl) {
      chatsSummaryEl.textContent = `Permanently remove all ${totalChats} saved ${
        totalChats === 1 ? "chat session" : "chat sessions"
      }. Documents remain intact.`;
    }
    if (clearModalSummary) {
      clearModalSummary.textContent = `All ${totalChats} ${
        totalChats === 1 ? "conversation" : "conversations"
      } will be permanently deleted. Documents remain intact. This action cannot be undone.`;
    }
  }

  async function loadSettings() {
    const [settingsRes, infoRes, statsRes] = await Promise.allSettled([
      apiRequest("/settings/"),
      apiRequest("/settings/info"),
      apiRequest("/dashboard/stats"),
    ]);

    if (settingsRes.status === "fulfilled") {
      currentSettings = {
        ...currentSettings,
        ...(settingsRes.value?.settings || {}),
      };
      window.applyTheme(currentSettings.theme || "system", { persist: false });
      updateThemeSelection(currentSettings.theme || "system");

      if (answerStyleSelect && currentSettings.answer_style) {
        answerStyleSelect.value = currentSettings.answer_style;
      }
      if (citationSelect && currentSettings.citation_display) {
        citationSelect.value = currentSettings.citation_display;
      }
    } else {
      updateThemeSelection(getStoredTheme());
      notify("Unable to load settings from backend.", "error");
    }

    if (infoRes.status === "fulfilled") {
      const info = infoRes.value?.info || {};
      if (modelStackEl) {
        modelStackEl.textContent = `${info.model || "Model not set"} • ${
          info.retrieval_pipeline || "BM25 + Qdrant + RRF + Reranker"
        }`;
      }
      if (connectionBadgeEl) {
        if (info.groq_configured) {
          connectionBadgeEl.textContent = "Connected";
          connectionBadgeEl.className =
            "px-2.5 py-0.5 rounded-full bg-light-success-container dark:bg-dark-success-container text-light-on-success-container dark:text-dark-on-success-container font-body text-label-sm self-start sm:self-center";
        } else {
          connectionBadgeEl.textContent = "API key missing";
          connectionBadgeEl.className =
            "px-2.5 py-0.5 rounded-full bg-light-warning-container dark:bg-dark-warning-container text-light-on-warning-container dark:text-dark-on-warning-container font-body text-label-sm self-start sm:self-center";
        }
      }
    } else if (modelStackEl && connectionBadgeEl) {
      modelStackEl.textContent = "Backend unavailable.";
      connectionBadgeEl.textContent = "Offline";
      connectionBadgeEl.className =
        "px-2.5 py-0.5 rounded-full bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container font-body text-label-sm self-start sm:self-center";
    }

    if (statsRes.status === "fulfilled") {
      const stats = statsRes.value?.stats || {};
      updateCounts(
        Number(stats.total_documents ?? 0),
        Number(stats.total_pages ?? 0),
        Number(stats.total_chats ?? 0)
      );
    } else {
      if (docsSummaryEl) docsSummaryEl.textContent = "Unable to load document stats.";
      if (chatsSummaryEl) chatsSummaryEl.textContent = "Unable to load conversation stats.";
    }
  }

  themeButtons.forEach((button) => {
    button.addEventListener("click", async () => {
      const theme = button.dataset.themeOption;
      if (!theme) return;
      window.applyTheme(theme, { persist: false });
      updateThemeSelection(theme);
      await saveSettings({ theme }, `Theme updated to ${theme}.`);
    });
  });

  answerStyleSelect?.addEventListener("change", async () => {
    await saveSettings(
      { answer_style: answerStyleSelect.value },
      "Answer style updated."
    );
  });

  citationSelect?.addEventListener("change", async () => {
    await saveSettings(
      {
        citation_display: citationSelect.value,
        show_sources: true,
      },
      "Citation preference updated."
    );
  });

  clearConfirmBtn?.addEventListener("click", async () => {
    const originalText = clearConfirmBtn.textContent;
    clearConfirmBtn.disabled = true;
    clearConfirmBtn.textContent = "Clearing...";

    try {
      await apiRequest("/conversations/", { method: "DELETE" });
      setCurrentConversationId(null);
      clearModal?.close();

      // Refresh counts from backend
      const statsData = await apiRequest("/dashboard/stats");
      const stats = statsData.stats || {};
      updateCounts(
        Number(stats.total_documents ?? 0),
        Number(stats.total_pages ?? 0),
        Number(stats.total_chats ?? 0)
      );

      window.dispatchEvent(new CustomEvent("aka:refresh-sidebar"));
      notify("Conversation history cleared successfully.", "success");
    } catch (error) {
      notify(`Could not clear conversations: ${error.message}`, "error");
    } finally {
      clearConfirmBtn.disabled = false;
      clearConfirmBtn.textContent = originalText;
    }
  });

  loadSettings();

  return () => clearTimeout(toastTimer);
}

// ==========================================
// GLOBAL UI HELPERS
// ==========================================

window.applyTheme = (mode, options = {}) => {
  const { persist = false } = options;
  const normalized = ["light", "dark", "system"].includes(mode) ? mode : "system";
  const dark =
    normalized === "dark" ||
    (normalized === "system" &&
      window.matchMedia?.("(prefers-color-scheme: dark)").matches);

  document.documentElement.classList.toggle("dark", !!dark);

  try {
    localStorage.setItem(THEME_KEY, normalized);
  } catch {
    // ignore storage errors
  }

  document.querySelectorAll("#theme-icon").forEach((el) => {
    el.textContent = dark ? "light_mode" : "dark_mode";
  });

  if (persist) {
    apiRequest("/settings/", {
      method: "PUT",
      body: JSON.stringify({ theme: normalized }),
    }).catch(() => {});
  }
};

window.toggleTheme = () => {
  const dark = !document.documentElement.classList.contains("dark");
  const next = dark ? "dark" : "light";
  window.applyTheme(next, { persist: true });

  // Sync active theme button border, icon, and aria-pressed if on Settings page
  document.querySelectorAll("[data-theme-option]").forEach((button) => {
    const isActive = button.dataset.themeOption === next;
    const icon = button.querySelector(".material-symbols-outlined");
    button.classList.toggle("border-light-primary", isActive);
    button.classList.toggle("dark:border-dark-primary", isActive);
    button.classList.toggle("bg-light-surface-container-low/50", isActive);
    button.classList.toggle("border-light-outline-variant", !isActive);
    button.classList.toggle("dark:border-dark-outline-variant", !isActive);
    button.classList.toggle("bg-light-surface-container-lowest", !isActive);
    button.setAttribute("aria-pressed", String(isActive));
    if (icon) {
      icon.classList.toggle("text-light-primary", isActive);
      icon.classList.toggle("dark:text-dark-primary", isActive);
      icon.classList.toggle("text-light-on-surface-variant", !isActive);
      icon.classList.toggle("dark:text-dark-on-surface-variant", !isActive);
    }
  });
};

window.toggleMobileDrawer = (open) => {
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("mobile-drawer-backdrop");
  if (!sidebar || !backdrop) return;
  sidebar.classList.toggle("-translate-x-full", !open);
  backdrop.classList.toggle("hidden", !open);
};

window.toggleDesktopSidebar = () => {
  document.getElementById("app-sidebar")?.classList.toggle("lg:hidden");
};

window.toggleDocSelector = () => {
  document.getElementById("doc-selector-menu")?.classList.toggle("hidden");
};

window.selectAllDocs = () => {
  document
    .querySelectorAll('#doc-selector-menu input[type="checkbox"]')
    .forEach((el) => {
      el.checked = true;
    });
};

window.triggerPdfExport = () => {
  const toast = document.getElementById("export-toast");
  if (toast) {
    toast.classList.remove("hidden");
    setTimeout(() => toast.classList.add("hidden"), 2800);
  }
  window.print();
};

// Keep system theme synced live when OS preference changes
if (typeof window !== "undefined" && window.matchMedia) {
  const mq = window.matchMedia("(prefers-color-scheme: dark)");
  mq.addEventListener?.("change", () => {
    if (getStoredTheme() === "system") {
      window.applyTheme("system", { persist: false });
    }
  });
}
