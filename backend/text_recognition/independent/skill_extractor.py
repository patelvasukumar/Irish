"""
C1 - Text recognition: find skills and key details in a resume or job posting.

Pure functions only (no I/O) so they can be unit tested on their own.
The first version uses a curated skill dictionary + regular expressions.
It can later be upgraded to embeddings (Hugging Face) without changing
the function signatures.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

# canonical skill -> list of aliases (lower case)
SKILL_ALIASES: dict[str, list[str]] = {
    # Languages
    "Python": ["python", "python3"],
    "Java": ["java"],
    "JavaScript": ["javascript", "js", "ecmascript"],
    "TypeScript": ["typescript", "ts"],
    "C#": ["c#", "csharp", "c sharp"],
    "C++": ["c++", "cpp"],
    "C": ["c programming", "ansi c"],
    "Go": ["golang"],
    "Rust": ["rust"],
    "Kotlin": ["kotlin"],
    "Swift": ["swift"],
    "PHP": ["php"],
    "Ruby": ["ruby"],
    "R": ["r programming", "rstudio"],
    "SQL": ["sql", "t-sql", "pl/sql", "plsql"],
    "Bash": ["bash", "shell scripting", "shell script"],
    "PowerShell": ["powershell"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3", "sass", "scss"],
    # Frameworks / libraries
    "React": ["react", "react.js", "reactjs"],
    "React Native": ["react native"],
    "Angular": ["angular", "angularjs"],
    "Vue": ["vue", "vue.js", "vuejs"],
    "Node.js": ["node", "node.js", "nodejs"],
    "Express": ["express.js", "expressjs"],
    "Next.js": ["next.js", "nextjs"],
    "Django": ["django"],
    "Flask": ["flask"],
    "FastAPI": ["fastapi"],
    "Spring Boot": ["spring boot", "spring framework"],
    ".NET": [".net", "dotnet", "asp.net", ".net core"],
    "Flutter": ["flutter"],
    "Expo": ["expo"],
    "Tailwind CSS": ["tailwind", "tailwindcss"],
    "Bootstrap": ["bootstrap"],
    "jQuery": ["jquery"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "Scikit-learn": ["scikit-learn", "sklearn"],
    "TensorFlow": ["tensorflow"],
    "PyTorch": ["pytorch"],
    "Hugging Face": ["hugging face", "huggingface"],
    "LangChain": ["langchain"],
    "OpenCV": ["opencv"],
    # Data / AI
    "Machine Learning": ["machine learning", "ml"],
    "Deep Learning": ["deep learning"],
    "NLP": ["nlp", "natural language processing"],
    "Computer Vision": ["computer vision"],
    "LLM": ["llm", "large language model", "large language models", "generative ai", "genai"],
    "RAG": ["rag", "retrieval augmented generation", "retrieval-augmented generation"],
    "Data Analysis": ["data analysis", "data analytics"],
    "Data Visualization": ["data visualization", "tableau", "power bi"],
    "Statistics": ["statistics", "statistical analysis"],
    "Excel": ["excel", "microsoft excel", "ms excel"],
    # Databases
    "PostgreSQL": ["postgresql", "postgres"],
    "MySQL": ["mysql"],
    "SQL Server": ["sql server", "mssql"],
    "Oracle": ["oracle", "oracle database"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Neo4j": ["neo4j", "cypher"],
    "SQLite": ["sqlite"],
    "Firebase": ["firebase", "firestore"],
    # Cloud / DevOps
    "AWS": ["aws", "amazon web services", "ec2", "s3", "lambda"],
    "Azure": ["azure", "microsoft azure"],
    "Google Cloud": ["gcp", "google cloud", "google cloud platform"],
    "Docker": ["docker", "containers", "containerization"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Terraform": ["terraform"],
    "CI/CD": ["ci/cd", "continuous integration", "continuous deployment", "github actions", "jenkins", "gitlab ci"],
    "Linux": ["linux", "unix", "ubuntu"],
    "Windows Server": ["windows server", "active directory"],
    "Networking": ["networking", "tcp/ip", "dns", "dhcp", "vpn", "cisco"],
    "Git": ["git", "gitlab", "bitbucket"],
    # Practices
    "REST API": ["restful", "rest api", "rest apis", "api development"],
    "GraphQL": ["graphql"],
    "Microservices": ["microservices", "microservice"],
    "Agile": ["agile", "scrum", "kanban", "jira"],
    "Unit Testing": ["unit testing", "unit tests", "junit", "jest", "tdd"],
    "pytest": ["pytest"],
    "QA Testing": ["qa", "quality assurance", "test cases", "manual testing", "selenium", "automated testing"],
    "Object-Oriented Programming": ["oop", "object-oriented", "object oriented"],
    "Cybersecurity": ["cybersecurity", "information security", "penetration testing", "siem", "firewall"],
    "UI/UX Design": ["ui/ux", "ux", "ui design", "figma", "user experience"],
    "Mobile Development": ["mobile development", "android", "ios"],
    "Technical Support": ["technical support", "help desk", "helpdesk", "troubleshooting"],
    # Soft skills
    "Communication": ["communication", "communication skills", "verbal and written"],
    "Teamwork": ["teamwork", "team player", "collaboration", "collaborative"],
    "Problem Solving": ["problem solving", "problem-solving", "analytical"],
    "Leadership": ["leadership", "led a team", "team lead"],
    "Time Management": ["time management", "prioritize", "multitasking"],
    "Customer Service": ["customer service", "client facing", "customer-facing"],
    "Bilingual (English/French)": ["bilingual", "french"],
    # Data engineering
    "Kafka": ["kafka", "apache kafka"],
    "Apache Spark": ["apache spark", "pyspark", "spark"],
    "Airflow": ["airflow", "apache airflow"],
}

# Short aliases that are also common English words / letters need exact
# case-sensitive matching to avoid false positives.
_CASE_SENSITIVE = {"go": "Go", "r": "R", "c": "C", "ts": "TS", "js": "JS", "ml": "ML", "qa": "QA", "rag": "RAG", "ux": "UX", "ios": "iOS", "spark": "Spark"}

_PATTERNS: list[tuple[str, re.Pattern[str]]] = []
for _skill, _aliases in SKILL_ALIASES.items():
    for _alias in _aliases:
        flags = 0 if _alias in _CASE_SENSITIVE else re.IGNORECASE
        literal = _CASE_SENSITIVE.get(_alias, _alias)
        _PATTERNS.append((_skill, re.compile(r"(?<![\w+#.])" + re.escape(literal) + r"(?![\w+#])", flags)))

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}")
_YEARS_RE = re.compile(r"\b(\d{1,2})\+?\s*(?:years?|yrs?)", re.IGNORECASE)

CANADIAN_PROVINCES = {
    "ON": "Ontario", "QC": "Quebec", "BC": "British Columbia", "AB": "Alberta",
    "MB": "Manitoba", "SK": "Saskatchewan", "NS": "Nova Scotia", "NB": "New Brunswick",
    "NL": "Newfoundland and Labrador", "PE": "Prince Edward Island",
    "NT": "Northwest Territories", "YT": "Yukon", "NU": "Nunavut",
}
CANADIAN_CITIES = [
    "Ottawa", "Toronto", "Montreal", "Vancouver", "Calgary", "Edmonton", "Winnipeg",
    "Quebec City", "Hamilton", "Kitchener", "Waterloo", "London", "Halifax", "Victoria",
    "Saskatoon", "Regina", "Mississauga", "Brampton", "Markham", "Gatineau", "Kanata",
    "Burnaby", "Surrey", "Oakville", "Windsor", "Kingston", "Guelph", "Barrie",
    "St. John's", "Fredericton", "Moncton", "Charlottetown", "Whitehorse", "Yellowknife",
    # Ottawa area (where most of our team applies) and other common places
    "Nepean", "Orleans", "Barrhaven", "Stittsville", "Vaughan", "Richmond Hill", "Burlington",
    "Oshawa", "Whitby", "Pickering", "Ajax", "St. Catharines", "Niagara Falls", "Peterborough",
    "Belleville", "Cornwall", "Sudbury", "Thunder Bay", "North Bay", "Sault Ste. Marie",
    "Laval", "Longueuil", "Sherbrooke", "Trois-Rivieres", "Levis", "Saguenay",
    "Kelowna", "Kamloops", "Nanaimo", "Coquitlam", "Abbotsford", "Prince George",
    "Lethbridge", "Red Deer", "Saint John", "Dartmouth", "Brandon",
]
_CITY_TO_PROVINCE = {
    "Ottawa": "Ontario", "Toronto": "Ontario", "Hamilton": "Ontario", "Kitchener": "Ontario",
    "Waterloo": "Ontario", "London": "Ontario", "Mississauga": "Ontario", "Brampton": "Ontario",
    "Markham": "Ontario", "Kanata": "Ontario", "Oakville": "Ontario", "Windsor": "Ontario",
    "Kingston": "Ontario", "Guelph": "Ontario", "Barrie": "Ontario",
    "Montreal": "Quebec", "Quebec City": "Quebec", "Gatineau": "Quebec",
    "Vancouver": "British Columbia", "Victoria": "British Columbia", "Burnaby": "British Columbia",
    "Surrey": "British Columbia", "Calgary": "Alberta", "Edmonton": "Alberta",
    "Winnipeg": "Manitoba", "Saskatoon": "Saskatchewan", "Regina": "Saskatchewan",
    "Halifax": "Nova Scotia", "St. John's": "Newfoundland and Labrador",
    "Fredericton": "New Brunswick", "Moncton": "New Brunswick",
    "Charlottetown": "Prince Edward Island", "Whitehorse": "Yukon",
    "Yellowknife": "Northwest Territories",
    "Nepean": "Ontario", "Orleans": "Ontario", "Barrhaven": "Ontario", "Stittsville": "Ontario",
    "Vaughan": "Ontario", "Richmond Hill": "Ontario", "Burlington": "Ontario", "Oshawa": "Ontario",
    "Whitby": "Ontario", "Pickering": "Ontario", "Ajax": "Ontario", "St. Catharines": "Ontario",
    "Niagara Falls": "Ontario", "Peterborough": "Ontario", "Belleville": "Ontario", "Cornwall": "Ontario",
    "Sudbury": "Ontario", "Thunder Bay": "Ontario", "North Bay": "Ontario", "Sault Ste. Marie": "Ontario",
    "Laval": "Quebec", "Longueuil": "Quebec", "Sherbrooke": "Quebec", "Trois-Rivieres": "Quebec",
    "Levis": "Quebec", "Saguenay": "Quebec",
    "Kelowna": "British Columbia", "Kamloops": "British Columbia", "Nanaimo": "British Columbia",
    "Coquitlam": "British Columbia", "Abbotsford": "British Columbia", "Prince George": "British Columbia",
    "Lethbridge": "Alberta", "Red Deer": "Alberta", "Saint John": "New Brunswick",
    "Dartmouth": "Nova Scotia", "Brandon": "Manitoba",
}

# Short forms people write for a province ("Ont.", "B.C.", "Qué."), after dots and spaces are removed.
_PROVINCE_SHORT = {
    "ONT": "ON", "QUE": "QC", "PQ": "QC", "ALTA": "AB", "ALB": "AB", "SASK": "SK", "MAN": "MB",
    "NFLD": "NL", "NF": "NL", "LAB": "NL", "PEI": "PE", "IPE": "PE", "NWT": "NT", "TNO": "NT",
    "YUK": "YT", "YK": "YT", "NVT": "NU", "NUN": "NU", "CB": "BC", "NE": "NS",
}
# French names (the accents are removed before comparing)
_PROVINCE_FRENCH = {
    "colombie-britannique": "BC", "nouvelle-ecosse": "NS", "nouveau-brunswick": "NB",
    "terre-neuve-et-labrador": "NL", "ile-du-prince-edouard": "PE",
    "territoires du nord-ouest": "NT", "territoires du nord ouest": "NT",
}


def strip_accents(text: str) -> str:
    """'Montréal' -> 'Montreal' (accents removed, so both spellings match)."""
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")


def normalize_city(value: str | None) -> str | None:
    """A known Canadian city in one spelling ('Montréal', 'montreal' -> 'Montreal'); others as typed."""
    if not value or not value.strip():
        return None
    v = " ".join(value.split())
    key = strip_accents(v).lower()
    for name in CANADIAN_CITIES:
        if name.lower() == key:
            return name
    return v


def normalize_province(value: str | None) -> str | None:
    """Store provinces as full names: "ON", "Ont.", "Québec" -> "Ontario" / "Quebec" (filters then match)."""
    if not value or not value.strip():
        return None
    v = value.strip()
    plain = " ".join(strip_accents(v).split())
    code = re.sub(r"[.\s]", "", plain).upper()
    code = _PROVINCE_SHORT.get(code, code)
    if code in CANADIAN_PROVINCES:
        return CANADIAN_PROVINCES[code]
    for full in CANADIAN_PROVINCES.values():
        if full.lower() == plain.lower():
            return full
    if plain.lower() in _PROVINCE_FRENCH:
        return CANADIAN_PROVINCES[_PROVINCE_FRENCH[plain.lower()]]
    return v


def clip_text(text: str, limit: int = 120) -> str:
    """Shorten at a word boundary so titles never end mid-word."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") or text[:limit]


