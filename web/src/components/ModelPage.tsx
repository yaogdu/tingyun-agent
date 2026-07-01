import { BrainCircuit, CheckCircle2, Edit3, KeyRound, Plus, Search, Sigma, Trash2, X } from 'lucide-react';
import { FormEvent, useMemo, useState } from 'react';
import { CatalogSnapshot, ModelOption } from '../api';

type ModelInput = {
  kind: 'llm' | 'embedding';
  name: string;
  description: string;
  provider: string;
  base_url: string;
  api_key: string;
  model: string;
  dimension?: number | null;
  batch_size: number;
  timeout_seconds: number;
};

type Props = {
  catalog: CatalogSnapshot | null;
  onCreate: (input: ModelInput) => void;
  onUpdate: (id: string, input: ModelInput) => void;
  onDelete: (id: string, kind: 'llm' | 'embedding') => void;
};

export function ModelPage({ catalog, onCreate, onUpdate, onDelete }: Props) {
  const [tab, setTab] = useState<'llm' | 'embedding'>('llm');
  const [query, setQuery] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const models = tab === 'llm' ? catalog?.llm_models ?? [] : catalog?.embedding_models ?? [];
  const editingModel = models.find((item) => item.id === editingId) ?? null;
  const filtered = useMemo(() => {
    const value = query.trim().toLowerCase();
    if (!value) return models;
    return models.filter((item) =>
      [item.name, item.provider, item.model, item.base_url, item.description].join(' ').toLowerCase().includes(value)
    );
  }, [models, query]);

  return (
    <section className="resource-home">
      <header className="resource-hero">
        <div>
          <h2>模型配置</h2>
          <p>统一维护 LLM 和 Embedding 模型；知识库和 Agent 只从这里选择模型。</p>
        </div>
        <span>{(catalog?.llm_models.length ?? 0) + (catalog?.embedding_models.length ?? 0)} 个模型</span>
      </header>

      <div className="model-header-row">
        <div className="model-tabs">
          <button className={tab === 'llm' ? 'active' : ''} type="button" onClick={() => setTab('llm')}>
            <BrainCircuit size={18} />
            LLM
          </button>
          <button className={tab === 'embedding' ? 'active' : ''} type="button" onClick={() => setTab('embedding')}>
            <Sigma size={18} />
            Embedding
          </button>
        </div>
        <label className="search-box">
          <Search size={18} />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索模型" />
        </label>
        <button className="primary-small" type="button" onClick={() => setCreating(true)}>
          <Plus size={17} />
          新增模型
        </button>
      </div>

      <section className="panel flat model-list-panel">
        <div className="model-list-head">
          <span>名称</span>
          <span>Provider</span>
          <span>Model</span>
          <span>Key</span>
          <span>{tab === 'embedding' ? '向量维度' : '超时秒数'}</span>
          <span>操作</span>
        </div>
        {filtered.map((item) => (
          <ModelListRow
            key={item.id}
            kind={tab}
            model={item}
            onEdit={() => setEditingId(item.id)}
            onDelete={() => onDelete(item.id, tab)}
          />
        ))}
        {!filtered.length && <p className="empty-mini model-empty">没有匹配的模型。</p>}
      </section>

      {(editingModel || creating) && (
        <ModelEditor
          key={`${tab}-${editingModel?.id ?? 'new'}-${creating ? 'create' : 'edit'}`}
          kind={tab}
          model={creating ? null : editingModel}
          onCreate={onCreate}
          onUpdate={onUpdate}
          onClose={() => {
            setEditingId(null);
            setCreating(false);
          }}
          onSaved={() => {
            setEditingId(null);
            setCreating(false);
          }}
        />
      )}
    </section>
  );
}

