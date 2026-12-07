"""C4 - Graph RAG: learning from job postings, the Neo4j graph and its fallback."""
from pathlib import Path

from fastapi.testclient import TestClient

from backend.graph_rag.dependent.graph_service import Neo4jSkillGraph, get_graph
from backend.graph_rag.independent.skill_graph import SkillGraph, cypher_statements
from backend.main import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]


# ---- learning (in-memory graph) --------------------------------------------------
def test_skills_asked_together_become_related():
    g = SkillGraph()
    g.learn_posting("p1", "Platform Developer", ["Rust", "Kafka", "Python"])
    assert g.related_skills_for_gap(["Kafka"], ["Rust"]) == []  # one posting is not enough
    g.learn_posting("p2", "Platform Developer", ["Rust", "Kafka"])
    related = g.related_skills_for_gap(["Kafka", "Python"], ["Rust"])
    assert related == [{"missing": "Rust", "related_skill_you_have": "Kafka",
                        "relation": "asked together in 2 job postings", "learned": True}]
    g.forget_posting("p2")
    assert g.related_skills_for_gap(["Kafka"], ["Rust"]) == []


def test_seed_relation_is_not_repeated_by_learning():
    g = SkillGraph()
    g.learn_many([{"id": "a", "title": "x", "skills": ["TypeScript", "JavaScript"]},
                  {"id": "b", "title": "y", "skills": ["TypeScript", "JavaScript"]}])
    related = g.related_skills_for_gap(["JavaScript"], ["TypeScript"])
    assert len(related) == 1 and related[0]["relation"] == "superset language"


def test_new_job_title_is_learned_from_postings():
    g = SkillGraph()
    assert g.skills_for_title("Platform Reliability Specialist")["title"] is None
    g.learn_posting("1", "Platform Reliability Specialist", ["Linux", "Kubernetes", "Go"])
    g.learn_posting("2", "platform reliability specialist", ["Linux", "Kubernetes", "Terraform"])
    learned = g.skills_for_title("Platform Reliability Specialist")
    assert learned["skills"][:2] == ["Linux", "Kubernetes"] and learned["learned_from"] == 2
    assert g.skills_for_title("Senior Data Engineer")["title"] == "Data Engineer"  # seed titles still win


def test_saved_postings_teach_the_app_graph():
    # The same new job title at two different companies (the same job saved twice counts once).
    texts = [f"Job Title: Robotics Integrator\nCompany: {company}\nLocation: Ottawa, ON\n\n"
             "We need ROS, C++ and Python for our robots." for company in ("Ash Robotics", "Birch Robotics")]
    ids = [client.post("/api/postings/text", json={"text": text}).json()["id"] for text in texts]
    assert client.get("/api/graph/title", params={"title": "Robotics Integrator"}).json()["learned_from"] == 2
    stats = client.get("/api/graph/stats").json()
    assert stats["backend"] == "in-memory" and stats["postings_learned"] >= 2
    for posting_id in ids:
        client.delete(f"/api/postings/{posting_id}")
    assert client.get("/api/graph/title", params={"title": "Robotics Integrator"}).json()["title"] is None
    assert get_graph().stats()["postings_learned"] == stats["postings_learned"] - 2


# ---- Neo4j graph with a fake driver ---------------------------------------------------
class FakeSession:
    def __init__(self, driver):
        self.driver = driver

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        self.driver.queries.append((query, params))
        if self.driver.down:
            raise ConnectionError("Neo4j is down")
        for key, rows in self.driver.answers.items():
            if key in query:
                return rows
        return []


class FakeDriver:
    def __init__(self, answers=None):
        self.answers = answers or {}
        self.queries = []
        self.down = False

    def session(self):
        return FakeSession(self)


def test_empty_neo4j_is_seeded_on_connect():
    driver = FakeDriver({"RETURN count(s) AS n": [{"n": 0}]})
    Neo4jSkillGraph("neo4j://x", "neo4j", "pw", driver=driver)
    sent = [q for q, _ in driver.queries]
    assert len(sent) == 1 + len(cypher_statements())
    assert any("CREATE CONSTRAINT posting_id" in q for q in sent)
    assert sum(q.startswith("MERGE (t:JobTitle") for q in sent) > 50


def test_neo4j_answers_and_learning_queries():
    driver = FakeDriver({
        "RETURN count(s) AS n": [{"n": 120}],
        "r:RELATED_TO": [{"name": "JavaScript", "reason": "superset language"}],
        "count(DISTINCT p)": [{"name": "React", "n": 3}],
    })
    g = Neo4jSkillGraph("neo4j://x", "neo4j", "pw", driver=driver)
    assert len(driver.queries) == 1  # not empty: no seeding
    related = g.related_skills_for_gap(["JavaScript", "React"], ["TypeScript"])
    assert {r["related_skill_you_have"] for r in related} == {"JavaScript", "React"}

    g.learn_posting("p9", "Frontend Developer", ["TypeScript", "React", "React"])
    query, params = driver.queries[-1]
    assert "MERGE (p:Posting {id: row.id})" in query
    assert params["rows"] == [{"id": "p9", "title": "Frontend Developer", "skills": ["TypeScript", "React"]}]
    g.forget_posting("p9")
    assert driver.queries[-1] == ("MATCH (p:Posting {id: $id}) DETACH DELETE p", {"id": "p9"})


def test_neo4j_going_down_falls_back_to_the_in_memory_graph():
    driver = FakeDriver({"RETURN count(s) AS n": [{"n": 120}]})
    g = Neo4jSkillGraph("neo4j://x", "neo4j", "pw", driver=driver)
    g.learn_posting("a", "Platform Developer", ["Rust", "Kafka"])
    g.learn_posting("b", "Platform Developer", ["Rust", "Kafka"])
    driver.down = True
    assert g.neighbours("TypeScript")["JavaScript"] == "superset language"  # seed data in memory
    assert g.related_skills_for_gap(["Kafka"], ["Rust"])[0]["learned"] is True  # learned copy in memory
    assert g.skills_for_title("Senior Backend Developer")["title"] == "Backend Developer"
    assert g.stats()["backend"] == "neo4j" and g.stats()["postings_learned"] == 2
