"""
C4 - Graph RAG service.

Uses Neo4j when NEO4J_URI is set and reachable; otherwise the in-memory
skill graph. Both expose the same methods, and both learn from the job
postings saved in the data store (C5).

Neo4j set-up (once):  python -m scripts.setup_neo4j
If Neo4j stops answering while the app runs, each question falls back to the
in-memory graph, so matching and tailoring keep working (risk R6).
"""
from __future__ import annotations

import logging
from functools import lru_cache, wraps

from backend.graph_rag.independent.skill_graph import MIN_TITLE_POSTINGS, SkillGraph, cypher_statements
from configuration.settings import settings

log = logging.getLogger("irish.graph")
# Neo4j sends notices such as "label Skill does not exist" for an empty database.
# They are not errors, so only real problems are shown in the terminal.
logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)


def _fallback(method):
    """Run the Neo4j query; on any Neo4j error use the in-memory graph for this call."""
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - connection lost, timeout, bad data
            log.warning("Neo4j %s failed (%s); using the in-memory graph.", method.__name__, exc)
            return getattr(SkillGraph, method.__name__)(self, *args, **kwargs)
    return wrapper


class Neo4jSkillGraph(SkillGraph):
    backend_name = "neo4j"

    def __init__(self, uri: str, user: str, password: str, driver=None) -> None:
        super().__init__()  # in-memory copy, used when a Neo4j call fails
        if driver is None:
            from neo4j import GraphDatabase

            driver = GraphDatabase.driver(uri, auth=(user, password))
            driver.verify_connectivity()
        self._driver = driver
        if self.count_skills() == 0:
            log.info("Neo4j is empty - loading the skill graph seed data.")
            self.seed()

    def _run(self, query: str, **params) -> list:
        with self._driver.session() as session:
            return list(session.run(query, **params))

    # ---- set-up ----------------------------------------------------------------
    def count_skills(self) -> int:
        rows = self._run("MATCH (s:Skill) RETURN count(s) AS n")
        return rows[0]["n"] if rows else 0

    def seed(self) -> int:
        """Load the seed skills, relations and job titles (MERGE, so it is safe to run again)."""
        statements = cypher_statements()
        with self._driver.session() as session:
            for statement in statements:
                session.run(statement)
        return len(statements)

    # ---- questions -------------------------------------------------------------
    @_fallback
    def neighbours(self, skill: str) -> dict[str, str]:
        rows = self._run(
            "MATCH (s:Skill)-[r:RELATED_TO]-(n:Skill) "
            "WHERE toLower(s.name) = toLower($name) RETURN n.name AS name, r.reason AS reason",
            name=skill,
        )
        return {rec["name"]: rec["reason"] for rec in rows}

    @_fallback
    def asked_together(self, skill: str) -> dict[str, int]:
        rows = self._run(
            "MATCH (s:Skill)<-[:NEEDS]-(p:Posting)-[:NEEDS]->(n:Skill) "
            "WHERE toLower(s.name) = toLower($name) AND n <> s "
            "RETURN n.name AS name, count(DISTINCT p) AS n",
            name=skill,
        )
        return {rec["name"]: rec["n"] for rec in rows}

    @_fallback
    def skills_for_title(self, title: str) -> dict:
        rows = self._run(
            "MATCH (t:JobTitle)-[:REQUIRES]->(s:Skill) "
            "WHERE toLower($title) CONTAINS toLower(t.name) "
            "RETURN t.name AS title, collect(s.name) AS skills ORDER BY size(t.name) DESC LIMIT 1",
            title=title or "",
        )
        if rows:
            return {"title": rows[0]["title"], "skills": rows[0]["skills"]}
        return SkillGraph.skills_for_title(self, title)  # two-word rule, then learned titles

    @_fallback
    def _learned_title(self, title: str) -> dict | None:
        rows = self._run(
            "MATCH (p:Posting) WHERE toLower(trim(p.title)) = toLower(trim($title)) "
            "WITH collect(p) AS ps WHERE size(ps) >= $min "
            "UNWIND ps AS p MATCH (p)-[:NEEDS]->(s:Skill) "
            "RETURN s.name AS name, count(*) AS n, size(ps) AS postings ORDER BY n DESC, name LIMIT 12",
            title=title or "", min=MIN_TITLE_POSTINGS,
        )
        if not rows:
            return None
        return {"title": title.strip(), "skills": [r["name"] for r in rows], "learned_from": rows[0]["postings"]}

    @_fallback
    def stats(self) -> dict:
        rows = self._run(
            "RETURN COUNT { (s:Skill) } AS skills, COUNT { ()-[:RELATED_TO]->() } AS relations, "
            "COUNT { (t:JobTitle) } AS job_titles, COUNT { (p:Posting) } AS postings_learned"
        )
        return {"backend": self.backend_name, **dict(rows[0])} if rows else SkillGraph.stats(self)

    # ---- learning --------------------------------------------------------------
    _LEARN = (
        "UNWIND $rows AS row "
        "MERGE (p:Posting {id: row.id}) SET p.title = row.title "
        "WITH p, row OPTIONAL MATCH (p)-[old:NEEDS]->() DELETE old "
        "WITH DISTINCT p, row UNWIND row.skills AS name "
        "MERGE (s:Skill {name: name}) MERGE (p)-[:NEEDS]->(s)"
    )

    def learn_posting(self, posting_id: str, title: str | None, skills: list[str]) -> None:
        self.learn_many([{"id": posting_id, "title": title, "skills": skills}])

    def learn_many(self, rows: list[dict]) -> None:
        SkillGraph.learn_many(self, rows)  # keep the in-memory copy in step
        rows = [{"id": r["id"], "title": r.get("title"), "skills": list(dict.fromkeys(r.get("skills") or []))}
                for r in rows]
        try:
            if rows:
                self._run(self._LEARN, rows=rows)
        except Exception as exc:  # noqa: BLE001
            log.warning("Neo4j could not save job postings (%s).", exc)

    def forget_posting(self, posting_id: str) -> None:
        SkillGraph.forget_posting(self, posting_id)
        try:
            self._run("MATCH (p:Posting {id: $id}) DETACH DELETE p", id=posting_id)
        except Exception as exc:  # noqa: BLE001
            log.warning("Neo4j could not delete job posting %s (%s).", posting_id, exc)


