// frontend/src/components/ChatWidget.jsx
import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { X, Send, Trash2, Copy, Check } from "lucide-react";

const CHAT_COPY = {
  pt: {
    suggestions: [
      "Quais são suas principais tecnologias?",
      "Fale sobre sua experiência com Governança e ITIL",
      "Quais projetos você desenvolveu?",
      "Como entrar em contato com o Christian?",
    ],
    intro: "Consulte informações objetivas sobre trajetória, projetos, stack e contatos do Christian.",
    error: "Não foi possível obter resposta agora. Tente novamente em instantes.",
    copied: "Copiado",
    copy: "Copiar",
    open: "Abrir assistente",
    close: "Fechar assistente",
    privacy: "Registramos apenas métricas técnicas por até 90 dias. As perguntas podem ser enviadas ao provedor de IA configurado. O texto fica no histórico desta tela.",
    clear: "Limpar esta tela",
    loading: "Consultando base...",
    send: "Enviar mensagem",
  },
  en: {
    suggestions: [
      "What are your main technologies?",
      "Tell me about your experience with governance and ITIL",
      "Which projects have you built?",
      "How can I get in touch with Christian?",
    ],
    intro: "Ask for straightforward facts about Christian's career, projects, stack and contact details.",
    error: "Could not get a response right now. Please try again in a moment.",
    copied: "Copied",
    copy: "Copy",
    open: "Open assistant",
    close: "Close assistant",
    privacy: "We keep technical metrics for up to 90 days. Questions may be sent to the configured AI provider. Conversation text stays in this screen’s history.",
    clear: "Clear this screen",
    loading: "Searching the knowledge base...",
    send: "Send message",
  },
};

