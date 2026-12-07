"""
Set up the Neo4j skill graph (C4) - run once after installing Neo4j.

    python -m scripts.setup_neo4j

1. Connects with NEO4J_URI, NEO4J_USER and NEO4J_PASSWORD from .env.
2. Loads the seed skills, skill relations and job titles (MERGE: safe to run again).
3. Adds every job posting already saved in Irish, so the graph learns which
   skills are asked for together.
4. Prints the size of the graph. Then restart the backend: GET /api/health
   shows "graph": "neo4j".
"""
from __future__ import annotations

import sys

from backend.graph_rag.dependent.graph_service import Neo4jSkillGraph, _saved_postings
from configuration.settings import ROOT_DIR, settings
from backend.graph_rag.independent.skill_graph import to_cypher


def main() -> int:
    if not settings.neo4j_uri:
        print("NEO4J_URI is empty. Set NEO4J_URI, NEO4J_USER and NEO4J_PASSWORD in .env first, for example:\n"
              "  NEO4J_URI=neo4j://localhost:7687\n  NEO4J_USER=neo4j\n  NEO4J_PASSWORD=your-password")
        return 1
    try:
        graph = Neo4jSkillGraph(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
    except Exception as exc:  # noqa: BLE001
        print(f"Could not connect to Neo4j at {settings.neo4j_uri}: {exc}\n"
              "Is Neo4j running (Neo4j Desktop: start the database) and is the password right?")
        return 1
    statements = graph.seed()
    print(f"Loaded the seed data ({statements} statements).")
    postings = _saved_postings()
    graph.learn_many(postings)
    removed = graph.keep_only({p["id"] for p in postings})
    print(f"Added {len(postings)} saved jobs (the same job saved twice counts once); "
          f"removed {removed} old duplicate or deleted postings.")
    # Keep the Cypher file in step, for loading by hand in Neo4j Browser.
    (ROOT_DIR / "database" / "neo4j_seed.cypher").write_text(to_cypher(), encoding="utf-8")
    for key, value in graph.stats().items():
        print(f"  {key}: {value}")
    print("Done. Restart the backend; GET /api/health shows \"graph\": \"neo4j\".")
    return 0


if __name__ == "__main__":
    sys.exit(main())
