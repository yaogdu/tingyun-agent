from __future__ import annotations

from langgraph.graph import END, StateGraph

from src.agent.nodes import (
    decide_answer_or_refuse,
    generate_answer_with_deepseek,
    normalize_question,
    refuse_answer,
    retrieve_chunks,
    rewrite_with_history,
)
from src.agent.state import AgentState
from src.config import get_settings


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("normalize_question", normalize_question)
    graph.add_node("rewrite_with_history", rewrite_with_history)
    graph.add_node("retrieve_chunks", retrieve_chunks)
    graph.add_node("refuse_answer", refuse_answer)
    graph.add_node("generate_answer_with_deepseek", generate_answer_with_deepseek)

    graph.set_entry_point("normalize_question")
    graph.add_edge("normalize_question", "rewrite_with_history")
    graph.add_edge("rewrite_with_history", "retrieve_chunks")
    graph.add_conditional_edges(
        "retrieve_chunks",
        decide_answer_or_refuse,
        {"refuse": "refuse_answer", "generate": "generate_answer_with_deepseek"},
    )
    graph.add_edge("refuse_answer", END)
    graph.add_edge("generate_answer_with_deepseek", END)
    return graph.compile()


async def ask_with_agent(initial_state: AgentState) -> AgentState:
    app = build_graph()
    settings = get_settings()
    return await app.ainvoke(
        initial_state,
        config={"recursion_limit": settings.agent.graph_recursion_limit},
    )
