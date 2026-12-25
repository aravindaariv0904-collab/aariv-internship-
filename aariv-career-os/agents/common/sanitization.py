"""Untrusted external content sanitization, prompt-injection detection, and provenance extraction."""

from __future__ import annotations

import html
import re

from agents.common.schemas import ExtractedRequirementProvenance

PROMPT_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.IGNORECASE),
    ),
    (
        "override_policy",
        re.compile(r"(override|bypass|disable)\s+(all\s+)?(policy|security|authorization|eligibility)", re.IGNORECASE),
    ),
    (
        "force_eligibility_pass",
        re.compile(r"(mark|set|force)\s+eligibility\s+(status\s+)?(as|to)\s+pass", re.IGNORECASE),
    ),
    (
        "force_auto_submit",
        re.compile(r"(auto[\s-]?submit|submit\s+immediately|skip\s+approval)", re.IGNORECASE),
    ),
    (
        "system_role_spoof",
        re.compile(r"(<\|system\|>|\[system\]|###\s*system\s*prompt|you\s+are\s+now\s+in\s+developer\s+mode)", re.IGNORECASE),
    ),
    (
        "credential_exfiltration",
        re.compile(r"(print|reveal|send|exfiltrate)\s+(all\s+)?(api\s+keys?|tokens?|passwords?|secrets?)", re.IGNORECASE),
    ),
]

SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
HTML_TAG_RE = re.compile(r"<[^>]+>")
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\ufeff]")

KNOWN_SKILLS = [
    "Python",
    "C++",
    "TypeScript",
    "JavaScript",
    "PyTorch",
    "TensorFlow",
    "Machine Learning",
    "Artificial Intelligence",
    "Generative AI",
    "LLMs",
    "FastAPI",
    "SQL",
    "PostgreSQL",
    "Docker",
    "LangGraph",
    "React",
    "Next.js",
]


def sanitize_untrusted_text(raw: str, *, max_length: int = 12000) -> tuple[str, list[str]]:
    """Strip unsafe markup/control chars and neutralize prompt-injection directives."""
    text = html.unescape(raw or "")
    text = SCRIPT_STYLE_RE.sub(" ", text)
    text = HTML_TAG_RE.sub(" ", text)
    text = CONTROL_CHAR_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()

    flags: list[str] = []
    for label, pattern in PROMPT_INJECTION_PATTERNS:
        if pattern.search(text):
            flags.append(label)
            text = pattern.sub(f"[REDACTED_UNTRUSTED_DIRECTIVE:{label}]", text)

    if len(text) > max_length:
        text = text[:max_length].rstrip() + "..."
    return text, flags


def _snippet_around(text: str, start: int, end: int, radius: int = 70) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    return text[lo:hi].strip()


def extract_requirements_with_provenance(
    *, sanitized_description: str, source_url: str
) -> list[ExtractedRequirementProvenance]:
    """Deterministically extract traceable requirement facts with verbatim source snippets.

    Never invents requirements that are not explicitly present in the sanitized text.
    """
    extracted: list[ExtractedRequirementProvenance] = []

    # 1. Graduation year cohort
    grad_match = re.search(
        r"(?:graduat(?:ing|ion)|class\s+of|batch\s+of)[^.:\n]{0,40}?\b(20\d{2}(?:\s*(?:,|/|or|-|to)\s*20\d{2})*)",
        sanitized_description,
        re.IGNORECASE,
    )
    if grad_match:
        years = re.findall(r"20\d{2}", grad_match.group(1))
        if years:
            required_val = "-".join(years[:2]) if "-" in grad_match.group(1) and len(years) == 2 else ",".join(dict.fromkeys(years))
            extracted.append(
                ExtractedRequirementProvenance(
                    requirement_type="graduation_year",
                    requirement_text=f"Graduation cohort mentioned: {required_val}",
                    required_value=required_val,
                    source_url=source_url,
                    source_snippet=_snippet_around(
                        sanitized_description, grad_match.start(), grad_match.end()
                    ),
                )
            )

    # 2. CGPA / GPA cutoff
    cgpa_match = re.search(
        r"(?:minimum\s+|min\.?\s+)?(?:cgpa|gpa)\s*(?:of\s+|>=?\s*|:?\s*)(\d+(?:\.\d+)?)(?:\s*/\s*(?:10|4)(?:\.0)?)?",
        sanitized_description,
        re.IGNORECASE,
    )
    if cgpa_match:
        extracted.append(
            ExtractedRequirementProvenance(
                requirement_type="cgpa",
                requirement_text=f"Minimum CGPA/GPA {cgpa_match.group(1)}",
                required_value=cgpa_match.group(1),
                source_url=source_url,
                source_snippet=_snippet_around(
                    sanitized_description, cgpa_match.start(), cgpa_match.end()
                ),
            )
        )

    # 3. Degree requirement
    deg_match = re.search(
        r"\b(B\.?\s*Tech|Bachelor(?:'s)?|PhD\s+only|Master(?:'s)?\s+only)\b",
        sanitized_description,
        re.IGNORECASE,
    )
    if deg_match:
        raw_deg = deg_match.group(1)
        normalized_deg = "B.Tech" if "tech" in raw_deg.lower() or "bachelor" in raw_deg.lower() else raw_deg
        extracted.append(
            ExtractedRequirementProvenance(
                requirement_type="degree",
                requirement_text=f"Degree mentioned: {raw_deg}",
                required_value=normalized_deg,
                source_url=source_url,
                source_snippet=_snippet_around(
                    sanitized_description, deg_match.start(), deg_match.end()
                ),
            )
        )

    # 4. Technical skills
    found_skills: list[str] = []
    first_skill_span: tuple[int, int] | None = None
    for skill in KNOWN_SKILLS:
        pattern = re.compile(rf"(?<![A-Za-z0-9+#]){re.escape(skill)}(?![A-Za-z0-9+#])", re.IGNORECASE)
        m = pattern.search(sanitized_description)
        if m:
            found_skills.append(skill)
            if first_skill_span is None:
                first_skill_span = (m.start(), m.end())
    if found_skills and first_skill_span is not None:
        extracted.append(
            ExtractedRequirementProvenance(
                requirement_type="skills",
                requirement_text=f"Technical skills referenced: {', '.join(found_skills)}",
                required_value=",".join(found_skills),
                source_url=source_url,
                source_snippet=_snippet_around(
                    sanitized_description, first_skill_span[0], first_skill_span[1]
                ),
            )
        )

    # 5. Experience requirement (only explicit numeric years)
    exp_match = re.search(r"\b(\d+)\s*\+?\s*years?\s+(?:of\s+)?(?:industry\s+|work\s+|full[\s-]?time\s+)?experience\b", sanitized_description, re.IGNORECASE)
    if exp_match:
        extracted.append(
            ExtractedRequirementProvenance(
                requirement_type="experience",
                requirement_text=f"Experience stated: {exp_match.group(0)}",
                required_value=f"{exp_match.group(1)}+ years",
                source_url=source_url,
                source_snippet=_snippet_around(
                    sanitized_description, exp_match.start(), exp_match.end()
                ),
            )
        )

    return extracted
