import TurnstileWidget from "./TurnstileWidget";
import useDialogFocus from "../hooks/useDialogFocus";
// frontend/src/components/AdminDashboard.jsx

import { useState, useEffect, useRef } from "react";
import {
  AnimatePresence,
  LayoutGroup,
  motion,
} from "framer-motion";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  Award,
  BrainCircuit,
  BriefcaseBusiness,
  Check,
  Download,
  FolderGit2,
  Layers,
  Loader2,
  LogOut,
  Moon,
  Phone,
  Save,
  Sun,
  Trash2,
  UserRound,
  X,
} from "lucide-react";
import AdminTelemetry from "./AdminTelemetry";
import JsonEditor from "./JsonEditor";
import useContentStore, { CONTENT_FILE, RAG_FILE } from "../hooks/useContentStore";
import { adminFetch, downloadJson, providerName } from "../utils/adminApi";
import { EASE_OUT, SPRING_INDICATOR } from "../utils/motion";

// Navegação única do console: telemetria, cada seção do portfólio e a base RAG
const ADMIN_SECTIONS = [
  { id: "stats", label: "Telemetria & Logs", icon: Activity },
  { id: "hero", label: "Apresentação", icon: UserRound },
  { id: "skills", label: "Habilidades", icon: Layers },
  { id: "exp", label: "Experiências", icon: BriefcaseBusiness, counted: true },
  { id: "proj", label: "Projetos", icon: FolderGit2, counted: true },
  { id: "cert", label: "Certificações", icon: Award, counted: true },
  { id: "contact", label: "Contatos", icon: Phone },
  { id: "rag", label: "Base Factual IA (RAG)", icon: BrainCircuit },
];

const EDIT_LANGS = [
  { id: "pt", label: "Português (PT)" },
  { id: "en", label: "English (EN)" },
];

const iconSwap = {
  initial: { opacity: 0, scale: 0.6, rotate: -20 },
  animate: { opacity: 1, scale: 1, rotate: 0 },
  exit: { opacity: 0, scale: 0.6 },
  transition: { duration: 0.2, ease: EASE_OUT },
};

const panelTransition = {
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.35, ease: EASE_OUT } },
  exit: { opacity: 0, y: -6, transition: { duration: 0.18, ease: EASE_OUT } },
};

