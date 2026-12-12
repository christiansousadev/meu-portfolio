// frontend/src/utils/contact.js
// Normaliza os canais de contato vindos de portfolio.json com fallbacks seguros.

export const DEFAULT_CONTACT = {
  phone: "",
  whatsapp_message_pt: "Olá Christian, vi seu portfólio e gostaria de conversar!",
  whatsapp_message_en: "Hi Christian, I saw your portfolio and would like to connect!",
  telegram: "christiansousadev",
  email: "christiansousadev@gmail.com",
  linkedin: "https://www.linkedin.com/in/christiansousasilva/",
  github: "https://github.com/christiansousadev",
};

export const normalizePhoneDigits = (phone = "") => String(phone).replace(/\D+/g, "");

export const buildWhatsappUrl = (phone = "", message = "") => {
  const digits = normalizePhoneDigits(phone);
  if (!/^[1-9]\d{7,14}$/.test(digits)) return "";
  const query = message ? `?text=${encodeURIComponent(message)}` : "";
  return `https://wa.me/${digits}${query}`;
};

export const normalizeTelegram = (raw = "") => {
  const trimmed = String(raw || "").trim();
  if (!trimmed) {
    return {
      handle: `@${DEFAULT_CONTACT.telegram}`,
      url: `https://t.me/${DEFAULT_CONTACT.telegram}`,
    };
  }
  if (/^https?:\/\//i.test(trimmed)) {
    const clean = trimmed.replace(/\/+$/, "");
    const handle = clean.split("/").pop() || DEFAULT_CONTACT.telegram;
    return {
      handle: handle.startsWith("@") ? handle : `@${handle}`,
      url: clean,
    };
  }
  const cleanHandle = trimmed.replace(/^@+/, "");
  return {
    handle: `@${cleanHandle}`,
    url: `https://t.me/${cleanHandle}`,
  };
};

export const extractLinkedinHandle = (url = "") => {
  const trimmed = String(url || "").trim().replace(/\/+$/, "");
  const match = trimmed.match(/linkedin\.com\/(in\/[^/?#]+)/i);
  if (match) return match[1];
  return trimmed.replace(/^https?:\/\/(www\.)?/i, "") || "in/christiansousasilva";
};

export const extractGithubHandle = (url = "") => {
  const trimmed = String(url || "").trim().replace(/\/+$/, "");
  const match = trimmed.match(/github\.com\/([^/?#]+)/i);
  if (match) return `@${match[1]}`;
  return trimmed.replace(/^https?:\/\/(www\.)?/i, "") || "@christiansousadev";
};

export const resolveContacts = (contact, lang = "pt") => {
  const merged = { ...DEFAULT_CONTACT, ...(contact || {}) };
  const phone = (merged.phone || "").trim();
  const whatsappMessage =
    lang === "en"
      ? merged.whatsapp_message_en || DEFAULT_CONTACT.whatsapp_message_en
      : merged.whatsapp_message_pt || DEFAULT_CONTACT.whatsapp_message_pt;
  const telegram = normalizeTelegram(merged.telegram);
  const email = (merged.email || DEFAULT_CONTACT.email).trim();
  const linkedinUrl = (merged.linkedin || DEFAULT_CONTACT.linkedin).trim();
  const githubUrl = (merged.github || DEFAULT_CONTACT.github).trim();

  return {
    phone,
    phoneDigits: normalizePhoneDigits(phone),
    whatsappUrl: buildWhatsappUrl(phone, whatsappMessage),
    telegramUrl: telegram.url,
    telegramHandle: telegram.handle,
    email,
    linkedinUrl,
    linkedinHandle: extractLinkedinHandle(linkedinUrl),
    githubUrl,
    githubHandle: extractGithubHandle(githubUrl),
  };
};
