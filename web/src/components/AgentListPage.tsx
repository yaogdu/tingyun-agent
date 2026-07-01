import { Bot, ChevronLeft, Plus, Save, Search, Trash2, X } from 'lucide-react';
import { FormEvent, useEffect, useMemo, useState } from 'react';
import { AgentDefinition, AskResponse, CatalogSnapshot, ChatMessage, StatusResponse } from '../api';
import { ChatPanel } from './ChatPanel';

type Props = {
  catalog: CatalogSnapshot | null;
  selectedId: string;
  detailId: string;
  selectedKnowledgeBaseId: string;
  status: StatusResponse | null;
  history: ChatMessage[];
  latest: AskResponse | null;
  loading: boolean;
  onSelect: (id: string) => void;
  onBack: () => void;
  onCreate: (input: {
    name: string;
    description: string;
    knowledge_base_id: string;
    llm_model_id: string;
    example_questions: string[];
    top_k?: number;
    min_score?: number;
  }) => void;
  onUpdate: (id: string, input: {
    name: string;
    description: string;
    knowledge_base_id: string;
    llm_model_id: string;
    example_questions: string[];
    top_k?: number;
    min_score?: number;
  }) => void;
  onDelete: (id: string) => void;
  onAsk: (question: string) => void;
};

export function AgentListPage({
  catalog,
  selectedId,
  detailId,
  selectedKnowledgeBaseId,
  status,
  history,
  latest,
  loading,
  onSelect,
  onBack,
  onCreate,
  onUpdate,
  onDelete,
  onAsk
}: Props) {
  const [query, setQuery] = useState('');
  const [creating, setCreating] = useState(false);
  const selected =
    catalog?.agents.find((item) => item.id === (detailId || selectedId)) ??
    catalog?.agents.find((item) => item.id === selectedId) ??
    catalog?.agents[0] ??
    null;
  const filtered = useMemo(() => {
    const value = query.trim().toLowerCase();
    if (!value) return catalog?.agents ?? [];
    return (catalog?.agents ?? []).filter((item) =>
      [item.name, item.description, item.knowledge_base_id, item.llm_model_id].join(' ').toLowerCase().includes(value)
    );
  }, [catalog, query]);

  function openAgent(id: string) {
    onSelect(id);
  }

  if (detailId && selected) {
    return (
      <AgentDetail
        agent={selected}
        catalog={catalog}
        history={history}
        latest={latest}
        loading={loading}
        status={status}
        onUpdate={onUpdate}
        onDelete={onDelete}
        onAsk={onAsk}
        onBack={onBack}
      />
    );
  }

  return (
    <section className="resource-home">
      <header className="resource-hero slim">
        <div>
          <h2>Agent</h2>
          <p>Agent 绑定知识库和 LLM 模型，保存预置问题，并在详情页直接聊天验证。</p>
        </div>
        <span>{catalog?.agents.length ?? 0} 个 Agent</span>
      </header>

      <div className="resource-toolbar">
        <label className="search-box">
          <Search size={18} />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索 Agent" />
        </label>
        <button className="primary-small" type="button" onClick={() => setCreating(true)}>
          <Plus size={17} />
          新建 Agent
        </button>
      </div>

      <div className="agent-grid">
        {filtered.map((item) => (
          <div
            className="agent-card"
            key={item.id}
            role="button"
            tabIndex={0}
            onClick={() => openAgent(item.id)}
            onKeyDown={(event) => {
              if (event.key !== 'Enter' && event.key !== ' ') return;
              event.preventDefault();
              openAgent(item.id);
            }}
          >
            <div className="agent-card-head">
              <div className="mini-mark">TY</div>
              <strong>{item.name}</strong>
              <span>{modelName(catalog, item.llm_model_id, 'llm')}</span>
            </div>
            <p>{item.description || item.id}</p>
            <div className="agent-card-meta">
              <span>{knowledgeBaseName(catalog, item.knowledge_base_id)}</span>
              <span>详情页配置</span>
            </div>
          </div>
        ))}
      </div>

      {creating && (
        <CreateAgentDialog
          catalog={catalog}
          selectedKnowledgeBaseId={selectedKnowledgeBaseId}
          onClose={() => setCreating(false)}
          onCreate={(input) => {
            onCreate(input);
            setCreating(false);
          }}
        />
      )}
    </section>
  );
}

