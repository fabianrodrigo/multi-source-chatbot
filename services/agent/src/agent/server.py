"""Graphs served by `langgraph dev`, as listed in langgraph.json."""

from agent.config import Settings
from agent.informational.graph import create_graph

informational = create_graph(Settings())