def _saved_postings() -> list[dict]:
    """Every job posting in the data store, as the graph learns it."""
    from backend.storage.dependent.store import POSTINGS, get_store

    rows = []
    for p in get_store().all(POSTINGS):
        analysis = p.get("analysis") or {}
        rows.append({"id": p["id"], "title": p.get("title"),
                     "skills": analysis.get("skills", []) + analysis.get("optional_skills", [])})
    return rows


@lru_cache(maxsize=1)
def get_graph() -> SkillGraph:
    graph: SkillGraph | None = None
    if settings.neo4j_uri:
        try:
            graph = Neo4jSkillGraph(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
        except Exception as exc:  # noqa: BLE001 - any connection problem -> fallback
            log.warning("Neo4j unavailable (%s); using in-memory skill graph.", exc)
    graph = graph or SkillGraph()
    try:
        graph.learn_many(_saved_postings())
    except Exception as exc:  # noqa: BLE001 - the graph still works with the seed data
        log.warning("Could not load saved job postings into the graph (%s).", exc)
    return graph


def learn_posting(row: dict) -> None:
    """Called when a job posting is saved (C1 -> C4)."""
    analysis = row.get("analysis") or {}
    get_graph().learn_posting(row["id"], row.get("title"),
                              analysis.get("skills", []) + analysis.get("optional_skills", []))


def forget_posting(posting_id: str) -> None:
    get_graph().forget_posting(posting_id)
