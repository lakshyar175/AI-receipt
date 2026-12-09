import hashlib
from pathlib import Path
from typing import Dict, List

DEFAULT_IGNORE_DIRS = {
    ".git",
    ".ai_index",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".next",
    ".pytest_cache",
    "coverage",
}

SUPPORTED_EXTENSIONS = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".md": "markdown",
    ".json": "json",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".css": "css",
    ".html": "html",
}


def compute_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8", errors="ignore")).hexdigest()


def crawl_repository(repo_root: str) -> List[Dict]:
    root = Path(repo_root).resolve()
    files: List[Dict] = []

    for path in root.rglob("*"):
        if any(part in DEFAULT_IGNORE_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            continue

        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        rel_path = path.relative_to(root).as_posix()
        files.append(
            {
                "path": rel_path,
                "language": SUPPORTED_EXTENSIONS[ext],
                "sha256": compute_sha256(content),
                "size_bytes": len(content.encode("utf-8")),
                "line_count": len(content.splitlines()),
                "content": content,
            }
        )

    files.sort(key=lambda f: f["path"])
    return files