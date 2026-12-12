// frontend/src/hooks/useContentStore.js
//
// Mantém portfolio.json e portfolio_data.json carregados ao mesmo tempo para
// que a navegação do console troque de seção sem descartar edições pendentes.
// Cada arquivo tem seu próprio estado "sujo"; salvar grava apenas o que mudou.

import { useCallback, useEffect, useRef, useState } from "react";
import {
  adminFetch,
  downloadJson,
  extractErrorDetail,
  isAuthFailure,
} from "../utils/adminApi";

export const CONTENT_FILE = "portfolio.json";
export const RAG_FILE = "portfolio_data.json";

const FILES = [CONTENT_FILE, RAG_FILE];
const EMPTY_DOCS = { [CONTENT_FILE]: null, [RAG_FILE]: null };
const TOAST_TTL_MS = 4000;
const SAVED_FLASH_MS = 1800;

export default function useContentStore({ enabled, onSessionLost }) {
  const [docs, setDocs] = useState(EMPTY_DOCS);
  const [dirtyFiles, setDirtyFiles] = useState([]);
  const [isSaving, setIsSaving] = useState(false);
  const [justSaved, setJustSaved] = useState(false);
  const [toast, setToast] = useState(null);

  const [loadError, setLoadError] = useState(false);
  const [reloadAttempt, setReloadAttempt] = useState(0);
  const dirtyRef = useRef(dirtyFiles);
  useEffect(() => { dirtyRef.current = dirtyFiles; }, [dirtyFiles]);
  const version = useRef({});
  const localRevision = useRef({});
  const saving = useRef(false);
  const flashTimer = useRef(null);
  useEffect(() => () => clearTimeout(flashTimer.current), []);

  const onSessionLostRef = useRef(onSessionLost);
  useEffect(() => { onSessionLostRef.current = onSessionLost; }, [onSessionLost]);

  const showToast = useCallback((type, message) => {
    setToast({ type, message, key: Date.now() });
  }, []);

  useEffect(() => {
    if (!toast) return undefined;
    const id = setTimeout(() => setToast(null), TOAST_TTL_MS);
    return () => clearTimeout(id);
  }, [toast]);

  useEffect(() => {
    if (!enabled) return undefined;
    let cancelled = false;

    (async () => {
      try {
        const entries = await Promise.all(
          FILES.map(async (file) => {
            const res = await adminFetch(`/api/admin/config?filename=${file}`);
            if (isAuthFailure(res)) {
              const authError = new Error("sessão expirada");
              authError.sessionLost = true;
              throw authError;
            }
            if (!res.ok) throw new Error(`http ${res.status}`);
            const etag = res.headers.get("ETag");
            if (!etag) throw new Error("Versão do documento indisponível.");
            return [file, await res.json(), etag];
          })
        );
        if (cancelled) return;
        // A new login may arrive while the previous session still has a draft.
        const refreshed = entries.filter(([file]) => !dirtyRef.current.includes(file));
        for (const [file, , etag] of refreshed) version.current[file] = etag;
        setDocs((current) => ({ ...current, ...Object.fromEntries(refreshed) }));
        setLoadError(false);
      } catch (e) {
        if (cancelled) return;
        if (e.sessionLost) {
          onSessionLostRef.current?.();
          return;
        }
        setLoadError(true);
        console.error("falha ao carregar arquivos de conteudo", e);
        showToast("error", "Não foi possível carregar os arquivos de configuração.");
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [enabled, reloadAttempt, showToast]);

  const replaceDoc = useCallback((file, nextDoc) => {
    localRevision.current[file] = (localRevision.current[file] || 0) + 1;
    setJustSaved(false);
    setDocs((prev) => ({ ...prev, [file]: nextDoc }));
    setDirtyFiles((prev) => (prev.includes(file) ? prev : [...prev, file]));
  }, []);

  const save = useCallback(async () => {
    if (saving.current || dirtyFiles.length === 0) return;
    saving.current = true;
    const revisions = { ...localRevision.current };
    const requests = dirtyFiles.map((filename) => ({
      filename, payload: JSON.stringify({ filename, content: docs[filename] }),
    }));
    setIsSaving(true);

    const saved = [];
    const failures = [];

    for (const {filename: file, payload} of requests) {
      try {
        const res = await adminFetch("/api/admin/config", {
          method: "POST",
          headers: { "If-Match": version.current[file] },
          body: payload,
        });
        if (isAuthFailure(res)) {
          onSessionLostRef.current?.();
          saving.current = false;
          setIsSaving(false);
          return;
        }
        if (res.status === 412) {
          throw new Error("Outra sessão publicou este arquivo. Baixe o rascunho com Backup JSON, recarregue a página e reaplique suas mudanças.");
        }
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(extractErrorDetail(err) || `Erro HTTP ${res.status} ao salvar.`);
        }
        const etag = res.headers.get("ETag");
        if (!etag) throw new Error("Não foi possível confirmar a versão gravada. Recarregue a página após guardar o rascunho.");
        version.current[file] = etag;
        saved.push(file);
      } catch (e) {
        console.error(`falha ao salvar ${file}`, e);
        failures.push(`${file}: ${e.message}`);
      }
    }

    const matchesSent = (file) => saved.includes(file) && revisions[file] === localRevision.current[file];
    setDirtyFiles((prev) => prev.filter((file) => !matchesSent(file)));
    saving.current = false;
    setIsSaving(false);

    if (failures.length) {
      showToast("error", failures.join(" | "));
      return;
    }
    if (Object.keys(localRevision.current).some((file) => localRevision.current[file] !== revisions[file])) {
      showToast("success", "Versão enviada gravada. Há mudanças mais recentes pendentes.");
      return;
    }
    showToast("success", "Alterações gravadas com sucesso.");
    setJustSaved(true);
    clearTimeout(flashTimer.current);
    flashTimer.current = setTimeout(() => setJustSaved(false), SAVED_FLASH_MS);
  }, [docs, dirtyFiles, showToast]);

  const exportFile = useCallback(
    (file) => {
      if (!docs[file]) return;
      try {
        downloadJson(docs[file], file);
        showToast("success", `Cópia de ${file} baixada.`);
      } catch {
        showToast("error", "Não foi possível gerar o arquivo de backup.");
      }
    },
    [docs, showToast]
  );

  // Ctrl/Cmd + S grava; sair da página com pendências pede confirmação
  const saveRef = useRef(save);
  useEffect(() => { saveRef.current = save; }, [save]);
  const isDirty = dirtyFiles.length > 0;

  useEffect(() => {
    if (!enabled) return undefined;
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        saveRef.current();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [enabled]);

  useEffect(() => {
    if (!isDirty) return undefined;
    const handleBeforeUnload = (e) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [isDirty]);

  return {
    docs,
    dirtyFiles,
    isDirty,
    isSaving,
    justSaved,
    loadError,
    retryLoad: () => setReloadAttempt((attempt) => attempt + 1),
    toast,
    dismissToast: () => setToast(null),
    replaceDoc,
    save,
    exportFile,
  };
}