export default function ChatWidget({ data, lang = "pt", isChatOpen, onClose }) {
  const copy = CHAT_COPY[lang] || CHAT_COPY.pt;
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [copiedIndex, setCopiedIndex] = useState(null);

  const messagesEndRef = useRef(null);

  useEffect(() => {
    if (!isChatOpen) return;
    const body = messagesEndRef.current?.parentElement;
    if (body) body.scrollTop = body.scrollHeight;
  }, [messages, loading, isChatOpen]);

  const panel = useRef(null);
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; }, [onClose]);
  useEffect(() => {
    if (!isChatOpen) return undefined;
    const trigger = document.activeElement;
    const element = panel.current;
    element?.focus({ preventScroll: true });
    const onEscape = (event) => {
      if (event.key === "Escape" && !document.querySelector('[aria-modal="true"]')) close.current();
    };
    window.addEventListener("keydown", onEscape);
    return () => {
      window.removeEventListener("keydown", onEscape);
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus({ preventScroll: true });
    };
  }, [isChatOpen]);

  const handleSend = async (overrideMessage = null) => {
    const messageToSend = typeof overrideMessage === "string" ? overrideMessage : input;
    const trimmed = messageToSend.trim();
    if (!trimmed || loading) return;

    const userMsg = { role: "user", content: trimmed };
    setMessages((prev) => [...prev, userMsg]);
    if (!overrideMessage) setInput("");
    setLoading(true);

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: userMsg.content, lang }),
      });

      const resData = await response.json();
      if (typeof resData.reply !== "string" || (!response.ok && response.status !== 503)) {
        throw new Error("Chat service is unavailable");
      }
      setMessages((prev) => [...prev, { role: "ai", content: resData.reply }]);
    } catch (error) {
      console.error("[ChatWidget] falha na integracao com llm:", error.message);
      setMessages((prev) => [
        ...prev,
        {
          role: "ai",
          content: copy.error,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const copyToClipboard = async (text, idx) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedIndex(idx);
      setTimeout(() => setCopiedIndex(null), 2000);
    } catch (error) {
      console.warn("[ChatWidget] falha ao copiar bloco de código", error);
    }
  };

  const formatInline = (str) => {
    const urlRegex = /(https?:\/\/[^\s]+)/g;
    const segments = str.split(urlRegex);

    return segments.map((seg, sIdx) => {
      if (/^https?:\/\//i.test(seg)) {
        let link = seg.replace(/[.,;:!?]+$/, "");
        while (link.endsWith(")") && (link.match(/\)/g) || []).length > (link.match(/\(/g) || []).length) {
          link = link.slice(0, -1);
        }
        return (
          <span key={sIdx}><a href={link} target="_blank" rel="noopener noreferrer">{link}</a>{seg.slice(link.length)}</span>
        );
      }

      const boldParts = seg.split(/\*\*(.*?)\*\*/g);
      return boldParts.map((bPart, bIdx) => {
        if (bIdx % 2 === 1) {
          return <strong key={bIdx}>{bPart}</strong>;
        }
        return bPart;
      });
    });
  };

  const renderMarkdown = (text, msgIdx) => {
    if (!text) return null;

    const codeBlockRegex = /```([\s\S]*?)```/g;
    const parts = [];
    let lastIndex = 0;
    let match;

    while ((match = codeBlockRegex.exec(text)) !== null) {
      if (match.index > lastIndex) {
        parts.push({ type: "text", content: text.slice(lastIndex, match.index) });
      }
      parts.push({ type: "code", content: match[1].trim() });
      lastIndex = match.index + match[0].length;
    }

    if (lastIndex < text.length) {
      parts.push({ type: "text", content: text.slice(lastIndex) });
    }

    return parts.map((part, pIdx) => {
      if (part.type === "code") {
        const copyKey = `${msgIdx}-${pIdx}`;
        return (
          <div key={pIdx} className="chat-code-block">
            <button
              type="button"
              onClick={() => copyToClipboard(part.content, copyKey)}
              className="chat-code-copy"
            >
              {copiedIndex === copyKey ? <Check size={12} /> : <Copy size={12} />}
              {copiedIndex === copyKey ? copy.copied : copy.copy}
            </button>
            <pre className="chat-code-pre">
              <code>{part.content}</code>
            </pre>
          </div>
        );
      }

      const lines = part.content.split("\n");
      return (
        <div key={pIdx} className="chat-markdown">
          {lines.map((line, lIdx) => {
            const trimmed = line.trim();
            if (!trimmed) return <div key={lIdx} className="chat-line-break" />;

            if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
              const itemContent = trimmed.substring(2);
              return <li key={lIdx}>{formatInline(itemContent)}</li>;
            }

            return <p key={lIdx}>{formatInline(trimmed)}</p>;
          })}
        </div>
      );
    });
  };

  return (
    <>
      <AnimatePresence>
        {isChatOpen && (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 12 }}
            transition={{ duration: 0.18 }}
            className="surface-card chat-panel"
            id="chat-panel" ref={panel} tabIndex={-1} role="dialog"
            aria-label={data.title}
          >
            <div className="chat-panel-header">
              <div className="chat-panel-title">
                <span className="chat-status-indicator" aria-hidden="true" />
                <span>{data.title}</span>
              </div>

              <div className="chat-panel-actions">
                {messages.length > 0 && (
                  <button
                    type="button"
                    title={copy.clear}
                    aria-label={copy.clear}
                    disabled={loading}
                    onClick={() => setMessages([])}
                    className="btn-icon"
                  >
                    <Trash2 size={15} />
                  </button>
                )}
                <button
                  type="button"
                  aria-label={copy.close}
                  onClick={onClose}
                  className="btn-icon"
                >
                  <X size={18} />
                </button>
              </div>
            </div>

            <div className="chat-body" aria-live="polite" aria-busy={loading}>
              {messages.length === 0 && (
                <div className="chat-empty">
                  <p className="chat-empty-text">
                    {copy.intro}
                  </p>
                  <p className="chat-privacy">{copy.privacy}</p>
                  <div className="chat-suggestions">
                    {copy.suggestions.map((s, idx) => (
                      <button
                        key={idx}
                        type="button"
                        className="chat-suggestion-btn"
                        onClick={() => handleSend(s)}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {messages.map((msg, idx) => (
                <div key={idx} className={`chat-row ${msg.role === "user" ? "is-user" : ""}`}>
                  <div className={`chat-bubble ${msg.role === "user" ? "is-user" : ""}`}>
                    {renderMarkdown(msg.content, idx)}
                  </div>
                </div>
              ))}

              {loading && (
                <div className="chat-typing">
                  <span className="chat-typing-text">
                    {data.loading || copy.loading}
                  </span>
                </div>
              )}

              <div ref={messagesEndRef} aria-hidden="true" />
            </div>

            <div className="chat-footer">
              <textarea
                id="chat-input"
                aria-label={data.placeholder}
                maxLength={2000}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={data.placeholder}
                className="chat-textarea"
              />
              <button
                type="button"
                aria-label={data.send || copy.send}
                onClick={() => handleSend()}
                disabled={loading || !input.trim()}
                className="btn-primary chat-send-btn"
              >
                <Send size={15} />
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
