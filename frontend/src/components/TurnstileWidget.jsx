import { useEffect, useRef, useState } from "react";

let loadingScript;
function loadTurnstile() {
  if (window.turnstile) return Promise.resolve(window.turnstile);
  if (!loadingScript) {
    loadingScript = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      const fail = () => {
        clearTimeout(timeout);
        script.remove();
        loadingScript = undefined;
        reject(new Error("Falha ao carregar a verificação de segurança."));
      };
      const timeout = setTimeout(fail, 12000);
      script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      script.async = true;
      script.onload = () => {
        clearTimeout(timeout);
        if (window.turnstile) resolve(window.turnstile);
        else fail();
      };
      script.onerror = fail;
      document.head.append(script);
    });
  }
  return loadingScript;
}

export default function TurnstileWidget({ theme, onVerify, onExpire, resetSignal }) {
  const host = useRef(null);
  const callbacks = useRef({ onVerify, onExpire });
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => { callbacks.current = { onVerify, onExpire }; }, [onVerify, onExpire]);
  useEffect(() => {
    let widget;
    const controller = new AbortController();
    async function render() {
      callbacks.current.onExpire();
      try {
        const response = await fetch("/api/admin/turnstile-key", { signal: controller.signal });
        if (!response.ok) throw new Error("Não foi possível consultar a configuração de login.");
        const { site_key: siteKey, required } = await response.json();
        if (controller.signal.aborted) return;
        if (required === false && !siteKey) {
          callbacks.current.onVerify("development");
          return;
        }
        if (!siteKey) throw new Error("O serviço de verificação precisa de configuração.");
        const api = await loadTurnstile();
        if (controller.signal.aborted) return;
        widget = api.render(host.current, {
          sitekey: siteKey, theme,
          callback: (token) => { if (!controller.signal.aborted) callbacks.current.onVerify(token); },
          "expired-callback": () => { if (!controller.signal.aborted) callbacks.current.onExpire(); },
          "error-callback": () => {
            if (!controller.signal.aborted) {
              callbacks.current.onExpire();
              setError("Verificação indisponível. Tente novamente.");
            }
          },
        });
      } catch (ex) { if (!controller.signal.aborted) setError(ex.message); }
    }
    render();
    return () => {
      controller.abort();
      if (widget !== undefined) window.turnstile?.remove(widget);
    };
  }, [theme, resetSignal, attempt]);

  return <div className="turnstile-wrap">
    <div className="turnstile-slot" ref={host} />
    {error && <div role="alert"><p>{error}</p><button type="button" className="btn-secondary" onClick={() => {
      setError(""); setAttempt((value) => value + 1);
    }}>Repetir verificação</button></div>}
  </div>;
}
