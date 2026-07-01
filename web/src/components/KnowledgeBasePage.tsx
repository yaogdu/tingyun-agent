import { ChevronLeft, Database, FileText, FileUp, FolderPlus, Plus, RefreshCw, Save, Search, Trash2, X } from 'lucide-react';
import { FormEvent, useEffect, useMemo, useState } from 'react';
import { CatalogSnapshot, KnowledgeBase, KnowledgeDocument, StatusResponse } from '../api';

type Props = {
  catalog: CatalogSnapshot | null;
  status: StatusResponse | null;
  documents: KnowledgeDocument[];
  selectedId: string;
  detailId: string;
  onSelect: (id: string) => void;
  onBack: () => void;
  onCreate: (input: { name: string; description: string; embedding_model_id: string }) => void;
  onUpdate: (id: string, input: { name: string; description: string; embedding_model_id: string }) => void;
  onDelete: (id: string) => void;
  onReindex: (id: string) => void;
  onUpload: (id: string, file: File) => void;
};

export function KnowledgeBasePage({
  catalog,
  status,
  documents,
  selectedId,
  detailId,
  onSelect,
  onBack,
  onCreate,
  onUpdate,
  onDelete,
  onReindex,
  onUpload
}: Props) {
  const [query, setQuery] = useState('');
  const [creating, setCreating] = useState(false);
  const selected =
    catalog?.knowledge_bases.find((item) => item.id === (detailId || selectedId)) ??
    catalog?.knowledge_bases.find((item) => item.id === selectedId) ??
    catalog?.knowledge_bases[0] ??
    null;
  const filtered = useMemo(() => {
    const value = query.trim().toLowerCase();
    if (!value) return catalog?.knowledge_bases ?? [];
    return (catalog?.knowledge_bases ?? []).filter((item) =>
      [item.name, item.description, item.embedding_model_id].join(' ').toLowerCase().includes(value)
    );
  }, [catalog, query]);

  function openKnowledgeBase(id: string) {
    onSelect(id);
  }

  if (detailId && selected) {
    return (
      <KnowledgeBaseDetail
        catalog={catalog}
        documents={documents}
        knowledgeBase={selected}
        status={status}
        onBack={onBack}
        onUpdate={onUpdate}
        onDelete={onDelete}
        onReindex={onReindex}
        onUpload={onUpload}
      />
    );
  }

  return (
    <section className="resource-home">
      <header className="resource-hero">
        <div>
          <h2>我的知识库</h2>
          <p>先管理文档集合和 Embedding 模型，再把知识库绑定到 Agent。</p>
        </div>
        <span>{catalog?.knowledge_bases.length ?? 0} 个知识库</span>
      </header>

      <div className="resource-toolbar">
        <label className="search-box">
          <Search size={18} />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索知识库" />
        </label>
        <button className="primary-small" type="button" onClick={() => setCreating(true)}>
          <Plus size={17} />
          新建知识库
        </button>
      </div>

      <div className="kb-card-grid">
        {filtered.map((item) => (
          <button className="kb-card" key={item.id} type="button" onClick={() => openKnowledgeBase(item.id)}>
            <div className="kb-card-head">
              <div className="mini-mark">TY</div>
              <div>
                <strong>{item.name}</strong>
                <span>通用知识库</span>
              </div>
            </div>
            <p>{item.description || item.id}</p>
            <div className="kb-card-meta">
              <span>
                <Database size={16} />
                {modelName(catalog, item.embedding_model_id, 'embedding')}
              </span>
            </div>
          </button>
        ))}
      </div>

      {creating && (
        <CreateKnowledgeBaseDialog
          catalog={catalog}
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

function KnowledgeBaseDetail({
  catalog,
  documents,
  knowledgeBase,
  status,
  onBack,
  onUpdate,
  onDelete,
  onReindex,
  onUpload
}: {
  catalog: CatalogSnapshot | null;
  documents: KnowledgeDocument[];
  knowledgeBase: KnowledgeBase;
  status: StatusResponse | null;
  onBack: () => void;
  onUpdate: Props['onUpdate'];
  onDelete: Props['onDelete'];
  onReindex: Props['onReindex'];
  onUpload: Props['onUpload'];
}) {
  const [query, setQuery] = useState('');
  const filtered = useMemo(() => {
    const value = query.trim().toLowerCase();
    if (!value) return documents;
    return documents.filter((item) => [item.title, item.source_type, item.object_key].join(' ').toLowerCase().includes(value));
  }, [documents, query]);
  const embedding = modelName(catalog, knowledgeBase.embedding_model_id, 'embedding');
  const indexProgress = indexProgressOf(status, documents.length);

  return (
    <section className="detail-shell">
      <div className="detail-main">
        <header className="breadcrumb-bar">
          <button type="button" onClick={onBack}>
            <ChevronLeft size={18} />
            根目录
          </button>
          <span>/</span>
          <strong>{knowledgeBase.name}</strong>
          <button
            className="breadcrumb-danger"
            type="button"
            onClick={() => {
              if (!window.confirm(`确认删除知识库「${knowledgeBase.name}」？`)) return;
              onDelete(knowledgeBase.id);
            }}
          >
            <Trash2 size={16} />
            删除
          </button>
        </header>

        <section className="data-section">
          <div className="section-title-row">
            <div>
              <h3>文件({filtered.length})</h3>
              <p>本地目录和上传文件都会在重建索引时写入 MinIO 并生成向量。</p>
            </div>
            <div className="section-actions">
              <label className="secondary-action">
                <input
                  type="file"
                  accept=".md,.txt"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) onUpload(knowledgeBase.id, file);
                    event.currentTarget.value = '';
                  }}
                />
                <FileUp size={17} />
                导入
              </label>
              <button className="primary-small blue" type="button" onClick={() => onReindex(knowledgeBase.id)}>
                <RefreshCw size={16} />
                重建索引
              </button>
            </div>
          </div>

          <div className="resource-toolbar compact">
            <label className="search-box">
              <Search size={18} />
              <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索文件" />
            </label>
          </div>

          <div className="document-table">
            <div className="document-row header">
              <span>名称</span>
              <span>来源</span>
              <span>大小</span>
              <span>状态</span>
            </div>
            {filtered.map((item) => (
              <div className="document-row" key={item.id}>
                <div className="doc-name">
                  <FileText size={22} />
                  <div>
                    <strong>{item.title}</strong>
                    <small>{item.object_key}</small>
                  </div>
                </div>
                <span>{item.source_type === 'upload' ? '上传文件' : '本地目录'}</span>
                <span>{formatBytes(item.size)}</span>
                <FileIndexStatus progress={indexProgress} />
              </div>
            ))}
            {!filtered.length && <p className="empty-mini table-empty">当前知识库还没有文档。</p>}
          </div>
        </section>
      </div>

      <aside className="detail-side">
        <KnowledgeBaseSettings catalog={catalog} knowledgeBase={knowledgeBase} onUpdate={onUpdate} />

        <section className="panel flat">
          <div className="config-list">
            <ConfigRow label="知识库 ID" value={knowledgeBase.id} />
            <ConfigRow label="文档" value={String(status?.documents ?? documents.length)} />
            <ConfigRow label="Chunk" value={String(status?.chunks ?? '-')} />
            <ConfigRow label="Collection" value={knowledgeBase.collection} />
            <ConfigRow label="索引模型" value={embedding} />
          </div>
        </section>

        <section className="panel flat">
          <div className="panel-title">
            <FolderPlus size={18} />
            <span>本地目录</span>
          </div>
          <code>{knowledgeBase.source_path}</code>
          <code>{knowledgeBase.upload_path}</code>
        </section>
      </aside>
    </section>
  );
}

function CreateKnowledgeBaseDialog({
  catalog,
  onClose,
  onCreate
}: {
  catalog: CatalogSnapshot | null;
  onClose: () => void;
  onCreate: Props['onCreate'];
}) {
  const defaultEmbedding = catalog?.embedding_models[0]?.id ?? '';
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [embeddingModelId, setEmbeddingModelId] = useState(defaultEmbedding);

  useEffect(() => {
    if (!embeddingModelId && defaultEmbedding) setEmbeddingModelId(defaultEmbedding);
  }, [defaultEmbedding, embeddingModelId]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim() || !embeddingModelId) return;
    onCreate({ name: name.trim(), description: description.trim(), embedding_model_id: embeddingModelId });
    setName('');
    setDescription('');
  }

  return (
    <div className="modal-backdrop" role="presentation">
      <section className="modal-panel" role="dialog" aria-modal="true" aria-label="新建知识库">
        <header className="modal-head">
          <div>
            <h3>新建知识库</h3>
            <p>创建后进入详情页上传文件、重建索引，并可随时调整 Embedding 模型。</p>
          </div>
          <button className="icon-action" type="button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </header>
        <form className="settings-form" onSubmit={submit}>
          <label>
            <span>知识库名称</span>
            <input value={name} onChange={(event) => setName(event.target.value)} placeholder="例如：发布流程知识库" />
          </label>
          <label>
            <span>Embedding 模型</span>
            <select value={embeddingModelId} onChange={(event) => setEmbeddingModelId(event.target.value)}>
              {(catalog?.embedding_models ?? []).map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>描述</span>
            <textarea value={description} onChange={(event) => setDescription(event.target.value)} placeholder="说明知识库覆盖的业务范围" rows={4} />
          </label>
          <button type="submit">
            <Plus size={17} />
            创建知识库
          </button>
        </form>
      </section>
    </div>
  );
}

function KnowledgeBaseSettings({
  catalog,
  knowledgeBase,
  onUpdate
}: {
  catalog: CatalogSnapshot | null;
  knowledgeBase: KnowledgeBase;
  onUpdate: Props['onUpdate'];
}) {
  const [name, setName] = useState(knowledgeBase.name);
  const [description, setDescription] = useState(knowledgeBase.description);
  const [embeddingModelId, setEmbeddingModelId] = useState(knowledgeBase.embedding_model_id);

  useEffect(() => {
    setName(knowledgeBase.name);
    setDescription(knowledgeBase.description);
    setEmbeddingModelId(knowledgeBase.embedding_model_id);
  }, [knowledgeBase]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim() || !embeddingModelId) return;
    onUpdate(knowledgeBase.id, {
      name: name.trim(),
      description: description.trim(),
      embedding_model_id: embeddingModelId
    });
  }

  return (
    <section className="panel flat">
      <div className="panel-title">
        <Database size={18} />
        <span>知识库配置</span>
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
          <span>Embedding 模型</span>
          <select value={embeddingModelId} onChange={(event) => setEmbeddingModelId(event.target.value)}>
            {(catalog?.embedding_models ?? []).map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <button type="submit">
          <Save size={17} />
          保存配置
        </button>
      </form>
    </section>
  );
}

function ConfigRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="config-row">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function modelName(catalog: CatalogSnapshot | null, modelId: string | undefined, kind: 'llm' | 'embedding') {
  const models = kind === 'llm' ? catalog?.llm_models : catalog?.embedding_models;
  return models?.find((item) => item.id === modelId)?.name ?? modelId ?? '-';
}

function formatBytes(value: number) {
  if (!Number.isFinite(value)) return '-';
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / 1024 / 1024).toFixed(1)} MB`;
}

function FileIndexStatus({ progress }: { progress: ReturnType<typeof indexProgressOf> }) {
  return (
    <div className={`file-progress ${progress.running ? 'running' : ''}`}>
      <div className="file-progress-head">
        <span className={progress.ready ? 'ok' : 'warn'}>{progress.ready ? '已就绪' : progress.running ? '索引中' : progress.label}</span>
        <strong>{progress.running ? '处理中' : `${progress.percent}%`}</strong>
      </div>
      <div className="file-progress-track" aria-label={`文件索引进度 ${progress.percent}%`}>
        <div style={{ width: `${progress.percent}%` }} />
      </div>
    </div>
  );
}

function indexProgressOf(status: StatusResponse | null, documentCount: number) {
  const chunks = status?.chunks ?? 0;
  const running = status?.last_index_status === 'started';
  if (!documentCount) {
    return {
      percent: 0,
      ready: false,
      running: false,
      label: '暂无文档',
      detail: '上传或挂载文档后可以重建索引。'
    };
  }
  if (chunks > 0) {
    return {
      percent: 100,
      ready: true,
      running: false,
      label: '索引已就绪',
      detail: `${documentCount} 个文档已生成 ${chunks} 个 Chunk，可用于 Agent 检索。`
    };
  }
  return {
    percent: running ? 72 : 0,
    ready: false,
    running,
    label: running ? '索引任务已启动' : '等待索引',
    detail: running ? 'Temporal 正在处理文档切分、Embedding 和 Milvus 写入。' : `${documentCount} 个文档尚未生成向量，点击“重建索引”。`
  };
}
