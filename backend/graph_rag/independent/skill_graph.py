"""
C4 - Skill graph (in-memory version).

Same data model as the Neo4j graph (graph_service.py):

    (:Skill)-[:RELATED_TO {reason}]->(:Skill)       seed data below
    (:JobTitle)-[:REQUIRES]->(:Skill)               seed data below
    (:Posting {id, title})-[:NEEDS]->(:Skill)       learned from every job posting the user adds

The graph learns from the user's own postings: two skills that many postings
ask for together become related ("asked together in 3 job postings"), and a
job title that is not in the seed data gets the skills its postings ask for.

When Neo4j is not set up, this in-memory graph answers the same questions, so
the rest of the app works. database/neo4j_seed.cypher is generated from the
same SEED data, so both stay in sync.
"""
from __future__ import annotations

from collections import Counter, defaultdict

# Two skills count as related when at least this many job postings ask for both.
MIN_TOGETHER = 2
# A job title not in the seed data is learned after this many postings with that title.
MIN_TITLE_POSTINGS = 2

# (skill_a, skill_b, reason) - undirected relations
SKILL_RELATIONS: list[tuple[str, str, str]] = [
    ("JavaScript", "TypeScript", "superset language"),
    ("JavaScript", "React", "framework built on"),
    ("JavaScript", "Node.js", "runtime for"),
    ("JavaScript", "Vue", "framework built on"),
    ("JavaScript", "Angular", "framework built on"),
    ("TypeScript", "Angular", "default language of"),
    ("React", "React Native", "same component model"),
    ("React", "Next.js", "framework built on"),
    ("React Native", "Expo", "toolchain for"),
    ("React Native", "Mobile Development", "used for"),
    ("Flutter", "Mobile Development", "used for"),
    ("Kotlin", "Mobile Development", "used for"),
    ("Swift", "Mobile Development", "used for"),
    ("Kotlin", "Java", "JVM language"),
    ("Node.js", "Express", "framework built on"),
    ("Python", "Django", "framework built on"),
    ("Python", "Flask", "framework built on"),
    ("Python", "FastAPI", "framework built on"),
    ("Python", "Pandas", "library for"),
    ("Python", "Machine Learning", "main language for"),
    ("Pandas", "Data Analysis", "used for"),
    ("NumPy", "Pandas", "foundation of"),
    ("Data Analysis", "SQL", "commonly uses"),
    ("Data Analysis", "Excel", "commonly uses"),
    ("Data Analysis", "Data Visualization", "commonly uses"),
    ("Data Analysis", "Statistics", "based on"),
    ("Machine Learning", "Scikit-learn", "library for"),
    ("Machine Learning", "Deep Learning", "subfield"),
    ("Deep Learning", "PyTorch", "framework for"),
    ("Deep Learning", "TensorFlow", "framework for"),
    ("Deep Learning", "Computer Vision", "applied in"),
    ("Deep Learning", "NLP", "applied in"),
    ("NLP", "LLM", "includes"),
    ("LLM", "Hugging Face", "models from"),
    ("LLM", "RAG", "technique for"),
    ("LLM", "LangChain", "framework for"),
    ("RAG", "Neo4j", "graph store for"),
    ("Computer Vision", "OpenCV", "library for"),
    ("Java", "Spring Boot", "framework built on"),
    ("C#", ".NET", "framework for"),
    ("Java", "Object-Oriented Programming", "uses"),
    ("C#", "Object-Oriented Programming", "uses"),
    ("C++", "Object-Oriented Programming", "uses"),
    ("Python", "Object-Oriented Programming", "uses"),
    ("SQL", "PostgreSQL", "query language of"),
    ("SQL", "MySQL", "query language of"),
    ("SQL", "SQL Server", "query language of"),
    ("SQL", "Oracle", "query language of"),
    ("SQL", "SQLite", "query language of"),
    ("PostgreSQL", "MySQL", "similar relational database"),
    ("MongoDB", "Firebase", "NoSQL database"),
    ("REST API", "GraphQL", "API style"),
    ("REST API", "FastAPI", "built with"),
    ("REST API", "Express", "built with"),
    ("REST API", "Microservices", "communication for"),
    ("Docker", "Kubernetes", "orchestrated by"),
    ("Docker", "CI/CD", "used in"),
    ("Docker", "Linux", "runs on"),
    ("AWS", "Azure", "cloud platform"),
    ("AWS", "Google Cloud", "cloud platform"),
    ("Azure", "Google Cloud", "cloud platform"),
    ("Terraform", "AWS", "provisions"),
    ("CI/CD", "Git", "triggered by"),
    ("Linux", "Bash", "scripted with"),
    ("Windows Server", "PowerShell", "scripted with"),
    ("Linux", "Networking", "administered with"),
    ("Networking", "Cybersecurity", "foundation of"),
    ("Technical Support", "Networking", "requires"),
    ("Technical Support", "Customer Service", "requires"),
    ("QA Testing", "Unit Testing", "testing practice"),
    ("Unit Testing", "CI/CD", "runs in"),
    ("HTML", "CSS", "used together"),
    ("CSS", "Tailwind CSS", "framework for"),
    ("CSS", "Bootstrap", "framework for"),
    ("JavaScript", "jQuery", "library for"),
    ("UI/UX Design", "CSS", "implemented with"),
    ("Agile", "Teamwork", "requires"),
    ("Leadership", "Teamwork", "builds on"),
    ("Communication", "Customer Service", "core of"),
    ("Problem Solving", "Technical Support", "core of"),
]

