import { useEffect, useRef, useState } from "react";
import { animate, motion, useReducedMotion } from "framer-motion";
import { Search } from "lucide-react";
import { providerName } from "../utils/adminApi";
import { EASE_OUT, trackSpotlight } from "../utils/motion";
import "./AdminTelemetry.css";

const kpiContainer = {
  hidden: {},
  show: { transition: { staggerChildren: 0.06 } },
};

const kpiItem = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.45, ease: EASE_OUT } },
};

// Contagem animada dos KPIs a partir do último valor exibido
const AnimatedNumber = ({ value }) => {
  const prefersReducedMotion = useReducedMotion();
  const target = Number(value) || 0;
  const [display, setDisplay] = useState(prefersReducedMotion ? target : 0);
  const lastValueRef = useRef(0);

  useEffect(() => {
    if (prefersReducedMotion) return undefined;
    const controls = animate(lastValueRef.current, target, {
      duration: 0.9,
      ease: EASE_OUT,
      onUpdate: (latest) => {
        lastValueRef.current = latest;
        setDisplay(Math.round(latest));
      },
    });
    return () => controls.stop();
  }, [target, prefersReducedMotion]);

  return <>{(prefersReducedMotion ? target : display).toLocaleString("pt-BR")}</>;
};

const formatTimestamp = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";

  const today = new Date();
  const sameDay =
    d.getFullYear() === today.getFullYear() &&
    d.getMonth() === today.getMonth() &&
    d.getDate() === today.getDate();

  return sameDay
    ? d.toLocaleTimeString("pt-BR", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      })
    : d.toLocaleString("pt-BR", {
        day: "2-digit",
        month: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      });
};

const rowKey = (record, idx) => record?.trace_id ?? `row-${idx}`;

