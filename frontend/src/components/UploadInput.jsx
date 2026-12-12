import { useEffect, useRef, useState } from "react";
import { Upload } from "lucide-react";
import { adminFetch, extractErrorDetail } from "../utils/adminApi";

function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("Não foi possível ler o arquivo."));
    reader.readAsDataURL(file);
  });
}

export default function UploadInput({ category, label, onUploaded }) {
  const latestCallback = useRef(onUploaded);
  useEffect(() => { latestCallback.current = onUploaded; }, [onUploaded]);
  const controller = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const resume = category === "resume";
  useEffect(() => () => controller.current?.abort(), []);

  const send = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (/\.svg$/i.test(file.name) && file.size > 256 * 1024) {
      setError("Escolha um SVG estático de até 256 KiB.");
      return;
    }
    const limit = resume ? 15 : 5;
    if (file.size > limit * 1024 * 1024) {
      setError(`Escolha um arquivo de até ${limit} MiB.`);
      return;
    }
    const request = new AbortController();
    controller.current = request;
    setBusy(true);
    setError("");
    try {
      const content = await readFile(file);
      const response = await adminFetch("/api/admin/upload-file", {
        method: "POST", signal: request.signal,
        body: JSON.stringify({ filename: file.name, category, content_base64: content }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(extractErrorDetail(result) || `Falha no envio (HTTP ${response.status}).`);
      if (!request.signal.aborted) latestCallback.current(result.url);
    } catch (e) {
      if (!request.signal.aborted) setError(e.message);
    } finally {
      if (!request.signal.aborted) setBusy(false);
    }
  };

  return (
    <div>
      <label className="btn-upload-file">
        <Upload size={14} aria-hidden="true" />
        <span>{busy ? "Enviando…" : label}</span>
        <input className="visually-hidden" type="file" disabled={busy}
          accept={resume ? ".pdf" : ".svg,.png,.webp,.jpg,.jpeg"} onChange={send} />
      </label>
      {error && <p role="alert" className="error-text">{error}</p>}
    </div>
  );
}
