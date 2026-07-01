export type ChatMessage = {
  role: 'user' | 'assistant';
  content: string;
};

export type Citation = {
  source: string;
  section?: string | null;
  object_key: string;
  snippet: string;
  score: number;
};

export type AskResponse = {
  run_id: string;
  answer: string;
  citations: Citation[];
  used_llm: boolean;
  refused: boolean;
  langfuse_trace_id?: string | null;
  agentledger_run_id?: string | null;
  rewritten_query?: string | null;
};

export type ModelOption = {
  id: string;
  name: string;
  kind: 'llm' | 'embedding' | string;
  provider: string;
  base_url: string;
  api_key_configured: boolean;
  model: string;
  dimension?: number | null;
  batch_size: number;
  timeout_seconds: number;
  description: string;
};

export type KnowledgeBase = {
  id: string;
  name: string;
  description: string;
  source_path: string;
  upload_path: string;
  patterns: string[];
  allowed_extensions: string[];
  embedding_model_id: string;
  collection: string;
};

export type AgentDefinition = {
  id: string;
  name: string;
  description: string;
  knowledge_base_id: string;
  llm_model_id: string;
  system_prompt_path: string;
  example_questions: string[];
  top_k: number;
  min_score: number;
  max_history_turns: number;
};

export type CatalogSnapshot = {
  llm_models: ModelOption[];
  embedding_models: ModelOption[];
  knowledge_bases: KnowledgeBase[];
  agents: AgentDefinition[];
};

export type KnowledgeDocument = {
  id: string;
  title: string;
  source_type: string;
  source_uri: string;
  object_key: string;
  size: number;
  metadata: Record<string, unknown>;
};

export type StatusResponse = {
  knowledge_base_id: string;
  documents: number;
  chunks: number;
  milvus_collection: string;
  llm_model: string;
  embedding_model: string;
  last_index_status: string;
  temporal_enabled: boolean;
  langfuse: Record<string, unknown>;
  agentledger: Record<string, unknown>;
};

export type ReindexResponse = {
  workflow_id: string;
  status: string;
  mode: 'temporal' | 'inline';
  knowledge_base_id: string;
};

export type UploadDocumentResponse = {
  filename: string;
  object_key: string;
  size: number;
  knowledge_base_id: string;
  index_workflow_id?: string | null;
  index_status?: string | null;
  index_mode?: 'temporal' | 'inline' | null;
};

export async function getStatus(knowledgeBaseId?: string): Promise<StatusResponse> {
  const suffix = knowledgeBaseId ? `?knowledge_base_id=${encodeURIComponent(knowledgeBaseId)}` : '';
  return request(`/api/status${suffix}`);
}

export async function getCatalog(): Promise<CatalogSnapshot> {
  return request('/api/catalog');
}

export async function createKnowledgeBase(input: {
  name: string;
  description: string;
  embedding_model_id: string;
}): Promise<KnowledgeBase> {
  return request('/api/knowledge-bases', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input)
  });
}

export async function updateKnowledgeBase(
  id: string,
  input: {
    name: string;
    description: string;
    embedding_model_id: string;
  }
): Promise<KnowledgeBase> {
  return request(`/api/knowledge-bases/${encodeURIComponent(id)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input)
  });
}

export async function deleteKnowledgeBase(id: string): Promise<{ deleted: boolean }> {
  return request(`/api/knowledge-bases/${encodeURIComponent(id)}`, {
    method: 'DELETE'
  });
}

export async function createAgent(input: {
  name: string;
  description: string;
  knowledge_base_id: string;
  llm_model_id: string;
  example_questions: string[];
  top_k?: number;
  min_score?: number;
}): Promise<AgentDefinition> {
  return request('/api/agents', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input)
  });
}

export async function updateAgent(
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
): Promise<AgentDefinition> {
  return request(`/api/agents/${encodeURIComponent(id)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input)
  });
}

export async function deleteAgent(id: string): Promise<{ deleted: boolean }> {
  return request(`/api/agents/${encodeURIComponent(id)}`, {
    method: 'DELETE'
  });
}

export async function createModel(input: {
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
}): Promise<ModelOption> {
  return request('/api/models', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input)
  });
}

export async function updateModel(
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
): Promise<ModelOption> {
  return request(`/api/models/${encodeURIComponent(id)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input)
  });
}

export async function deleteModel(id: string, kind: 'llm' | 'embedding'): Promise<{ deleted: boolean }> {
  return request(`/api/models/${encodeURIComponent(id)}?kind=${encodeURIComponent(kind)}`, {
    method: 'DELETE'
  });
}

export async function getKnowledgeBaseDocuments(
  knowledgeBaseId: string
): Promise<{ knowledge_base_id: string; documents: KnowledgeDocument[] }> {
  return request(`/api/knowledge-bases/${encodeURIComponent(knowledgeBaseId)}/documents`);
}

export async function ask(agentId: string, question: string, history: ChatMessage[]): Promise<AskResponse> {
  return request('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ agent_id: agentId, question, history })
  });
}

export async function reindex(knowledgeBaseId: string): Promise<ReindexResponse> {
  return request('/api/reindex', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ knowledge_base_id: knowledgeBaseId })
  });
}

export async function uploadDocument(
  knowledgeBaseId: string,
  file: File
): Promise<UploadDocumentResponse> {
  const form = new FormData();
  form.append('file', file);
  return request(`/api/upload?knowledge_base_id=${encodeURIComponent(knowledgeBaseId)}`, { method: 'POST', body: form });
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    const text = await response.text();
    let message = text || response.statusText;
    try {
      const payload = JSON.parse(text) as { detail?: unknown };
      if (typeof payload.detail === 'string') message = payload.detail;
    } catch {
      // Keep the raw response text when it is not JSON.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}
