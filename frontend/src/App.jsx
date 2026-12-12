// frontend/src/App.jsx

import { lazy, Suspense, useState, useEffect, useRef } from "react";
import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { ChevronUp, MessageSquare, X } from "lucide-react";

import Navbar from "./components/Navbar";
import Hero from "./components/Hero";
import Skills from "./components/Skills";
import Experience from "./components/Experience";
import Projects from "./components/Projects";
import Certifications from "./components/Certifications";
import { resolveContacts } from "./utils/contact";

const ChatWidget = lazy(() => import("./components/ChatWidget"));
const AdminDashboard = lazy(() => import("./components/AdminDashboard"));
const currentYear = new Date().getFullYear();
const LANG_STORAGE_KEY = "portfolio_lang";
const SUPPORTED_LANGS = ["pt", "en"];

const SHELL_COPY = {
  pt: {
    loadError: "Não foi possível carregar os dados do portfólio. Verifique a conexão com a API.",
    role: "Engenheiro de Software & Governança de TI",
    externalLinks: "Links externos",
    retry: "Tentar novamente", skip: "Ir para o conteúdo", contact: "Contato por e-mail",
    backToTop: "Voltar ao topo",
  },
  en: {
    loadError: "Could not load the portfolio data. Check the API connection.",
    role: "Software Engineer & IT Governance",
    externalLinks: "External links",
    retry: "Try again", skip: "Skip to content", contact: "Contact by email",
    backToTop: "Back to top",
  },
};

// Preferência salva tem prioridade; o cookie do Google Translate cobre
// visitantes que escolheram o idioma antes da troca nativa existir.
const readInitialLang = () => {
  try {
    const stored = window.localStorage.getItem(LANG_STORAGE_KEY);
    if (SUPPORTED_LANGS.includes(stored)) return stored;
  } catch {
    // storage indisponível (modo privado/bloqueado): segue para o cookie
  }
  const fromCookie = document.cookie.match(/googtrans=\/pt\/(en|pt)/)?.[1];
  return SUPPORTED_LANGS.includes(fromCookie) ? fromCookie : "pt";
};

