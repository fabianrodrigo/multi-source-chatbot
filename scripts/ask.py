"""Ask a question to the informational subgraph.

Usage: uv run --package agent python scripts/ask.py [--details] "Who has the Welding skill?"
"""

import argparse
import sys
import time

from agent.config import Settings
from agent.errors import ConfigurationError, DependencyError
from agent.informational.graph import create_graph


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--details", action="store_true", help="show the result of each step")
    options = parser.parse_args()

    start = time.perf_counter()
    result = {}
    try:
        graph = create_graph(Settings())
        for update in graph.stream({"question": options.question}, stream_mode="updates"):
            for step, values in update.items():
                result |= values
                if options.details:
                    print(f"--- {step} ({time.perf_counter() - start:.1f}s)\n{values}\n")
    except (ConfigurationError, DependencyError) as error:
        print(f"[FAIL] {error}")
        return 1

    print(result["answer"])
    for source in result["sources"]:
        print(f"  [{source['number']}] {source['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