function ModelListRow({
  kind,
  model,
  onEdit,
  onDelete
}: {
  kind: 'llm' | 'embedding';
  model: ModelOption;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const keyNotRequired = kind === 'embedding' && model.provider === 'local_http';

  function confirmDelete() {
    if (!window.confirm(`确认删除模型「${model.name}」？`)) return;
    onDelete();
  }

  return (
    <div className="model-list-row">
      <div>
        <strong>{model.name}</strong>
        <small title={model.base_url}>{model.description || model.base_url}</small>
      </div>
      <span>{model.provider}</span>
      <span title={model.model}>{model.model}</span>
      <span className={`key-state ${model.api_key_configured || keyNotRequired ? 'ok' : 'warn'}`}>
        <KeyRound size={15} />
        {keyNotRequired ? '不需要' : model.api_key_configured ? '已配置' : '未配置'}
      </span>
      <span>{kind === 'embedding' ? model.dimension ?? '-' : `${model.timeout_seconds}s`}</span>
      <div className="row-actions">
        <button className="table-action" type="button" onClick={onEdit}>
          <Edit3 size={16} />
          编辑
        </button>
        <button className="table-action danger" type="button" onClick={confirmDelete}>
          <Trash2 size={16} />
          删除
        </button>
      </div>
    </div>
  );
}

function ModelEditor({
  kind,
  model,
  onCreate,
  onUpdate,
  onClose,
  onSaved
}: {
  kind: 'llm' | 'embedding';
  model: ModelOption | null;
  onCreate: Props['onCreate'];
  onUpdate: Props['onUpdate'];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState(() => (model ? toDraft(model, kind) : emptyDraft(kind)));
  const [formError, setFormError] = useState('');
  const title = model ? `编辑${kind === 'llm' ? ' LLM' : ' Embedding'} 模型` : `新增${kind === 'llm' ? ' LLM' : ' Embedding'} 模型`;
  const provider = draft.provider.trim();
  const isLocalEmbedding = kind === 'embedding' && provider === 'local_http';

  function submit(event: FormEvent) {
    event.preventDefault();
    setFormError('');
    if (!draft.name.trim()) {
      setFormError('请填写显示名称。');
      return;
    }
    if (!provider) {
      setFormError('请填写 Provider。');
      return;
    }
    if (!draft.base_url.trim()) {
      setFormError('请填写 Base URL。');
      return;
    }
    if (!draft.model.trim()) {
      setFormError('请填写模型名称。');
      return;
    }
    if (kind === 'embedding' && !Number(draft.dimension || 0)) {
      setFormError('请填写向量维度。');
      return;
    }
    const payload = normalizeDraft(draft, kind);
    if (model) {
      onUpdate(model.id, payload);
    } else {
      onCreate(payload);
      setDraft(emptyDraft(kind));
    }
    onSaved();
  }

  return (
    <div className="modal-backdrop" role="presentation">
      <section className="modal-panel" role="dialog" aria-modal="true" aria-label={title}>
        <header className="modal-head">
          <div>
            <h3>{title}</h3>
            <p>{kind === 'llm' ? 'Agent 会从这里选择问答模型。' : '知识库会从这里选择向量模型，维度必须和 Milvus collection 一致。'}</p>
          </div>
          <div className="modal-head-actions">
            {model?.api_key_configured && (
              <span className="key-state ok">
                <CheckCircle2 size={15} />
                Key 已配置
              </span>
            )}
            <button className="icon-action" type="button" onClick={onClose} title="关闭">
              <X size={18} />
            </button>
          </div>
        </header>

        <form className="model-form" onSubmit={submit}>
        {formError && <div className="form-error">{formError}</div>}
        <div className="form-grid two">
          <label>
            <span>显示名称</span>
            <input value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} placeholder="例如：DeepSeek V4 Flash" />
          </label>
          <label>
            <span>Provider</span>
            <input value={draft.provider} onChange={(event) => setDraft({ ...draft, provider: event.target.value })} placeholder="deepseek / openai_compatible / local_http" />
          </label>
        </div>

        <label>
          <span>描述</span>
          <input value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} placeholder="用于列表展示，说明这个模型的用途" />
        </label>

        <label>
          <span>Base URL</span>
          <input value={draft.base_url} onChange={(event) => setDraft({ ...draft, base_url: event.target.value })} placeholder="https://api.deepseek.com/v1" />
        </label>

        <label>
          <span>模型名称</span>
          <input value={draft.model} onChange={(event) => setDraft({ ...draft, model: event.target.value })} placeholder={kind === 'llm' ? 'deepseek-v4-flash' : 'BAAI/bge-small-zh-v1.5'} />
        </label>

        {isLocalEmbedding ? (
          <div className="form-note">当前 Provider 为 local_http，调用 Docker 内部 embedding 服务，不需要 API Key。</div>
        ) : (
          <label>
            <span>API Key</span>
            <input
              value={draft.api_key}
              onChange={(event) => setDraft({ ...draft, api_key: event.target.value })}
              placeholder={model ? '留空则保留当前 Key' : kind === 'embedding' ? '按 embedding 服务要求填写' : '请输入 DeepSeek API Key'}
              type="password"
            />
          </label>
        )}

        <div className={kind === 'embedding' ? 'form-grid three' : 'form-grid two'}>
          {kind === 'embedding' && (
            <label>
              <span>向量维度</span>
              <input value={draft.dimension} onChange={(event) => setDraft({ ...draft, dimension: event.target.value })} inputMode="numeric" placeholder="512" />
            </label>
          )}
          <label>
            <span>批量大小</span>
            <input value={draft.batch_size} onChange={(event) => setDraft({ ...draft, batch_size: event.target.value })} inputMode="numeric" placeholder="16" />
          </label>
          <label>
            <span>超时秒数</span>
            <input value={draft.timeout_seconds} onChange={(event) => setDraft({ ...draft, timeout_seconds: event.target.value })} inputMode="numeric" placeholder="60" />
          </label>
        </div>

        <button type="submit">
          {model ? <Edit3 size={17} /> : <Plus size={17} />}
          {model ? '保存模型' : '新增模型'}
        </button>
        </form>
      </section>
    </div>
  );
}