function AgentDetail({
  agent,
  catalog,
  status,
  history,
  latest,
  loading,
  onAsk,
  onUpdate,
  onDelete,
  onBack
}: {
  agent: AgentDefinition;
  catalog: CatalogSnapshot | null;
  status: StatusResponse | null;
  history: ChatMessage[];
  latest: AskResponse | null;
  loading: boolean;
  onAsk: (question: string) => void;
  onUpdate: Props['onUpdate'];
  onDelete: Props['onDelete'];
  onBack: () => void;
}) {
  const examples = agent.example_questions;

  return (
    <section className="agent-detail-shell">
      <div className="agent-config-pane">
        <header className="breadcrumb-bar">
          <button type="button" onClick={onBack}>
            <ChevronLeft size={18} />
            全部
          </button>
          <button
            className="breadcrumb-danger"
            type="button"
            onClick={() => {
              if (!window.confirm(`确认删除 Agent「${agent.name}」？`)) return;
              onDelete(agent.id);
            }}
          >
            <Trash2 size={16} />
            删除
          </button>
        </header>

        <section className="panel flat hero-panel">
          <div className="agent-title-row">
            <div className="mini-mark">TY</div>
            <div>
              <h2>{agent.name}</h2>
              <p>{agent.description || agent.id}</p>
            </div>
          </div>
        </section>

        <section className="panel flat warning-panel">
          Agent 当前用于演示和调试，生产环境应补充权限、限流、审计和更严格的发布流程。
        </section>

        <AgentSettings catalog={catalog} agent={agent} onUpdate={onUpdate} />

      </div>

      <div className="agent-preview-pane">
        <ChatPanel
          agent={agent}
          history={history}
          latest={latest}
          status={status}
          loading={loading}
          examples={examples}
          onSubmit={onAsk}
        />
      </div>
    </section>
  );
}