JOB_TITLES: dict[str, list[str]] = {
    "Software Developer": ["Python", "Java", "JavaScript", "Git", "SQL", "REST API", "Unit Testing", "Agile", "Object-Oriented Programming"],
    "Frontend Developer": ["JavaScript", "TypeScript", "React", "HTML", "CSS", "Git", "REST API", "UI/UX Design"],
    "Backend Developer": ["Python", "Java", "Node.js", "SQL", "PostgreSQL", "REST API", "Docker", "Git", "Microservices"],
    "Full Stack Developer": ["JavaScript", "React", "Node.js", "SQL", "REST API", "Git", "Docker", "HTML", "CSS"],
    "Mobile Developer": ["React Native", "Flutter", "Kotlin", "Swift", "Mobile Development", "REST API", "Git"],
    "Data Analyst": ["SQL", "Excel", "Python", "Data Analysis", "Data Visualization", "Statistics", "Communication"],
    "Data Scientist": ["Python", "Machine Learning", "Statistics", "Pandas", "SQL", "Deep Learning", "Data Visualization"],
    "Data Engineer": ["Python", "SQL", "Apache Spark", "Airflow", "Kafka", "AWS", "Docker", "Git"],
    "Machine Learning Engineer": ["Python", "Machine Learning", "Deep Learning", "PyTorch", "TensorFlow", "Docker", "LLM"],
    "AI Developer": ["Python", "LLM", "RAG", "Hugging Face", "NLP", "LangChain", "REST API"],
    "DevOps Engineer": ["Linux", "Docker", "Kubernetes", "CI/CD", "AWS", "Terraform", "Bash", "Git"],
    "Cloud Engineer": ["AWS", "Azure", "Google Cloud", "Terraform", "Docker", "Linux", "Networking"],
    "QA Analyst": ["QA Testing", "Unit Testing", "Agile", "SQL", "Communication", "Problem Solving"],
    "IT Support Specialist": ["Technical Support", "Windows Server", "Networking", "Customer Service", "Problem Solving", "Communication"],
    "Network Administrator": ["Networking", "Linux", "Windows Server", "Cybersecurity", "PowerShell", "Bash"],
    "Cybersecurity Analyst": ["Cybersecurity", "Networking", "Linux", "Python", "Problem Solving"],
    "Database Administrator": ["SQL", "PostgreSQL", "SQL Server", "Oracle", "Linux", "Bash"],
}


