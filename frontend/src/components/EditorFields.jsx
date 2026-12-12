import { Children, cloneElement, isValidElement, useId, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown, Trash2, X } from "lucide-react";
import { EASE_OUT } from "../utils/motion";

const MAX_ROW_TAGS = 4;

export function AccordionItem({
  title,
  placeholderTitle,
  subtitle,
  badge,
  tags,
  isOpen,
  onToggle,
  onDelete,
  deleteLabel,
  children,
}) {
  return (
    <div className={`accordion-item ${isOpen ? "is-open" : ""}`}>
      <div className="accordion-row">
        <button
          type="button"
          className="accordion-toggle"
          onClick={onToggle}
          aria-expanded={isOpen}
        >
          <span className="accordion-heading">
            <span
              className={`accordion-title ${
                !title ? "accordion-title--placeholder" : ""
              }`}
            >
              {title || placeholderTitle}
            </span>
            {subtitle && <span className="accordion-subtitle">{subtitle}</span>}
          </span>
          {tags?.length > 0 && (
            <span className="accordion-tags" aria-hidden="true">
              {tags.slice(0, MAX_ROW_TAGS).map((tag, idx) => (
                <span key={`${tag}-${idx}`} className="accordion-tag">
                  {tag}
                </span>
              ))}
              {tags.length > MAX_ROW_TAGS && (
                <span className="accordion-tag accordion-tag--more">
                  +{tags.length - MAX_ROW_TAGS}
                </span>
              )}
            </span>
          )}
          {badge && <span className="badge-neutral">{badge}</span>}
        </button>
        <span className="accordion-actions">
          <TrashButton onClick={onDelete} label={deleteLabel} />
          <button
            type="button"
            className="btn-icon accordion-chevron"
            onClick={onToggle}
            aria-label={isOpen ? "Recolher" : "Expandir"}
            aria-expanded={isOpen}
          >
            <ChevronDown size={16} />
          </button>
        </span>
      </div>
      <AnimatePresence initial={false}>
        {isOpen && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.32, ease: EASE_OUT }}
            className="accordion-body-wrap"
          >
            <div className="accordion-body">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export function ChipInput({ id, tags, onAdd, onRemove, onRename }) {
  const [draft, setDraft] = useState("");

  const commit = () => {
    const value = draft.trim();
    if (!value) return;
    onAdd(value);
    setDraft("");
  };

  return (
    <div className="editor-chip-list">
      {tags.map((tag, idx) => (
        <span key={`tag-${idx}`} className="editor-chip">
          <input
            className="editor-chip-input"
            value={tag}
            aria-label={`Editar tag ${idx + 1}`}
            onChange={(e) => onRename(idx, e.target.value)}
            style={{ width: `${Math.max(tag.length * 7.8, 28)}px` }}
          />
          <button
            type="button"
            className="editor-chip-remove"
            onClick={() => onRemove(idx)}
            aria-label={`Remover tag ${tag || idx + 1}`}
          >
            <X size={12} />
          </button>
        </span>
      ))}
      <input
        id={id}
        aria-label="Adicionar tag"
        className="editor-chip-add-input"
        placeholder="Digitar tag + Enter…"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            commit();
          }
        }}
      />
    </div>
  );
}

export function Field({ label, full = false, children }) {
  const id = useId();
  function labelInputs(nodes) {
    return Children.map(nodes, (node) => {
      if (!isValidElement(node)) return node;
      if ((["input", "textarea", "select"].includes(node.type) || node.type === ChipInput) && node.props.type !== "file") {
        return cloneElement(node, { id });
      }
      if (typeof node.type === "string" && node.props.children) {
        return cloneElement(node, {}, labelInputs(node.props.children));
      }
      return node;
    });
  }
  const controls = labelInputs(children);
  return (
    <div className={`field-group ${full ? "field-group--full" : ""}`}>
      <label htmlFor={id} className="field-label">{label}</label>
      {controls}
    </div>
  );
}

export function TrashButton({ onClick, label, size = 15 }) {
  return (
    <button
      type="button"
      className="btn-icon btn-icon--danger-hover"
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
      aria-label={label}
      title={label}
    >
      <Trash2 size={size} />
    </button>
  );
}

export function EmptyHint({ text }) {
  return <p className="editor-empty-hint">{text}</p>;
}
