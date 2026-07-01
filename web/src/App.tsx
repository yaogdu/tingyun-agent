import { Bot, BrainCircuit, Database } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import {
  AgentDefinition,
  ask,
  AskResponse,
  CatalogSnapshot,
  ChatMessage,
  createAgent,
  createKnowledgeBase,
  createModel,
  deleteAgent,
  deleteKnowledgeBase,
  deleteModel,
  getCatalog,
  getKnowledgeBaseDocuments,
  getStatus,
  KnowledgeDocument,
  reindex,
  StatusResponse,
  updateAgent,
  updateKnowledgeBase,
  updateModel,
  uploadDocument
} from './api';
import { AgentListPage } from './components/AgentListPage';
import { KnowledgeBasePage } from './components/KnowledgeBasePage';
import { ModelPage } from './components/ModelPage';

type Page = 'knowledge' | 'agents' | 'models';
type AppRoute = {
  page: Page;
  knowledgeBaseId?: string;
  agentId?: string;
};

function parseRoute(pathname: string): AppRoute {
  const parts = pathname.split('/').filter(Boolean);
  if (parts[0] === 'agents') return { page: 'agents', agentId: parts[1] };
  if (parts[0] === 'models') return { page: 'models' };
  return { page: 'knowledge', knowledgeBaseId: parts[0] === 'knowledge' ? parts[1] : undefined };
}

