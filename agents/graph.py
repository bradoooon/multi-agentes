"""Construcción del grafo multiagente con LangGraph (topología supervisor / hub-and-spoke)."""
from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from agents.nodes.analyst import analyst_node
from agents.nodes.designer import designer_node
from agents.nodes.developer import developer_node
from agents.nodes.devops import devops_node
from agents.nodes.monitor import monitor_node
from agents.nodes.security import security_node
from agents.nodes.tester import tester_node
from agents.orchestrator import human_design_node, human_release_node, orchestrator_node, route
from agents.state import ProjectState

WORKERS = {
    "analyst": analyst_node,
    "designer": designer_node,
    "human_design": human_design_node,
    "developer": developer_node,
    "tester": tester_node,
    "security": security_node,
    "human_release": human_release_node,
    "devops": devops_node,
    "monitor": monitor_node,
}


def build_graph():
    g = StateGraph(ProjectState)
    g.add_node("orchestrator", orchestrator_node)
    for name, fn in WORKERS.items():
        g.add_node(name, fn)
        g.add_edge(name, "orchestrator")          # todos reportan al Orquestador
    g.add_edge(START, "orchestrator")
    g.add_conditional_edges("orchestrator", route, {**{n: n for n in WORKERS}, "__end__": END})
    return g.compile(checkpointer=MemorySaver())


if __name__ == "__main__":
    # python -m agents.graph  → imprime el diagrama Mermaid del grafo
    print(build_graph().get_graph().draw_mermaid())