def normalize_text(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


_OPTIONAL_RE = re.compile(
    r"^\s*(nice[\s-]*to[\s-]*haves?|good[\s-]*to[\s-]*have|bonus( points)?|"
    r"preferred( qualifications| skills)?|(an? )?assets?|a plus)\b",
    re.IGNORECASE,
)


def split_optional(text: str) -> tuple[str, str]:
    """Split a posting into required text and optional (nice to have) text."""
    required: list[str] = []
    optional: list[str] = []
    in_optional = False
    for line in (text or "").splitlines():
        if not line.strip():
            in_optional = False
            required.append(line)
        elif _OPTIONAL_RE.match(line):
            in_optional = True
            optional.append(line)
        elif in_optional:
            optional.append(line)
        else:
            required.append(line)
    return "\n".join(required), "\n".join(optional)


def extract_skills(text: str) -> list[str]:
    """Return canonical skills found in the text, most mentioned first."""
    counts: Counter[str] = Counter()
    for skill, pattern in _PATTERNS:
        hits = len(pattern.findall(text or ""))
        if hits:
            counts[skill] += hits
    return [skill for skill, _ in counts.most_common()]


def extract_contact(text: str) -> dict[str, str | None]:
    email = _EMAIL_RE.search(text or "")
    phone = _PHONE_RE.search(text or "")
    return {"email": email.group(0) if email else None, "phone": phone.group(0) if phone else None}


def extract_years_experience(text: str) -> int | None:
    years = [int(m) for m in _YEARS_RE.findall(text or "") if int(m) < 40]
    return max(years) if years else None


def _city_matches(text: str) -> list[tuple[int, str]]:
    """(position, city) for every known Canadian city in the text, accents ignored ('Montréal')."""
    found = []
    for name in CANADIAN_CITIES:
        m = re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text)
        if m:
            found.append((m.start(), name))
    return sorted(found)