function CreateAgentDialog({
  catalog,
  selectedKnowledgeBaseId,
  onClose,
  onCreate
}: {
  catalog: CatalogSnapshot | null;
  selectedKnowledgeBaseId: string;
  onClose: () => void;
  onCreate: Props['onCreate'];
}) {
  const defaultLlm = catalog?.llm_models[0]?.id ?? '';
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [knowledgeBaseId, setKnowledgeBaseId] = useState(selectedKnowledgeBaseId);
  const [llmModelId, setLlmModelId] = useState(defaultLlm);
  const [questions, setQuestions] = useState('');
  const [topK, setTopK] = useState('5');
  const [minScore, setMinScore] = useState('0.35');

  useEffect(() => {
    if (selectedKnowledgeBaseId && !knowledgeBaseId) setKnowledgeBaseId(selectedKnowledgeBaseId);
    if (!llmModelId && defaultLlm) setLlmModelId(defaultLlm);
  }, [defaultLlm, knowledgeBaseId, llmModelId, selectedKnowledgeBaseId]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim() || !knowledgeBaseId || !llmModelId) return;
    onCreate({
      name: name.trim(),
      description: description.trim(),
      knowledge_base_id: knowledgeBaseId,
      llm_model_id: llmModelId,
      example_questions: questions
        .split('\n')
        .map((item) => item.trim())
        .filter(Boolean),
      top_k: Number(topK || 5),
      min_score: Number(minScore || 0.35)
    });
    setName('');
    setDescription('');
    setQuestions('');
  }

  return (
    <div className="modal-backdrop" role="presentation">
      <section className="modal-panel wide" role="dialog" aria-modal="true" aria-label="新建 Agent">
        <header className="modal-head">
          <div>
            <h3>新建 Agent</h3>
            <p>创建时先绑定知识库和 LLM 模型，后续可以在详情页继续调整检索参数和预置问题。</p>
          </div>
          <button className="icon-action" type="button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </header>
        <form className="settings-form agent-create-form" onSubmit={submit}>
        <div className="settings-grid two">
          <label>
            <span>Agent 名称</span>
            <input value={name} onChange={(event) => setName(event.target.value)} placeholder="例如：发布流程问答 Agent" />
          </label>
          <label>
            <span>知识库</span>
            <select value={knowledgeBaseId} onChange={(event) => setKnowledgeBaseId(event.target.value)}>
              {(catalog?.knowledge_bases ?? []).map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="settings-grid two">
          <label>
            <span>LLM 模型</span>
            <select value={llmModelId} onChange={(event) => setLlmModelId(event.target.value)}>
              {(catalog?.llm_models ?? []).map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          <div className="settings-grid two compact-pair">
            <label>
              <span>Top K</span>
              <input value={topK} onChange={(event) => setTopK(event.target.value)} inputMode="numeric" />
            </label>
            <label>
              <span>最低分数</span>
              <input value={minScore} onChange={(event) => setMinScore(event.target.value)} inputMode="decimal" />
            </label>
          </div>
        </div>
        <label>
          <span>描述</span>
          <textarea value={description} onChange={(event) => setDescription(event.target.value)} placeholder="说明 Agent 的服务对象和能力范围" rows={3} />
        </label>
        <label>
          <span>预置问题</span>
          <textarea value={questions} onChange={(event) => setQuestions(event.target.value)} placeholder="每行一个，详情页聊天区会展示为快捷问题" rows={4} />
        </label>
        <button type="submit">
          <Plus size={17} />
          创建 Agent
        </button>
        </form>
      </section>
    </div>
  );
}

function AgentSettings({
  catalog,
  agent,
  onUpdate
}: {
  catalog: CatalogSnapshot | null;
  agent: AgentDefinition;
  onUpdate: Props['onUpdate'];
}) {
  const [name, setName] = useState(agent.name);
  const [description, setDescription] = useState(agent.description);
  const [knowledgeBaseId, setKnowledgeBaseId] = useState(agent.knowledge_base_id);
  const [llmModelId, setLlmModelId] = useState(agent.llm_model_id);
  const [topK, setTopK] = useState(String(agent.top_k));
  const [minScore, setMinScore] = useState(String(agent.min_score));
  const [questions, setQuestions] = useState(agent.example_questions.join('\n'));

  useEffect(() => {
    setName(agent.name);
    setDescription(agent.description);
    setKnowledgeBaseId(agent.knowledge_base_id);
    setLlmModelId(agent.llm_model_id);
    setTopK(String(agent.top_k));
    setMinScore(String(agent.min_score));
    setQuestions(agent.example_questions.join('\n'));
  }, [agent]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim() || !knowledgeBaseId || !llmModelId) return;
    onUpdate(agent.id, {
      name: name.trim(),
      description: description.trim(),
      knowledge_base_id: knowledgeBaseId,
      llm_model_id: llmModelId,
      example_questions: questions
        .split('\n')
        .map((item) => item.trim())
        .filter(Boolean),
      top_k: Number(topK || agent.top_k),
      min_score: Number(minScore || agent.min_score)
    });
  }

  return (
    <section className="panel flat">
      <div className="panel-title">
        <Bot size={18} />
        <span>Agent 配置</span>
      </div>
      <form className="settings-form" onSubmit={submit}>
        <label>
          <span>名称</span>
          <input value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label>
          <span>描述</span>
          <textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={3} />
        </label>
        <label>
          <span>知识库</span>
          <select value={knowledgeBaseId} onChange={(event) => setKnowledgeBaseId(event.target.value)}>
            {(catalog?.knowledge_bases ?? []).map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>LLM 模型</span>
          <select value={llmModelId} onChange={(event) => setLlmModelId(event.target.value)}>
            {(catalog?.llm_models ?? []).map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <div className="settings-grid two">
          <label>
            <span>Top K</span>
            <input value={topK} onChange={(event) => setTopK(event.target.value)} inputMode="numeric" />
          </label>
          <label>
            <span>最低分数</span>
            <input value={minScore} onChange={(event) => setMinScore(event.target.value)} inputMode="decimal" />
          </label>
        </div>
        <label>
          <span>预置问题</span>
          <textarea value={questions} onChange={(event) => setQuestions(event.target.value)} rows={5} />
        </label>
        <button type="submit">
          <Save size={17} />
          保存配置
        </button>
      </form>
    </section>
  );
}

function modelName(catalog: CatalogSnapshot | null, modelId: string | undefined, kind: 'llm' | 'embedding') {
  const models = kind === 'llm' ? catalog?.llm_models : catalog?.embedding_models;
  return models?.find((item) => item.id === modelId)?.name ?? modelId ?? '-';
}

function knowledgeBaseName(catalog: CatalogSnapshot | null, id: string) {
  return catalog?.knowledge_bases.find((item) => item.id === id)?.name ?? id;
}
