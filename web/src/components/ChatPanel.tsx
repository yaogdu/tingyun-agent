import { Loader2, Send } from 'lucide-react';
import { FormEvent, useState } from 'react';
import { AgentDefinition, AskResponse, ChatMessage, StatusResponse } from '../api';
import { MarkdownText } from './MarkdownText';

type Props = {
  agent: AgentDefinition | null;
  history: ChatMessage[];
  latest?: AskResponse | null;
  status?: StatusResponse | null;
  loading: boolean;
  examples: string[];
  onSubmit: (question: string) => void;
};

export function ChatPanel({ agent, history, latest, status, loading, examples, onSubmit }: Props) {
  const [value, setValue] = useState('');

  function submit(event: FormEvent) {
    event.preventDefault();
    const question = value.trim();
    if (!question) return;
    setValue('');
    onSubmit(question);
  }

  return (
    <section className="chat-column">
      <div className="chat-header">
        <div>
          <h2>{agent?.name ?? '问答工作区'}</h2>
          <p>{agent?.description || '答案必须基于当前 Agent 绑定的知识库，并附带引用来源。'}</p>
        </div>
      </div>

      <div className="conversation">
        {history.length === 0 ? (
          <div className="empty-state">
            <div>
              <h3>选择一个问题或直接输入</h3>
              <p>{examples.length ? '这些问题来自当前 Agent 的预置问题。' : '当前 Agent 未配置预置问题，可以直接输入。'}</p>
            </div>
            {examples.length > 0 && (
              <div className="quick-grid question-grid">
                {examples.map((item) => (
                  <button key={item} type="button" onClick={() => onSubmit(item)}>
                    {item}
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          history.map((item, index) => {
            const isLatestAssistant = item.role === 'assistant' && index === history.length - 1 && latest;
            return (
              <article className={`message ${item.role}`} key={`${item.role}-${index}`}>
                <span>{item.role === 'user' ? '用户' : 'Agent'}</span>
                {item.role === 'assistant' ? <MarkdownText text={item.content} /> : <p>{item.content}</p>}
                {isLatestAssistant && <AnswerMeta latest={latest} status={status} />}
              </article>
            );
          })
        )}
        {loading && (
          <article className="message assistant pending">
            <span>Agent</span>
            <p>
              <Loader2 className="spin" size={16} />
              正在检索知识库并生成回答
            </p>
          </article>
        )}
      </div>

      <form className="composer" onSubmit={submit}>
        <textarea
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="输入知识库问题，支持继续追问"
          rows={3}
        />
        <button type="submit" disabled={loading || !value.trim()} title="发送">
          <Send size={18} />
        </button>
      </form>
    </section>
  );
}

function AnswerMeta({ latest, status }: { latest: AskResponse; status?: StatusResponse | null }) {
  return (
    <div className="answer-meta">
      {latest.citations.length > 0 && (
        <section>
          <strong>引用来源</strong>
          <div className="inline-citations">
            {latest.citations.map((item, index) => (
              <div className="inline-citation" key={`${item.object_key}-${index}`}>
                <div>
                  <b>{item.source}</b>
                  <span>{item.section || '未命名章节'} · 分数 {item.score.toFixed(3)}</span>
                </div>
                <p>{item.snippet}</p>
              </div>
            ))}
          </div>
        </section>
      )}
      <section>
        <strong>执行状态</strong>
        <div className="inline-trace">
          <span>LLM：{latest.used_llm ? '已调用' : '未调用'}</span>
          <span>拒答：{latest.refused ? '是' : '否'}</span>
          <span>索引：{status?.last_index_status ?? '-'}</span>
          <span>Run：{latest.run_id}</span>
        </div>
      </section>
    </div>
  );
}