export default function App() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || "dark");
  const [preferredLang, setLang] = useState(readInitialLang);
  const isAdminRoute = /^\/admin\/*$/.test(window.location.pathname);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const tracked = useRef(false);
  const [portfolioData, setPortfolioData] = useState(null);
  const lang = portfolioData && !portfolioData[preferredLang] ? "pt" : preferredLang;
  const [isLoading, setIsLoading] = useState(true);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatLoaded, setChatLoaded] = useState(false);
  const toggleChat = () => {
    setChatLoaded(true);
    setChatOpen((open) => !open);
  };
  const [showBackToTop, setShowBackToTop] = useState(false);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#070A0F" : "#F5F7FA");
    try { localStorage.setItem("portfolio_theme", theme); } catch { /* storage is optional */ }
  }, [theme]);

  useEffect(() => {
    document.documentElement.setAttribute("lang", lang === "en" ? "en" : "pt-BR");
  }, [lang]);


  const handleLangChange = (nextLang) => {
    setLang(nextLang);
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, nextLang);
    } catch {
      // preferência não persiste, mas a troca na sessão atual continua válida
    }
  };

  useEffect(() => {
    const handleScroll = () => {
      setShowBackToTop(window.scrollY > 520);
    };
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    if (isAdminRoute) return undefined;
    const controller = new AbortController();
    const fetchPortfolio = async () => {
      try {
        const res = await fetch("/api/portfolio", { signal: controller.signal });
        if (!res.ok) throw new Error("Network response was not ok");
        const data = await res.json();
        if (!controller.signal.aborted) setPortfolioData(data);
      } catch (error) {
        if (!controller.signal.aborted) console.error("Failed to load portfolio:", error);
      } finally {
        if (!controller.signal.aborted) setIsLoading(false);
      }
    };

    fetchPortfolio();

    const trackAccess = async () => {
      try {
        await fetch("/api/analytics/track", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            event: "page_view",
            path: "/",
          }),
        });
      } catch (error) {
        console.warn("telemetry failed, skipping to preserve ux", error);
      }
    };

    if (!tracked.current) {
      tracked.current = true;
      trackAccess();
    }
    return () => controller.abort();
  }, [isAdminRoute, loadAttempt]);

  const scrollToTop = () => {
    window.scrollTo({ top: 0, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
  };

  const copy = SHELL_COPY[lang] || SHELL_COPY.pt;

  if (isAdminRoute) {
    return (
      <MotionConfig reducedMotion="user">
        <Suspense fallback={<div className="full-screen-center" role="status">Carregando console…</div>}>
          <AdminDashboard theme={theme} setTheme={setTheme} />
        </Suspense>
      </MotionConfig>
    );
  }

  if (isLoading) {
    return (
      <div className="full-screen-center">
        <div className="skeleton" style={{ width: "200px", height: "14px" }} />
        <div className="skeleton" style={{ width: "140px", height: "12px" }} />
      </div>
    );
  }

  if (!portfolioData || !portfolioData.pt) {
    return (
      <div className="full-screen-center">
        <p role="alert" className="error-text">{copy.loadError}</p>
        <button type="button" className="btn-primary" onClick={() => {
          setIsLoading(true);
          setLoadAttempt((attempt) => attempt + 1);
        }}>{copy.retry}</button>
        <a href={`mailto:${resolveContacts().email}`}>{copy.contact}</a>
      </div>
    );
  }

  const t = portfolioData && portfolioData[lang] ? portfolioData[lang] : portfolioData.pt;
  const contacts = resolveContacts(portfolioData.contact, lang);

  return (
    <MotionConfig reducedMotion="user">
      <div className="app-shell">
        <a className="skip-link" href="#main-content">{copy.skip}</a>

        <Navbar
          t={t}
          theme={theme}
          setTheme={setTheme}
          lang={lang}
          setLang={handleLangChange}
          bilingual={Boolean(portfolioData.en)}
          chatOpen={chatOpen}
          onToggleChat={toggleChat}
        />

        <main id="main-content" tabIndex={-1} className="container">
          <Hero data={t.hero} contact={portfolioData.contact} lang={lang} />
          <Skills data={t.skills} lang={lang} />
          <Experience data={t.exp} lang={lang} />
          <Projects data={t.proj} lang={lang} />
          {t.cert && <Certifications data={t.cert} lang={lang} />}
        </main>

        <footer className="site-footer">
          <div className="footer-inner">
            <div className="footer-identity">
              <span className="footer-brand-name">Christian Sousa</span>
              <span className="footer-brand-role">{copy.role}</span>
            </div>

            <nav className="footer-links" aria-label={copy.externalLinks}>
              <a
                href={contacts.githubUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                GitHub
              </a>
              <a
                href={contacts.linkedinUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                LinkedIn
              </a>
              <a href={`mailto:${contacts.email}`}>
                {contacts.email}
              </a>
            </nav>

            <div className="footer-meta">
              <span>© {currentYear} Christian Sousa</span>
            </div>
          </div>
        </footer>

        <AnimatePresence>
          {showBackToTop && (
            <motion.button
              initial={{ opacity: 0, y: 10, scale: 0.92 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.92 }}
              whileHover={{ y: -2 }}
              whileTap={{ scale: 0.94 }}
              transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
              type="button"
              className="back-to-top"
              onClick={scrollToTop}
              aria-label={copy.backToTop}
            >
              <ChevronUp size={18} />
            </motion.button>
          )}
        </AnimatePresence>

        <button type="button" className="chat-fab" onClick={toggleChat} aria-controls={chatOpen ? "chat-panel" : undefined}
          aria-expanded={chatOpen} aria-label={lang === "en" ? (chatOpen ? "Close assistant" : "Open assistant") : (chatOpen ? "Fechar assistente" : "Abrir assistente")}>
          {chatOpen ? <X size={20} /> : <MessageSquare size={20} />}
        </button>
        {chatLoaded && <Suspense fallback={chatOpen ? <div className="chat-panel surface-card" role="status">{lang === "en" ? "Loading…" : "Carregando…"}</div> : null}>
          <ChatWidget data={t.chat} lang={lang} isChatOpen={chatOpen} onClose={() => setChatOpen(false)} />
        </Suspense>}
      </div>
    </MotionConfig>
  );
}