class SkillGraph:
    backend_name = "in-memory"

    def __init__(self) -> None:
        self._adj: dict[str, dict[str, str]] = defaultdict(dict)
        for a, b, reason in SKILL_RELATIONS:
            self._adj[a.lower()][b] = reason
            self._adj[b.lower()][a] = reason
        self._titles = {t.lower(): (t, skills) for t, skills in JOB_TITLES.items()}
        self._postings: dict[str, tuple[str | None, list[str]]] = {}

    def neighbours(self, skill: str) -> dict[str, str]:
        return dict(self._adj.get(skill.lower(), {}))

    # ---- learning from job postings -------------------------------------------
    def learn_posting(self, posting_id: str, title: str | None, skills: list[str]) -> None:
        """Add (or replace) one job posting and the skills it asks for."""
        self._postings[posting_id] = (title, list(dict.fromkeys(skills)))

    def learn_many(self, rows: list[dict]) -> None:
        """rows: [{'id', 'title', 'skills'}] - used to load the saved postings at start-up."""
        for row in rows:
            SkillGraph.learn_posting(self, row["id"], row.get("title"), row.get("skills") or [])

    def forget_posting(self, posting_id: str) -> None:
        self._postings.pop(posting_id, None)

    def keep_only(self, posting_ids: set[str]) -> int:
        """Forget every learned posting not in posting_ids (old duplicates). Returns how many."""
        stale = [pid for pid in self._postings if pid not in posting_ids]
        for pid in stale:
            self._postings.pop(pid, None)
        return len(stale)

    def asked_together(self, skill: str) -> dict[str, int]:
        """Other skills and in how many job postings they were asked for with this one."""
        key = skill.lower()
        counts: Counter[str] = Counter()
        for _title, skills in self._postings.values():
            if any(s.lower() == key for s in skills):
                counts.update(s for s in skills if s.lower() != key)
        return dict(counts)

    def _learned_title(self, title: str) -> dict | None:
        key = " ".join((title or "").lower().split())
        if not key:
            return None
        same = [skills for t, skills in self._postings.values() if " ".join((t or "").lower().split()) == key]
        if len(same) < MIN_TITLE_POSTINGS:
            return None
        counts = Counter(s for skills in same for s in skills)
        return {"title": title.strip(), "skills": [s for s, _ in counts.most_common(12)], "learned_from": len(same)}

    def stats(self) -> dict:
        skills = set(self._adj) | {s.lower() for _t, sk in self._postings.values() for s in sk}
        return {
            "backend": self.backend_name, "skills": len(skills), "relations": len(SKILL_RELATIONS),
            "job_titles": len(JOB_TITLES), "postings_learned": len(self._postings),
        }

    def related_skills_for_gap(
        self, candidate_skills: list[str], missing_skills: list[str]
    ) -> list[dict]:
        """For each missing skill, which skills the candidate HAS are related to it."""
        have = {s.lower(): s for s in candidate_skills}
        out = []
        for missing in missing_skills:
            found = set()
            for neighbour, reason in self.neighbours(missing).items():
                if neighbour.lower() in have:
                    found.add(neighbour.lower())
                    out.append(
                        {"missing": missing, "related_skill_you_have": have[neighbour.lower()], "relation": reason}
                    )
            # Learned from the user's job postings: skills that are asked for together.
            together = sorted(self.asked_together(missing).items(), key=lambda kv: (-kv[1], kv[0]))
            for neighbour, count in together:
                if count >= MIN_TOGETHER and neighbour.lower() in have and neighbour.lower() not in found:
                    out.append({"missing": missing, "related_skill_you_have": have[neighbour.lower()],
                                "relation": f"asked together in {count} job postings", "learned": True})
        return out

    def skills_for_title(self, title: str) -> dict:
        """Best-matching known job title for a posting title, and its skills."""
        t = (title or "").lower()
        # 1) A known title phrase inside the posting title wins; the longest one
        #    so "data engineer" beats a generic "data" match ("Senior Data Engineer").
        phrases = [(key, val) for key, val in self._titles.items() if key in t]
        if phrases:
            _, (name, skills) = max(phrases, key=lambda kv: len(kv[0]))
            return {"title": name, "skills": skills}
        # 2) Otherwise require at least two shared words, so one generic word
        #    such as "data" or "developer" is not enough to pick a role.
        best, best_score = None, 0
        for key, (name, skills) in self._titles.items():
            score = sum(1 for w in set(key.split()) if w in t.split())
            if score > best_score:
                best, best_score = (name, skills), score
        if best and best_score >= 2:
            return {"title": best[0], "skills": best[1]}
        # 3) A title that is not in the seed data, learned from the user's job postings.
        return self._learned_title(title) or {"title": None, "skills": []}

    def subgraph(self, skills: list[str], depth: int = 1) -> dict:
        """Nodes + edges around a set of skills (used by the UI to draw the graph)."""
        nodes = {s for s in skills}
        edges = []
        frontier = set(skills)
        for _ in range(depth):
            nxt = set()
            for s in frontier:
                for n, reason in self.neighbours(s).items():
                    edges.append({"source": s, "target": n, "relation": reason})
                    if n not in nodes:
                        nxt.add(n)
            nodes |= nxt
            frontier = nxt
        unique = {(min(e["source"], e["target"]), max(e["source"], e["target"])): e for e in edges}
        return {"nodes": sorted(nodes), "edges": list(unique.values())}