def extract_location(text: str) -> dict[str, str | None]:
    """
    The Canadian city / province of a posting: the city on a 'Location:' line first,
    else the city named first in the text (not the first one in our list).
    """
    plain = strip_accents(text or "")
    city = None
    for line in plain.splitlines():
        if re.match(r"(?i)\s*(job\s*)?(location|lieu|work location|based in)\b", line):
            hits = _city_matches(line)
            if hits:
                city = hits[0][1]
                break
    if city is None:
        hits = _city_matches(plain)
        city = hits[0][1] if hits else None
    province = _CITY_TO_PROVINCE.get(city or "")
    if not province:
        for code, full in CANADIAN_PROVINCES.items():
            if re.search(r"\b" + re.escape(full) + r"\b", plain) or re.search(r",\s*" + code + r"\b", plain):
                province = full
                break
    return {"city": city, "province": province}


# Website menus that a screenshot (C3) or a copied page puts above the posting.
_PAGE_CHROME = re.compile(
    r"(?i)\b(sign ?in|log ?in|sign ?up|register|post a job|search jobs?|menu|my jobs|saved jobs|"
    r"skip to (main )?content|home)\b"
)
_NOT_A_COMPANY = re.compile(
    r"(?i)\b(remote|hybrid|on-?site|full[- ]?time|part[- ]?time|permanent|contract|temporary|job|description|"
    r"about|overview|apply|posted|salary|summary|responsibilities|requirements|location)\b"
)


