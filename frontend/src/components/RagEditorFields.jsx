import { useState } from "react";
import { Plus } from "lucide-react";
import { AccordionItem, EmptyHint, Field, TrashButton } from "./EditorFields";

const PROMPT_SOFT_LIMIT = 600;

const preview = (text, max = 76) => {
  if (!text) return "";
  const trimmed = text.trim();
  return trimmed.length > max ? `${trimmed.slice(0, max).trim()}…` : trimmed;
};

export default function RagEditorFields({ data, onChange }) {
  const [expandedItem, setExpandedItem] = useState(null);

  function changeField(group, field, value) {
    onChange({ ...data, [group]: { ...data[group], [field]: value } });
  }

  function addItem(list, record) {
    const items = data[list] || [];
    if (record) {
      onChange({ ...data, [list]: [record, ...items] });
      setExpandedItem(record);
    } else {
      onChange({ ...data, [list]: [...items, ""] });
    }
  }

  function changeItem(list, index, value) {
    const items = [...data[list]];
    if (expandedItem === items[index]) setExpandedItem(value);
    items[index] = value;
    onChange({ ...data, [list]: items });
  }

  function removeItem(list, index) {
    if (expandedItem === data[list][index]) setExpandedItem(null);
    onChange({ ...data, [list]: data[list].filter((_, i) => i !== index) });
  }

  return (
    <div className="editor-section">
      <div className="editor-rag-columns">
        <div className="editor-rag-col">
          <div className="editor-static-card">
            <h4 className="editor-section-title">Dados pessoais</h4>
            <Field label="Nome">
              <input
                className="form-input"
                value={data?.dados_pessoais?.nome || ""}
                onChange={(e) => changeField("dados_pessoais", "nome", e.target.value)}
              />
            </Field>
            <Field label="Localização">
              <input
                className="form-input"
                value={data?.dados_pessoais?.localizacao || ""}
                onChange={(e) => changeField("dados_pessoais", "localizacao", e.target.value)}
              />
            </Field>
            <Field label="Perfil técnico">
              <textarea
                className="form-input field-textarea"
                value={data?.dados_pessoais?.perfil || ""}
                onChange={(e) => changeField("dados_pessoais", "perfil", e.target.value)}
              />
            </Field>
          </div>

          <div className="editor-static-card">
            <h4 className="editor-section-title">Contatos</h4>
            <Field label="E-mail">
              <input
                className="form-input"
                value={data?.contatos?.email || ""}
                onChange={(e) => changeField("contatos", "email", e.target.value)}
              />
            </Field>
            <Field label="Telefone / WhatsApp">
              <input
                className="form-input"
                type="tel"
                placeholder="+55 85 99999-9999"
                value={data?.contatos?.telefone || ""}
                onChange={(e) => changeField("contatos", "telefone", e.target.value)}
              />
            </Field>
            <Field label="Telegram">
              <input
                className="form-input"
                placeholder="@christiansousadev"
                value={data?.contatos?.telegram || ""}
                onChange={(e) => changeField("contatos", "telegram", e.target.value)}
              />
            </Field>
            <Field label="LinkedIn">
              <input
                className="form-input"
                value={data?.contatos?.linkedin || ""}
                onChange={(e) => changeField("contatos", "linkedin", e.target.value)}
              />
            </Field>
            <Field label="GitHub">
              <input
                className="form-input"
                value={data?.contatos?.github || ""}
                onChange={(e) => changeField("contatos", "github", e.target.value)}
              />
            </Field>
            <Field label="Site principal">
              <input
                className="form-input"
                value={data?.contatos?.portfolio_web || ""}
                onChange={(e) => changeField("contatos", "portfolio_web", e.target.value)}
              />
            </Field>
          </div>
        </div>

        <div className="editor-rag-col">
          <div className="editor-static-card">
            <h4 className="editor-section-title">Diretrizes do assistente (System Prompt)</h4>
            <Field label="Instruções de comportamento">
              <textarea
                className="form-input field-textarea field-textarea--tall"
                value={data?.instrucoes_ia || ""}
                onChange={(e) => onChange({ ...data, instrucoes_ia: e.target.value })}
              />
            </Field>
            <div className="prompt-meta">
              <span>
                Escreva em terceira pessoa (&ldquo;O Christian atua em...&rdquo;) e evite repetir listas já presentes abaixo.
              </span>
              <span className="prompt-meta-count">
                {(data?.instrucoes_ia || "").length} / {PROMPT_SOFT_LIMIT}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div className="editor-grid-2">
        <div className="editor-section">
          <div className="editor-section-head">
            <h4 className="editor-section-title">Habilidades técnicas (RAG)</h4>
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => addItem("habilidades_tecnicas")}
            >
              <Plus size={14} />
              <span>Adicionar</span>
            </button>
          </div>
          <div className="editor-tag-list">
            {data?.habilidades_tecnicas?.map((item, idx) => (
              <div key={`hab-${idx}`} className="editor-tag-row">
                <input aria-label={"Habilidade " + (idx + 1)}
                  className="form-input"
                  value={item}
                  onChange={(e) => changeItem("habilidades_tecnicas", idx, e.target.value)}
                />
                <TrashButton
                  onClick={() => removeItem("habilidades_tecnicas", idx)}
                  label="Remover habilidade"
                />
              </div>
            ))}
            {!data?.habilidades_tecnicas?.length && (
              <EmptyHint text="Nenhuma habilidade cadastrada." />
            )}
          </div>
        </div>

        <div className="editor-section">
          <div className="editor-section-head">
            <h4 className="editor-section-title">Governança e processos (RAG)</h4>
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => addItem("governanca_e_processos")}
            >
              <Plus size={14} />
              <span>Adicionar</span>
            </button>
          </div>
          <div className="editor-tag-list">
            {data?.governanca_e_processos?.map((item, idx) => (
              <div key={`gov-${idx}`} className="editor-tag-row">
                <input aria-label={"Processo " + (idx + 1)}
                  className="form-input"
                  value={item}
                  onChange={(e) => changeItem("governanca_e_processos", idx, e.target.value)}
                />
                <TrashButton
                  onClick={() => removeItem("governanca_e_processos", idx)}
                  label="Remover item"
                />
              </div>
            ))}
            {!data?.governanca_e_processos?.length && (
              <EmptyHint text="Nenhum item cadastrado." />
            )}
          </div>
        </div>
      </div>

      <div className="editor-section">
        <div className="editor-section-head">
          <h4 className="editor-section-title">Experiências profissionais (Resumo IA)</h4>
          <button
            type="button"
            className="btn-secondary btn-sm"
            onClick={() => addItem("experiencias_profissionais", { empresa: "", resumo_tecnico: "" })}
          >
            <Plus size={14} />
            <span>Adicionar resumo</span>
          </button>
        </div>
        <div className="accordion-list">
          {data?.experiencias_profissionais?.map((item, idx) => (
            <AccordionItem
              key={idx}
              title={item.empresa}
              placeholderTitle="Nova experiência"
              subtitle={preview(item.resumo_tecnico) || "Sem resumo técnico"}
              isOpen={expandedItem === item}
              onToggle={() => setExpandedItem(expandedItem === item ? null : item)}
              onDelete={() => removeItem("experiencias_profissionais", idx)}
              deleteLabel="Remover experiência"
            >
              <div className="editor-item-grid editor-item-grid--2">
                <Field label="Empresa">
                  <input
                    className="form-input"
                    value={item.empresa || ""}
                    onChange={(e) => changeItem("experiencias_profissionais", idx, { ...item, empresa: e.target.value })}
                  />
                </Field>
                <Field label="Resumo técnico" full>
                  <textarea
                    className="form-input field-textarea"
                    value={item.resumo_tecnico || ""}
                    onChange={(e) => changeItem("experiencias_profissionais", idx, { ...item, resumo_tecnico: e.target.value })}
                  />
                </Field>
              </div>
            </AccordionItem>
          ))}
          {!data?.experiencias_profissionais?.length && (
            <EmptyHint text="Nenhum resumo cadastrado." />
          )}
        </div>
      </div>

      <div className="editor-section">
        <div className="editor-section-head">
          <h4 className="editor-section-title">Projetos de destaque (Resumo IA)</h4>
          <button
            type="button"
            className="btn-secondary btn-sm"
            onClick={() => addItem("projetos_destaque", { nome: "", descricao: "", github: "" })}
          >
            <Plus size={14} />
            <span>Adicionar projeto</span>
          </button>
        </div>
        <div className="accordion-list">
          {data?.projetos_destaque?.map((item, idx) => (
            <AccordionItem
              key={idx}
              title={item.nome}
              placeholderTitle="Novo projeto"
              subtitle={preview(item.descricao) || "Sem descrição"}
              isOpen={expandedItem === item}
              onToggle={() => setExpandedItem(expandedItem === item ? null : item)}
              onDelete={() => removeItem("projetos_destaque", idx)}
              deleteLabel="Remover projeto"
            >
              <div className="editor-item-grid">
                <Field label="Nome">
                  <input
                    className="form-input"
                    value={item.nome || ""}
                    onChange={(e) => changeItem("projetos_destaque", idx, { ...item, nome: e.target.value })}
                  />
                </Field>
                <Field label="URL do GitHub">
                  <input
                    className="form-input"
                    value={item.github || ""}
                    onChange={(e) => changeItem("projetos_destaque", idx, { ...item, github: e.target.value })}
                  />
                </Field>
                <Field label="Descrição técnica" full>
                  <textarea
                    className="form-input field-textarea"
                    value={item.descricao || ""}
                    onChange={(e) => changeItem("projetos_destaque", idx, { ...item, descricao: e.target.value })}
                  />
                </Field>
              </div>
            </AccordionItem>
          ))}
          {!data?.projetos_destaque?.length && (
            <EmptyHint text="Nenhum projeto cadastrado." />
          )}
        </div>
      </div>
    </div>
  );
}