export default function AdminTelemetry({
  stats,
  logs,
  filters,
  onFiltersChange,
  interpreter,
  onInterpreterChange,
  pagination,
  onPageChange,
  refreshing,
  updatedAt,
}) {
  const filteredLogs = logs.filter((log) => {
    const matchesSearch =
      !filters.query ||
      log.source?.toLowerCase().includes(filters.query.toLowerCase()) ||
      log.trace_id?.toLowerCase().includes(filters.query.toLowerCase());

    const matchesSla = !filters.onlySlaBreaches || log.response_time_ms > 2000;
    return matchesSearch && matchesSla;
  });

  const slaHealthy = (stats.p95_response_ms || 0) <= 2000;

  return (
    <>
      <div className="stats-updated">
        <span>Atualizado em {formatTimestamp(updatedAt)} · Retenção de 90 dias · Último expurgo {formatTimestamp(stats.last_purge_at)}</span>
        <button className="btn-secondary btn-sm" disabled={refreshing} onClick={() => onPageChange(pagination.offset)}>Atualizar</button>
      </div>
      <motion.section
        className="kpi-strip"
        aria-label="Indicadores operacionais"
        initial="hidden"
        animate="show"
        variants={kpiContainer}
      >
        <motion.div className="kpi-cell spotlight" variants={kpiItem} onPointerMove={trackSpotlight}>
          <span className="kpi-label">Diálogos processados</span>
          <div className="kpi-metric-row">
            <span className="kpi-number">
              <AnimatedNumber value={stats.total_chats} />
            </span>
            <span className="kpi-unit">msgs</span>
          </div>
          <span className="kpi-sub">Janela de retenção: 90 dias</span>
        </motion.div>

        <motion.div className="kpi-cell spotlight" variants={kpiItem} onPointerMove={trackSpotlight}>
          <span className="kpi-label">Visualizações de página</span>
          <div className="kpi-metric-row">
            <span className="kpi-number">
              <AnimatedNumber value={stats.total_views} />
            </span>
            <span className="kpi-unit">views</span>
          </div>
          <span className="kpi-sub">Eventos page_view registrados</span>
        </motion.div>

        <motion.div className="kpi-cell spotlight" variants={kpiItem} onPointerMove={trackSpotlight}>
          <span className="kpi-label">Latência p95 do chat</span>
          <div className="kpi-metric-row">
            <span className="kpi-number">
              <AnimatedNumber value={stats.p95_response_ms} />
            </span>
            <span className="kpi-unit">ms</span>
          </div>
          <span className={`kpi-sub ${slaHealthy ? "kpi-sub--ok" : "kpi-sub--warn"}`}>
            {slaHealthy ? "Dentro da meta (até 2.000 ms)" : "Acima do SLA (> 2.000 ms)"}
          </span>
        </motion.div>

        <motion.div
          className="kpi-cell kpi-cell--control spotlight"
          variants={kpiItem}
          onPointerMove={trackSpotlight}
        >
          <label htmlFor="interpreter-select" className="kpi-label">
            Motor de resposta (Runtime)
          </label>
          <select
            id="interpreter-select"
            className="provider-select"
            value={interpreter.active}
            disabled={interpreter.changing}
            onChange={(e) => onInterpreterChange(e.target.value)}
          >
            {(stats.available_providers || ["json_only"]).map((provider) => (
              <option key={provider} value={provider}>{providerName(provider)}</option>
            ))}
          </select>
          <span
            className={`kpi-sub ${
              interpreter.status?.type === "ok"
                ? "kpi-sub--ok"
                : interpreter.status?.type === "err"
                ? "kpi-sub--warn"
                : ""
            }`}
          >
            {interpreter.status
              ? interpreter.status.text
              : interpreter.active === "json_only"
              ? "Consultas locais"
              : "Modelo configurado no servidor"}
          </span>
        </motion.div>
      </motion.section>

      <div className="dashboard-columns">
        <section className="dashboard-panel">
          <div className="panel-head">
            <h2 className="panel-title">
              Atendimentos do chat
              <span className="panel-count">{filteredLogs.length}</span>
            </h2>

            <div className="panel-controls">
              <div className="search-field">
                <Search size={14} className="search-field-icon" />
                <input
                  type="text"
                  placeholder="Filtrar origem ou ID…"
                  aria-label="Filtrar esta página por origem ou ID"
                  value={filters.query}
                  onChange={(e) => onFiltersChange({ ...filters, query: e.target.value })}
                  className="search-input"
                />
              </div>

              <label className="sla-toggle">
                <input
                  type="checkbox"
                  checked={filters.onlySlaBreaches}
                  onChange={(e) => onFiltersChange({ ...filters, onlySlaBreaches: e.target.checked })}
                />
                <span>SLA &gt; 2s</span>
              </label>
            </div>
          </div>

          <div className="surface-card data-panel table-scroll">
            <table className="logs-table">
              <thead>
                <tr>
                  <th>Origem e identificação</th>
                  <th className="logs-table-col-sla">Latência</th>
                </tr>
              </thead>
              <tbody>
                {filteredLogs.length === 0 ? (
                  <tr>
                    <td colSpan={2} className="logs-empty-cell">
                      Nenhum diálogo corresponde ao filtro atual.
                    </td>
                  </tr>
                ) : (
                  filteredLogs.map((log, idx) => (
                    <tr key={rowKey(log, idx)}>
                      <td>
                        <div className="log-question">{log.source}</div>
                        <div className="log-meta">
                          {formatTimestamp(log.timestamp)} · {log.trace_id || "—"}
                        </div>
                      </td>
                      <td>
                        <span
                          className={`sla-badge ${
                            log.response_time_ms > 2000
                              ? "sla-badge--bad"
                              : "sla-badge--good"
                          }`}
                        >
                          {log.response_time_ms} ms
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <div className="stats-pagination">
            <span>{logs.length ? pagination.offset + 1 : 0}–{pagination.offset + logs.length} de {pagination.total}</span>
            <button className="btn-secondary btn-sm" disabled={refreshing || pagination.offset === 0} onClick={() => onPageChange(Math.max(0, pagination.offset - 100))}>Anterior</button>
            <button className="btn-secondary btn-sm" disabled={refreshing || pagination.offset + 100 >= pagination.total} onClick={() => onPageChange(pagination.offset + 100)}>Próxima</button>
          </div>
        </section>

        <section className="dashboard-panel">
          <div className="panel-head">
            <h2 className="panel-title">
              Últimos 10 acessos
              <span className="panel-count">{stats.recent_events?.length || 0}</span>
            </h2>
          </div>
          <div className="surface-card data-panel telemetry-panel">
            {stats.recent_events?.length ? (
              stats.recent_events.map((ev, idx) => (
                <div key={rowKey(ev, idx)} className="telemetry-item">
                  <div className="telemetry-row-top">
                    <span className="telemetry-event">{ev.event_type}</span>
                    <span className="telemetry-path">{ev.page_path}</span>
                  </div>
                  <span className="telemetry-meta">
                    {formatTimestamp(ev.timestamp)}
                  </span>
                </div>
              ))
            ) : (
              <p className="telemetry-empty">Nenhum acesso registrado.</p>
            )}
          </div>
        </section>
      </div>
    </>
  );
}