def _is_page_chrome(line: str) -> bool:
    return bool(_PAGE_CHROME.search(line)) and (len(line.split()) <= 8 or "|" in line)


def _looks_like_company_line(line: str) -> bool:
    """'Northern Lights Analytics' or 'Maple Software Inc.' on its own line under the title."""
    words = line.split()
    if not 1 <= len(words) <= 5 or re.search(r"[\d,:;!?]", line) or _NOT_A_COMPANY.search(line):
        return False
    return all(w[0].isupper() or w in {"&", "and", "of"} for w in words)


def guess_title_and_company(text: str) -> dict[str, str | None]:
    """Best-effort guess of the job title and company from a posting."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    while len(lines) > 1 and _is_page_chrome(lines[0]):
        lines = lines[1:]  # skip the job board's menu bar
    title = company = None
    for line in lines[:15]:
        # English and French labels ("Titre du poste :", "Entreprise :") - postings from Quebec
        m = re.match(r"(?i)^(job\s*title|position|role|titre du poste|titre|poste)\s*[:\-]\s*(.+)$", line)
        if m and not title:
            title = m.group(2).strip()
        m = re.match(r"(?i)^(company|employer|organi[sz]ation|entreprise|employeur|soci[ée]t[ée])\s*[:\-]\s*(.+)$", line)
        if m and not company:
            company = m.group(2).strip()
    if not title and lines:
        title = clip_text(lines[0], 120)
        # "Backend Developer at Acme, Ottawa ON" -> title + company
        m = re.match(r"^(.{3,80}?)\s+(?:at|@)\s+([A-Z][\w&.'\- ]{1,40}?)\s*(?:[,(|\-\u2013\u2014]|$)", lines[0])
        if m:
            title = m.group(1).strip()
            company = company or m.group(2).strip()
    if not company and len(lines) > 1:
        # Second line such as "Shopify - Ottawa, ON (Hybrid)" or "Shopify | Remote"
        m = re.match(r"^([A-Z][\w&.' ]{0,40}?)\s+[\-\u2013\u2014|\u00b7\u2022]\s+\S", lines[1])
        if m:
            company = m.group(1).strip()
        elif title == clip_text(lines[0], 120) and _looks_like_company_line(lines[1]):
            company = lines[1]
    if not company:
        # "at Acme" / "Join Acme" - only a capitalised name, never "join our team"
        m = re.search(
            r"\b(?i:at|join)\s+(?!(?i:our|the|a|an|us|this|my|your)\b)([A-Z][\w&.\- ]{1,40}?)(?:[,.!\n]| is | we | as )",
            text or "",
        )
        if m:
            company = m.group(1).strip()
    return {"title": title, "company": company}


def split_sections(text: str) -> dict[str, str]:
    """Split a resume into its common sections."""
    headers = {
        "summary": r"summary|profile|objective|about me",
        "skills": r"skills|technical skills|core competencies",
        "experience": r"experience|work experience|employment|work history",
        "education": r"education|academic",
        "projects": r"projects|personal projects",
        "certifications": r"certifications?|licenses?",
    }
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in (text or "").splitlines():
        stripped = line.strip().strip(":").strip("#").strip()
        matched = next(
            (key for key, rx in headers.items() if re.fullmatch(f"(?i)({rx})", stripped)), None
        )
        if matched:
            current = matched
            sections.setdefault(current, [])
        else:
            sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def analyse_document(text: str, kind: str = "resume") -> dict:
    """Full C1 analysis for a resume or job posting."""
    text = normalize_text(text)
    result: dict = {
        "kind": kind,
        "skills": extract_skills(text),
        "word_count": len(text.split()),
        "location": extract_location(text),
    }
    if kind == "resume":
        result["contact"] = extract_contact(text)
        result["sections"] = list(split_sections(text).keys())
    else:
        required, optional = split_optional(text)
        required_skills = extract_skills(required)
        # Skills only in a "nice to have" section are shown, but never count as missing.
        result["skills"] = required_skills
        result["optional_skills"] = [s for s in extract_skills(optional) if s not in required_skills]
        result.update(guess_title_and_company(text))
        result["years_experience_required"] = extract_years_experience(text)
    return result


def compare_skills(resume_skills: list[str], posting_skills: list[str]) -> dict:
    """Matching and missing skills + a simple match score (0-100)."""
    resume_set = {s.lower() for s in resume_skills}
    matched = [s for s in posting_skills if s.lower() in resume_set]
    missing = [s for s in posting_skills if s.lower() not in resume_set]
    extra = [s for s in resume_skills if s.lower() not in {p.lower() for p in posting_skills}]
    score = round(100 * len(matched) / len(posting_skills)) if posting_skills else 0
    return {"matched": matched, "missing": missing, "extra": extra, "score": score}