export default function AdminDashboard({ theme = "dark", setTheme }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [turnstileToken, setTurnstileToken] = useState("");
  const [resetTurnstileSignal, setResetTurnstileSignal] = useState(0);
  const [isLogged, setIsLogged] = useState(false);
  const [bootChecked, setBootChecked] = useState(false);
  const [activeTab, setActiveTab] = useState("stats");
  const [logs, setLogs] = useState([]);
  const [error, setError] = useState("");
  const [logFilters, setLogFilters] = useState({ query: "", onlySlaBreaches: false });
  const [isPurgeModalOpen, setIsPurgeModalOpen] = useState(false);
  const [purgeResult, setPurgeResult] = useState(null);
  const [isPurging, setIsPurging] = useState(false);
  const [activeInterpreter, setActiveInterpreter] = useState("json_only");
  const [pageOffset, setPageOffset] = useState(0);
  const [logTotal, setLogTotal] = useState(0);
  const [updatedAt, setUpdatedAt] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [dashboardError, setDashboardError] = useState("");
  const [loggingIn, setLoggingIn] = useState(false);
  const purgeTrigger = useRef(null);
  const purgeRef = useDialogFocus(isPurgeModalOpen, () => {
    if (!isPurging) setIsPurgeModalOpen(false);
  }, purgeTrigger);
  const [interpreterStatus, setInterpreterStatus] = useState(null);
  const [isChangingInterpreter, setIsChangingInterpreter] = useState(false);
  const [editLang, setEditLang] = useState("pt");

  const content = useContentStore({
    enabled: isLogged,
    onSessionLost: () => setIsLogged(false),
  });

  const [stats, setStats] = useState({
    total_chats: 0,
    total_views: 0,
    avg_response_ms: 0,
    recent_events: [],
  });

  const handleLogin = async (event) => {
    event.preventDefault();
    if (loggingIn) return;
    setError("");
    if (!turnstileToken) {
      setError("Conclua a verificação de segurança antes de entrar.");
      return;
    }
    try {
      setLoggingIn(true);
      const res = await adminFetch("/api/admin/login", {
        method: "POST",
        body: JSON.stringify({
          username,
          password,
          turnstile_token: turnstileToken,
        }),
      });

      if (res.status === 400) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Falha na verificação de segurança.");
      }
      if (res.status === 401) throw new Error("Usuário ou senha incorretos.");
      if (!res.ok) throw new Error("Serviço de autenticação indisponível.");

      setIsLogged(true);
      setPassword("");
      setTurnstileToken("");
      await fetchData();
    } catch (e) {
      setError(e.message);
      setTurnstileToken("");
      setResetTurnstileSignal((prev) => prev + 1);
    } finally {
      setLoggingIn(false);
    }
  };

  const fetchData = async ({ offset = 0 } = {}) => {
    setRefreshing(true);
    try {
      const [logsRes, statsRes] = await Promise.all([
        adminFetch("/api/admin/logs?limit=100&offset=" + offset),
        adminFetch("/api/admin/stats"),
      ]);

      if (
        [401, 403].includes(logsRes.status) ||
        [401, 403].includes(statsRes.status)
      ) {
        setIsLogged(false);
        return;
      }

      if (!logsRes.ok || !statsRes.ok) {
        throw new Error("Falha ao carregar dados administrativos.");
      }

      const logsData = await logsRes.json();
      const statsData = await statsRes.json();
      setLogs(logsData.logs || []);
      setPageOffset(logsData.offset || 0);
      setLogTotal(logsData.total || 0);
      setUpdatedAt(new Date().toISOString());
      setDashboardError("");
      setStats(statsData);
      if (statsData.active_interpreter) {
        setActiveInterpreter(statsData.active_interpreter);
      }
      setIsLogged(true);
    } catch (e) {
      setDashboardError(e.message);
    } finally {
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchData().finally(() => setBootChecked(true));
  }, []);

  const changeInterpreter = async (provider) => {
    setIsChangingInterpreter(true);
    setInterpreterStatus({ type: "pending", text: "Aplicando..." });
    try {
      const res = await adminFetch("/api/admin/interpreter", {
        method: "POST",
        body: JSON.stringify({ provider }),
      });

      if ([401, 403].includes(res.status)) {
        setIsLogged(false);
        return;
      }
      if (!res.ok) throw new Error("Falha ao alterar provedor.");

      const data = await res.json();
      const updated = data.active || provider;
      setActiveInterpreter(updated);
      setInterpreterStatus({
        type: "ok",
        text: `Ativo: ${providerName(updated)}`,
      });
      setTimeout(() => setInterpreterStatus(null), 3500);
    } catch (e) {
      console.error("falha ao trocar interprete", e);
      setInterpreterStatus({
        type: "err",
        text: "Não foi possível alterar o motor.",
      });
      setTimeout(() => setInterpreterStatus(null), 4000);
    } finally {
      setIsChangingInterpreter(false);
    }
  };

  const handleLogout = async () => {
    if (content.isDirty && !window.confirm("Descartar as alterações pendentes e sair?")) return;
    try {
      const result = await adminFetch("/api/admin/logout", { method: "POST" });
      if (!result.ok) throw new Error("Falha ao encerrar a sessão.");
    } catch (e) {
      setDashboardError(e.message);
      return;
    }
    setIsLogged(false);
    window.location.href = "/";
  };

  const exportAuditReport = () => {
    downloadJson(
      {
        sistema: "Portfólio Christian Sousa - Relatório de Auditoria",
        gerado_em: new Date().toISOString(),
        medido_em: updatedAt,
        retencao_dias: 90,
        recorte: { total_dialogos: logTotal, primeiro_indice: pageOffset, registros_de_chat: logs.length, eventos_recentes: stats.recent_events?.length },
        metricas: stats,
        historico_chat: logs,
      },
      `relatorio_auditoria_${new Date().toISOString().slice(0, 10)}.json`
    );
  };

  const executePurge = async () => {
    setIsPurging(true);
    try {
      const res = await adminFetch("/api/admin/retention/purge", {
        method: "POST",
      });
      if (!res.ok) throw new Error("Falha ao limpar logs antigos.");
      const data = await res.json();
      setPurgeResult(data);
      await fetchData();
    } catch (e) {
      setPurgeResult({ error: e.message });
    } finally {
      setIsPurging(false);
    }
  };

  if (!bootChecked) {
    return (
      <div className="full-screen-center">
        <div className="skeleton" style={{ width: "180px", height: "14px" }} />
      </div>
    );
  }

  if (!isLogged) {
    return (
      <div className="login-wrap notranslate" translate="no">
        <motion.div
          className="surface-card login-card"
          initial={{ opacity: 0, y: 16, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.6, ease: EASE_OUT }}
        >
          <div className="login-header">
            <h1 className="login-title">Console de Governança</h1>
            <p className="login-desc">
              Autenticação administrativa protegida por cookie HttpOnly e Cloudflare Turnstile.
            </p>
          </div>

          <form id="login-form" className="login-fields" onSubmit={handleLogin}>
            <label className="field-group" htmlFor="admin-username">
              <span className="field-label">Usuário</span>
              <input
                id="admin-username"
                name="username"
                type="text" required
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="admin@christiansousa.dev"
                className="form-input"
              />
            </label>

            <label className="field-group" htmlFor="admin-password">
              <span className="field-label">Senha</span>
              <input
                id="admin-password"
                name="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                placeholder="••••••••"
                className="form-input"
              />
            </label>
          </form>

          <TurnstileWidget theme={theme}
            onVerify={(token) => {
              setTurnstileToken(token);
              setError("");
            }}
            onExpire={() => setTurnstileToken("")}
            resetSignal={resetTurnstileSignal}
          />

          <button
            type="submit"
            form="login-form"
            className="btn-primary btn-primary--full"
            disabled={!turnstileToken || loggingIn}
          >
            Entrar no console
          </button>

          <AnimatePresence initial={false}>
            {error && (
              <motion.p
                key="login-error"
                className="login-error"
                role="alert"
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.25, ease: EASE_OUT }}
              >
                {error}
              </motion.p>
            )}
          </AnimatePresence>

          <div className="login-footer-link">
            <a href="/">
              <ArrowLeft size={14} aria-hidden="true" />
              <span>Voltar ao portfólio</span>
            </a>
          </div>
        </motion.div>
      </div>
    );
  }

  const isContentSection = activeTab !== "stats" && activeTab !== "rag" && activeTab !== "contact";
  const activeFile = activeTab === "rag" ? RAG_FILE : CONTENT_FILE;
  const localeDoc = content.docs[CONTENT_FILE]?.[editLang];
  const sectionCounts = {
    exp: localeDoc?.exp?.items?.length,
    proj: localeDoc?.proj?.items?.length,
    cert: localeDoc?.cert?.items?.length,
  };
  const saveState = content.isSaving ? "saving" : content.justSaved ? "saved" : "idle";
  const panelKey = isContentSection ? `${activeTab}-${editLang}` : activeTab;

  return (
    <div className="admin-page notranslate" translate="no">
      <div className="admin-container">
        {content.loadError && <button className="btn-secondary" type="button" onClick={content.retryLoad}>
          Recarregar arquivos do editor
        </button>}
        {dashboardError && <p role="alert" className="error-text">{dashboardError}</p>}
        <header className="admin-header">
          <div>
            <div className="admin-breadcrumb">
              <a href="/">christiansousa.dev</a>
              <span aria-hidden="true">/</span>
              <span>admin</span>
            </div>
            <h1 className="admin-header-title">Console de Governança</h1>
          </div>

          <div className="admin-header-actions">
            {typeof setTheme === "function" && (
              <button
                type="button"
                className="btn-icon"
                onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
                title="Alternar tema"
                aria-label="Alternar tema"
              >
                {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
              </button>
            )}

            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={exportAuditReport}
              title="Exportar relatório de auditoria em JSON"
            >
              <Download size={14} />
              <span>Exportar página</span>
            </button>

            <button
              type="button"
              className="btn-secondary btn-sm btn-secondary--danger"
              ref={purgeTrigger} onClick={() => setIsPurgeModalOpen(true)}
              title="Limpar logs e registros anteriores a 90 dias (LGPD)"
            >
              <Trash2 size={14} />
              <span>Limpar logs (+90d)</span>
            </button>

            <button
              type="button"
              className="btn-ghost btn-sm"
              onClick={handleLogout}
            >
              <LogOut size={14} />
              <span>Sair</span>
            </button>
          </div>
        </header>

        <div className="admin-commandbar">
          <LayoutGroup id="admin-sections">
            <nav className="admin-sections" aria-label="Áreas do console">
              {ADMIN_SECTIONS.map((item) => {
                const isActive = activeTab === item.id;
                const Icon = item.icon;
                const count = item.counted ? sectionCounts[item.id] : null;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`admin-section-tab ${isActive ? "is-active" : ""}`}
                    aria-current={isActive ? "page" : undefined}
                    onClick={(e) => {
                      setActiveTab(item.id);
                      e.currentTarget.scrollIntoView({
                        behavior: "smooth",
                        block: "nearest",
                        inline: "nearest",
                      });
                    }}
                  >
                    {isActive && (
                      <motion.span
                        layoutId="admin-section-pill"
                        className="admin-section-pill"
                        transition={SPRING_INDICATOR}
                      />
                    )}
                    <Icon size={15} aria-hidden="true" className="admin-section-icon" />
                    <span className="admin-section-label">{item.label}</span>
                    {typeof count === "number" && (
                      <span className="admin-section-count">{count}</span>
                    )}
                  </button>
                );
              })}
            </nav>
          </LayoutGroup>

          <div className="admin-toolbar">
            <div className="admin-toolbar-context">
              {isContentSection ? (
                <div
                  className="segmented-control"
                  role="radiogroup"
                  aria-label="Idioma do conteúdo em edição"
                >
                  <LayoutGroup id="admin-edit-lang">
                    {EDIT_LANGS.filter((opt) => Boolean(content.docs[CONTENT_FILE]?.[opt.id])).map((opt) => {
                      const isActive = editLang === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          role="radio"
                          aria-checked={isActive}
                          className={`segmented-option ${isActive ? "is-active" : ""}`}
                          onClick={() => setEditLang(opt.id)}
                        >
                          {isActive && (
                            <motion.span
                              layoutId="edit-lang-thumb"
                              className="segmented-thumb"
                              transition={SPRING_INDICATOR}
                            />
                          )}
                          <span className="segmented-label">{opt.label}</span>
                        </button>
                      );
                    })}
                  </LayoutGroup>
                </div>
              ) : (
                <span className="admin-toolbar-hint">
                  {activeTab === "rag"
                    ? "A base factual é única e atende o chat nos dois idiomas."
                    : activeTab === "contact"
                    ? "Canais de contato compartilhados nos dois idiomas (modal, perfil e rodapé)."
                    : "Ctrl + S grava alterações pendentes de qualquer seção."}
                </span>
              )}
            </div>

            <div className="admin-toolbar-actions">
              <span
                className={`sync-badge ${
                  content.isDirty ? "sync-badge--pending" : "sync-badge--synced"
                }`}
                role="status"
              >
                <span className="sync-dot" />
                <span className="toolbar-label">
                  {content.isDirty ? "Alterações pendentes" : "Sincronizado"}
                </span>
              </span>

              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => content.exportFile(activeFile)}
                disabled={!content.docs[activeFile]}
                title={`Baixar cópia de segurança de ${activeFile}`}
              >
                <Download size={14} aria-hidden="true" />
                <span className="toolbar-label">Backup JSON</span>
              </button>

              <motion.button
                type="button"
                className={`btn-primary btn-sm ${
                  content.isDirty && !content.isSaving ? "is-dirty" : ""
                } ${saveState === "saved" ? "is-saved" : ""}`}
                onClick={content.save}
                disabled={content.isSaving || (!content.isDirty && saveState !== "saved")}
                whileTap={{ scale: 0.97 }}
                title="Salvar alterações (Ctrl + S)"
              >
                <AnimatePresence mode="wait" initial={false}>
                  <motion.span key={saveState} className="btn-icon-swap" {...iconSwap}>
                    {saveState === "saving" ? (
                      <Loader2 size={15} className="icon-spin" />
                    ) : saveState === "saved" ? (
                      <Check size={15} />
                    ) : (
                      <Save size={15} />
                    )}
                  </motion.span>
                </AnimatePresence>
                <span>
                  {saveState === "saving"
                    ? "Gravando..."
                    : saveState === "saved"
                    ? "Salvo"
                    : "Salvar alterações"}
                </span>
              </motion.button>
            </div>
          </div>
        </div>

        <AnimatePresence mode="wait" initial={false}>
          {activeTab === "stats" ? (
            <motion.div key="stats" {...panelTransition}>
              <AdminTelemetry
                stats={stats}
                logs={logs}
                filters={logFilters}
                onFiltersChange={setLogFilters}
                interpreter={{
                  active: activeInterpreter,
                  changing: isChangingInterpreter,
                  status: interpreterStatus,
                }}
                onInterpreterChange={changeInterpreter}
                pagination={{ offset: pageOffset, total: logTotal }}
                onPageChange={(offset) => fetchData({ offset })}
                refreshing={refreshing}
                updatedAt={updatedAt}
              />
            </motion.div>
          ) : (
            <motion.div key={panelKey} {...panelTransition}>
              <JsonEditor
                section={activeTab}
                lang={editLang}
                data={content.docs[activeFile]}
                setData={(nextDoc) => content.replaceDoc(activeFile, nextDoc)}
              />
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <Toast toast={content.toast} onClose={content.dismissToast} />

      <AnimatePresence>
        {isPurgeModalOpen && (
          <motion.div
            key="purge-modal"
            className="purge-modal-overlay"
            onClick={() => setIsPurgeModalOpen(false)}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.22, ease: EASE_OUT }}
          >
            <motion.div
              className="surface-card purge-modal"
              role="dialog" ref={purgeRef} tabIndex={-1} aria-labelledby="purge-title"
              aria-modal="true"
              onClick={(e) => e.stopPropagation()}
              initial={{ opacity: 0, y: 18, scale: 0.97 }}
              animate={{
                opacity: 1,
                y: 0,
                scale: 1,
                transition: { type: "spring", stiffness: 360, damping: 30 },
              }}
              exit={{ opacity: 0, y: 10, scale: 0.98, transition: { duration: 0.16 } }}
            >
              <div className="purge-modal-head">
                <AlertTriangle size={20} />
                <h3 id="purge-title">Limpar registros anteriores a 90 dias</h3>
              </div>

              <p className="purge-modal-text">
                Remove permanentemente métricas de chat e de visitas anteriores a 90 dias.
              </p>

              {purgeResult && !purgeResult.error && (
                <div className="purge-result">
                  Limpeza concluída: {purgeResult.chat_logs_deleted} diálogos e{" "}
                  {purgeResult.analytics_deleted} eventos removidos.
                </div>
              )}

              {purgeResult?.error && (
                <div className="purge-result purge-result--err">
                  {purgeResult.error}
                </div>
              )}

              <div className="purge-actions">
                <button
                  type="button"
                  className="btn-secondary btn-sm"
                  onClick={() => {
                    setIsPurgeModalOpen(false);
                    setPurgeResult(null);
                  }}
                >
                  Cancelar
                </button>
                <button
                  type="button"
                  className="btn-primary btn-sm btn-primary--danger"
                  onClick={executePurge}
                  disabled={isPurging}
                >
                  {isPurging ? "Limpando..." : "Confirmar limpeza"}
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function Toast({ toast, onClose }) {
  return (
    <AnimatePresence>
      {toast && (
        <motion.div
          key={toast.key}
          role="status"
          aria-live="polite"
          initial={{ opacity: 0, y: 14, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 8, scale: 0.98 }}
          transition={{ type: "spring", stiffness: 380, damping: 30 }}
          className={`surface-card editor-toast editor-toast--${toast.type}`}
        >
          <span className="editor-toast-message">{toast.message}</span>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar notificação"
            className="btn-icon"
          >
            <X size={15} />
          </button>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