type Draft = {
  kind: 'llm' | 'embedding';
  name: string;
  description: string;
  provider: string;
  base_url: string;
  api_key: string;
  model: string;
  dimension: string;
  batch_size: string;
  timeout_seconds: string;
};

function toDraft(model: ModelOption, kind: 'llm' | 'embedding'): Draft {
  return {
    kind,
    name: model.name,
    description: model.description,
    provider: model.provider,
    base_url: model.base_url,
    api_key: '',
    model: model.model,
    dimension: model.dimension ? String(model.dimension) : '',
    batch_size: String(model.batch_size),
    timeout_seconds: String(model.timeout_seconds)
  };
}

function emptyDraft(kind: 'llm' | 'embedding'): Draft {
  return {
    kind,
    name: '',
    description: '',
    provider: kind === 'llm' ? 'deepseek' : 'local_http',
    base_url: kind === 'llm' ? 'https://api.deepseek.com/v1' : 'http://embedding:8000',
    api_key: '',
    model: kind === 'llm' ? 'deepseek-v4-flash' : 'BAAI/bge-small-zh-v1.5',
    dimension: kind === 'embedding' ? '512' : '',
    batch_size: '16',
    timeout_seconds: '60'
  };
}

function normalizeDraft(draft: Draft, kind: 'llm' | 'embedding'): ModelInput {
  const provider = draft.provider.trim();
  return {
    kind,
    name: draft.name.trim(),
    description: draft.description.trim(),
    provider,
    base_url: draft.base_url.trim(),
    api_key: kind === 'embedding' && provider === 'local_http' ? '' : draft.api_key.trim(),
    model: draft.model.trim(),
    dimension: kind === 'embedding' ? Number(draft.dimension || 0) : null,
    batch_size: Number(draft.batch_size || 16),
    timeout_seconds: Number(draft.timeout_seconds || 60)
  };
}