export default function App() {
  const [route, setRoute] = useState<AppRoute>(() => parseRoute(window.location.pathname));
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [catalog, setCatalog] = useState<CatalogSnapshot | null>(null);
  const [documentsState, setDocumentsState] = useState<{ knowledgeBaseId: string; documents: KnowledgeDocument[] }>({
    knowledgeBaseId: '',
    documents: []
  });
  const [selectedKnowledgeBaseId, setSelectedKnowledgeBaseId] = useState('sample-kb');
  const [selectedAgentId, setSelectedAgentId] = useState('default-rag-agent');
  const [history, setHistory] = useState<ChatMessage[]>([]);
  const [latest, setLatest] = useState<AskResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  async function refreshStatus(knowledgeBaseId = selectedKnowledgeBaseId) {
    try {
      setStatus(await getStatus(knowledgeBaseId));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function refreshDocuments(knowledgeBaseId = selectedKnowledgeBaseId) {
    if (!knowledgeBaseId) {
      setDocumentsState({ knowledgeBaseId: '', documents: [] });
      return;
    }
    try {
      const response = await getKnowledgeBaseDocuments(knowledgeBaseId);
      setDocumentsState({ knowledgeBaseId, documents: response.documents });
    } catch (err) {
      setDocumentsState({ knowledgeBaseId, documents: [] });
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function refreshCatalog() {
    const snapshot = await getCatalog();
    setCatalog(snapshot);
    if (!snapshot.knowledge_bases.some((item) => item.id === selectedKnowledgeBaseId)) {
      setSelectedKnowledgeBaseId(snapshot.knowledge_bases[0]?.id ?? '');
    }
    if (!snapshot.agents.some((item) => item.id === selectedAgentId)) {
      setSelectedAgentId(snapshot.agents[0]?.id ?? '');
    }
    return snapshot;
  }

  useEffect(() => {
    void Promise.all([refreshStatus(), refreshCatalog(), refreshDocuments()]);
  }, []);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(''), 4500);
    return () => window.clearTimeout(timer);
  }, [notice]);

  useEffect(() => {
    const handlePopState = () => setRoute(parseRoute(window.location.pathname));
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  useEffect(() => {
    if (route.page === 'knowledge' && route.knowledgeBaseId && route.knowledgeBaseId !== selectedKnowledgeBaseId) {
      setSelectedKnowledgeBaseId(route.knowledgeBaseId);
      void refreshStatus(route.knowledgeBaseId);
      void refreshDocuments(route.knowledgeBaseId);
    }
  }, [route.page, route.knowledgeBaseId]);

  useEffect(() => {
    if (route.page !== 'agents' || !route.agentId || route.agentId === selectedAgentId) return;
    setSelectedAgentId(route.agentId);
    const agent = catalog?.agents.find((item) => item.id === route.agentId);
    if (agent) {
      setSelectedKnowledgeBaseId(agent.knowledge_base_id);
      void refreshStatus(agent.knowledge_base_id);
    }
    setHistory([]);
    setLatest(null);
  }, [route.page, route.agentId, catalog]);

  useEffect(() => {
    const knowledgeBaseId = route.knowledgeBaseId || selectedKnowledgeBaseId;
    if (route.page !== 'knowledge' || !knowledgeBaseId || status?.knowledge_base_id !== knowledgeBaseId) return;
    if (status.last_index_status !== 'started') return;
    const timer = window.setInterval(() => {
      void refreshStatus(knowledgeBaseId);
      void refreshDocuments(knowledgeBaseId);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [route.page, route.knowledgeBaseId, selectedKnowledgeBaseId, status?.knowledge_base_id, status?.last_index_status]);

  function navigate(path: string) {
    window.history.pushState(null, '', path);
    setRoute(parseRoute(path));
    setNotice('');
    setError('');
  }

  const selectedAgent = useMemo(
    () => catalog?.agents.find((item) => item.id === selectedAgentId) ?? null,
    [catalog, selectedAgentId]
  );
  const selectedKnowledgeBase = useMemo(
    () => catalog?.knowledge_bases.find((item) => item.id === selectedKnowledgeBaseId) ?? null,
    [catalog, selectedKnowledgeBaseId]
  );
  const selectedLlmModel = useMemo(
    () => catalog?.llm_models.find((item) => item.id === selectedAgent?.llm_model_id) ?? null,
    [catalog, selectedAgent]
  );
  const selectedEmbeddingModel = useMemo(
    () => catalog?.embedding_models.find((item) => item.id === selectedKnowledgeBase?.embedding_model_id) ?? null,
    [catalog, selectedKnowledgeBase]
  );

  async function submit(question: string) {
    if (!question.trim() || loading || !selectedAgentId) return;
    setLoading(true);
    setError('');
    setNotice('');
    try {
      const response = await ask(selectedAgentId, question.trim(), history.slice(-4));
      setLatest(response);
      setHistory((items) => [...items, { role: 'user', content: question.trim() }, { role: 'assistant', content: response.answer }]);
      await refreshStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleReindex(knowledgeBaseId = selectedKnowledgeBaseId) {
    setError('');
    setNotice('正在启动索引任务...');
    try {
      const response = await reindex(knowledgeBaseId);
      setNotice(`索引任务 ${response.workflow_id} 已${response.status === 'completed' ? '完成' : '启动'}，模式：${response.mode}`);
      await refreshStatus(knowledgeBaseId);
      await refreshDocuments(knowledgeBaseId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setNotice('');
    }
  }

  async function handleUpload(knowledgeBaseId: string, file: File) {
    setError('');
    try {
      const response = await uploadDocument(knowledgeBaseId, file);
      const indexText = response.index_workflow_id ? `，已启动索引任务 ${response.index_workflow_id}` : '';
      setNotice(`已上传 ${response.filename}${indexText}`);
      await refreshStatus(knowledgeBaseId);
      await refreshDocuments(knowledgeBaseId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleCreateKnowledgeBase(input: { name: string; description: string; embedding_model_id: string }) {
    setError('');
    try {
      const created = await createKnowledgeBase(input);
      setSelectedKnowledgeBaseId(created.id);
      setNotice(`已创建知识库：${created.name}`);
      await refreshCatalog();
      await refreshStatus(created.id);
      await refreshDocuments(created.id);
      navigate(`/knowledge/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleCreateAgent(input: {
    name: string;
    description: string;
    knowledge_base_id: string;
    llm_model_id: string;
    example_questions: string[];
    top_k?: number;
    min_score?: number;
  }) {
    setError('');
    try {
      const created = await createAgent(input);
      setSelectedAgentId(created.id);
      setSelectedKnowledgeBaseId(created.knowledge_base_id);
      setHistory([]);
      setLatest(null);
      setNotice(`已创建 Agent：${created.name}`);
      await refreshCatalog();
      await refreshStatus(created.knowledge_base_id);
      navigate(`/agents/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleUpdateKnowledgeBase(id: string, input: { name: string; description: string; embedding_model_id: string }) {
    setError('');
    try {
      const updated = await updateKnowledgeBase(id, input);
      setSelectedKnowledgeBaseId(updated.id);
      setNotice(`已更新知识库：${updated.name}`);
      await refreshCatalog();
      await refreshStatus(updated.id);
      await refreshDocuments(updated.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleDeleteKnowledgeBase(id: string) {
    setError('');
    setNotice('');
    try {
      await deleteKnowledgeBase(id);
      const snapshot = await refreshCatalog();
      setNotice('已删除知识库');
      if (route.knowledgeBaseId === id || selectedKnowledgeBaseId === id) {
        const next = snapshot.knowledge_bases[0];
        if (next) {
          setSelectedKnowledgeBaseId(next.id);
          await refreshStatus(next.id);
          await refreshDocuments(next.id);
          navigate('/knowledge');
        } else {
          setSelectedKnowledgeBaseId('');
          setDocumentsState({ knowledgeBaseId: '', documents: [] });
          navigate('/knowledge');
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleUpdateAgent(
    id: string,
    input: {
      name: string;
      description: string;
      knowledge_base_id: string;
      llm_model_id: string;
      example_questions: string[];
      top_k?: number;
      min_score?: number;
    }
  ) {
    setError('');
    try {
      const updated = await updateAgent(id, input);
      setSelectedAgentId(updated.id);
      setSelectedKnowledgeBaseId(updated.knowledge_base_id);
      setHistory([]);
      setLatest(null);
      setNotice(`已更新 Agent：${updated.name}`);
      await refreshCatalog();
      await refreshStatus(updated.knowledge_base_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleCreateModel(input: {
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
  }) {
    setError('');
    try {
      const created = await createModel(input);
      setNotice(`已保存模型：${created.name}`);
      await refreshCatalog();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleUpdateModel(
    id: string,
    input: {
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
    }
  ) {
    setError('');
    try {
      const updated = await updateModel(id, input);
      setNotice(`已更新模型：${updated.name}`);
      await refreshCatalog();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleDeleteModel(id: string, kind: 'llm' | 'embedding') {
    setError('');
    setNotice('');
    try {
      await deleteModel(id, kind);
      setNotice('已删除模型');
      await refreshCatalog();
      await refreshStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleDeleteAgent(id: string) {
    setError('');
    setNotice('');
    try {
      await deleteAgent(id);
      const snapshot = await refreshCatalog();
      setHistory([]);
      setLatest(null);
      if (route.agentId === id) {
        const nextAgent = snapshot.agents[0];
        if (nextAgent) {
          setSelectedAgentId(nextAgent.id);
          setSelectedKnowledgeBaseId(nextAgent.knowledge_base_id);
          await refreshStatus(nextAgent.knowledge_base_id);
          navigate('/agents');
        } else {
          setSelectedAgentId('');
          navigate('/agents');
        }
      }
      setNotice('已删除 Agent');
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  function selectAgent(id: string) {
    setSelectedAgentId(id);
    const agent = catalog?.agents.find((item: AgentDefinition) => item.id === id);
    if (agent) {
      setSelectedKnowledgeBaseId(agent.knowledge_base_id);
      void refreshStatus(agent.knowledge_base_id);
    }
    setHistory([]);
    setLatest(null);
    navigate(`/agents/${id}`);
  }

  function selectKnowledgeBase(id: string) {
    setSelectedKnowledgeBaseId(id);
    void refreshStatus(id);
    void refreshDocuments(id);
    navigate(`/knowledge/${id}`);
  }

  return (
    <main className="product-shell">
      <aside className="global-sidebar">
        <div className="brand">
          <div className="brand-mark">TY</div>
          <div>
            <h1>Agent 控制台</h1>
            <p>RAG Agent Workspace</p>
          </div>
        </div>

        <nav className="side-nav" aria-label="主导航">
          <button className={route.page === 'knowledge' ? 'active' : ''} type="button" onClick={() => navigate('/knowledge')}>
            <Database size={17} />
            <span>知识库</span>
          </button>
          <button className={route.page === 'agents' ? 'active' : ''} type="button" onClick={() => navigate('/agents')}>
            <Bot size={17} />
            <span>Agent</span>
          </button>
          <button className={route.page === 'models' ? 'active' : ''} type="button" onClick={() => navigate('/models')}>
            <BrainCircuit size={17} />
            <span>模型</span>
          </button>
        </nav>

        <div className="sidebar-summary">
          <div>
            <span>当前知识库</span>
            <strong>{selectedKnowledgeBase?.name ?? '-'}</strong>
          </div>
          <div>
            <span>当前 Agent</span>
            <strong>{selectedAgent?.name ?? '-'}</strong>
          </div>
          <div>
            <span>模型</span>
            <strong>{selectedLlmModel?.name ?? selectedEmbeddingModel?.name ?? '-'}</strong>
          </div>
        </div>
      </aside>

      <section className="workspace">
        {(notice || error) && (
          <div className="toast-row">
            {notice && <div className="notice">{notice}</div>}
            {error && <div className="error">{error}</div>}
          </div>
        )}

        {route.page === 'knowledge' && (
          <KnowledgeBasePage
            catalog={catalog}
            status={status?.knowledge_base_id === (route.knowledgeBaseId || selectedKnowledgeBaseId) ? status : null}
            documents={documentsState.knowledgeBaseId === (route.knowledgeBaseId || selectedKnowledgeBaseId) ? documentsState.documents : []}
            selectedId={selectedKnowledgeBaseId}
            detailId={route.knowledgeBaseId ?? ''}
            onSelect={selectKnowledgeBase}
            onBack={() => navigate('/knowledge')}
            onCreate={handleCreateKnowledgeBase}
            onUpdate={handleUpdateKnowledgeBase}
            onDelete={handleDeleteKnowledgeBase}
            onReindex={handleReindex}
            onUpload={handleUpload}
          />
        )}

        {route.page === 'agents' && (
          <AgentListPage
            catalog={catalog}
            selectedId={selectedAgentId}
            detailId={route.agentId ?? ''}
            selectedKnowledgeBaseId={selectedKnowledgeBaseId}
            status={status}
            history={history}
            latest={latest}
            loading={loading}
            onSelect={selectAgent}
            onBack={() => navigate('/agents')}
            onCreate={handleCreateAgent}
            onUpdate={handleUpdateAgent}
            onDelete={handleDeleteAgent}
            onAsk={submit}
          />
        )}

        {route.page === 'models' && (
          <ModelPage catalog={catalog} onCreate={handleCreateModel} onUpdate={handleUpdateModel} onDelete={handleDeleteModel} />
        )}
      </section>
    </main>
  );
}