def to_cypher() -> str:
    """Cypher script that loads the same seed data into Neo4j."""
    lines = ["// Generated by backend/graph_rag/independent/skill_graph.py", "CREATE CONSTRAINT skill_name IF NOT EXISTS FOR (s:Skill) REQUIRE s.name IS UNIQUE;",
             "CREATE CONSTRAINT title_name IF NOT EXISTS FOR (t:JobTitle) REQUIRE t.name IS UNIQUE;",
             "CREATE CONSTRAINT posting_id IF NOT EXISTS FOR (p:Posting) REQUIRE p.id IS UNIQUE;"]
    esc = lambda s: s.replace("\\", "\\\\").replace("'", "\\'")  # noqa: E731
    for a, b, reason in SKILL_RELATIONS:
        lines.append(
            f"MERGE (a:Skill {{name:'{esc(a)}'}}) MERGE (b:Skill {{name:'{esc(b)}'}}) "
            f"MERGE (a)-[:RELATED_TO {{reason:'{esc(reason)}'}}]->(b);"
        )
    for title, skills in JOB_TITLES.items():
        for s in skills:
            lines.append(
                f"MERGE (t:JobTitle {{name:'{esc(title)}'}}) MERGE (s:Skill {{name:'{esc(s)}'}}) MERGE (t)-[:REQUIRES]->(s);"
            )
    return "\n".join(lines) + "\n"


def cypher_statements() -> list[str]:
    """The seed script as separate statements (the Neo4j driver runs one at a time)."""
    return [line.rstrip(";") for line in to_cypher().splitlines() if line and not line.startswith("//")]


def job_key(posting: dict) -> str:
    """
    One key per job, so the same job saved twice is learned once.

    Reading the same posting again (a new application, "Change" and read again,
    or the same job once from its link and once as pasted text) makes a new
    saved row. Counting each row would make every skill of that one job
    "asked together in 2 job postings" with every other skill.
    Same company + title -> same job (as in the tracker); else same link; else the row id.
    """
    company = " ".join((posting.get("company") or "").lower().split())
    title = " ".join((posting.get("title") or "").lower().split())
    if company and title:
        return f"job:{company}|{title}"
    url = (posting.get("url") or "").strip().lower().split("#")[0].rstrip("/")
    if url:
        return "url:" + url
    return str(posting["id"])
