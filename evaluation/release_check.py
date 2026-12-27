"""Check the candidate source tree and README links without exposing secret values."""
from pathlib import Path
import re
import subprocess

ALLOWED = {".py", ".md", ".json", ".jsonl", ".yml", ".txt", ".toml", ".png", ".in", ".sha256", ".example", ""}
ALLOWED_PREVIEW_FILES = {"Dockerfile.kenya-preview", "Dockerfile.kenya-preview.dockerignore"}
RULES = [
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:gh[pousr]_[a-z0-9]{30,}|github_pat_[a-z0-9_]{30,}|sk-(?:proj-)?[a-z0-9_-]{24,})\b"),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"(?im)^[ \t]*(?:RAG_PROVIDER_KEY|RAG_ADMIN_TOKEN|RAG_READ_TOKEN)[ \t]*=[ \t]*[^\s#]+"),
]


def check(root=Path(".")):
    excluded = {".rag", ".rag-demo", "__pycache__", ".venv", ".git", ".pytest_cache"}
    filenames = set()
    for path in root.rglob("*"):
        local = path.relative_to(root)
        if not path.is_file() or excluded.intersection(local.parts) or any(p.startswith(".rag-") for p in local.parts):
            continue
        allowed_type = path.suffix.lower() in ALLOWED or local.as_posix() in ALLOWED_PREVIEW_FILES
        if not allowed_type or path.name in {".env", "secrets.toml"}:
            raise ValueError(f"Unexpected release file {local}")
        if path.stat().st_size > 5_000_000:
            raise ValueError(f"Unexpected large file {local}")
        filenames.add(local.as_posix())
        if path.suffix != ".png":
            content = path.read_text(encoding="utf8")
            if any(pattern.search(content) for pattern in RULES):
                raise ValueError(f"Potential credential in {local}")
    readme = (root / "README.md").read_text(encoding="utf8")
    for link in re.findall(r"\]\(([^()]+)\)", readme):
        if link.startswith(("https://", "#")):
            continue
        if link.split("#")[0] not in filenames:
            raise ValueError(f"Broken README target {link}")
    return sorted(filenames)


if __name__ == "__main__":
    print(f"{len(check())} release files checked")
