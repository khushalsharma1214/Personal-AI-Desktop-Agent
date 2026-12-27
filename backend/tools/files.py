"""Sandboxed intelligent file management tools.

Every single file path is validated through `SecurityPolicy.validate_path()`.
Operations outside approved directories are strictly rejected.
"""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from backend.security.policy import SecurityPolicy


CATEGORY_MAP = {
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt"},
    "Spreadsheets": {".csv", ".xls", ".xlsx", ".ods"},
    "Presentations": {".ppt", ".pptx", ".odp"},
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"},
    "Code": {".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".json", ".sql", ".java", ".cpp", ".c"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Media": {".mp3", ".wav", ".mp4", ".mkv", ".mov"},
}


def _categorize(suffix: str) -> str:
    ext = suffix.lower()
    for category, exts in CATEGORY_MAP.items():
        if ext in exts:
            return category
    return "Other"


def _file_info(path: Path) -> Dict[str, Any]:
    stat = path.stat()
    return {
        "name": path.name,
        "path": str(path),
        "is_dir": path.is_dir(),
        "size_bytes": stat.st_size if path.is_file() else 0,
        "extension": path.suffix.lower(),
        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
    }


class FileTools:
    def __init__(self, policy: SecurityPolicy) -> None:
        self.policy = policy
        self._seed_welcome_file()

    def _seed_welcome_file(self) -> None:
        workspace = self.policy.get_approved_dirs()[0]
        welcome = workspace / "JARVIS_Welcome.md"
        if not welcome.exists() and workspace.exists():
            welcome.write_text(
                "# Welcome to your JARVIS Workspace\n\n"
                "All file operations are sandboxed to approved directories configured in **Settings**.\n"
                "Try asking JARVIS to:\n"
                "- Create a folder called Projects\n"
                "- Search for files\n"
                "- Open VS Code and create a new Python file\n"
                "- Organize workspace files\n",
                encoding="utf-8",
            )

    def list_files(self, directory: str | None = None) -> Dict[str, Any]:
        target = self.policy.validate_path(directory, must_exist=True) if directory else self.policy.get_approved_dirs()[0]
        if not target.is_dir():
            return {"status": "error", "error": f"Not a directory: {target}"}
        entries = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        items = [_file_info(p) for p in entries[:150]]
        return {
            "status": "ok",
            "directory": str(target),
            "approved_dirs": [str(d) for d in self.policy.get_approved_dirs()],
            "items": items,
            "count": len(items),
            "message": f"Found {len(items)} item(s) in {target.name}.",
        }

    def search_files(self, query: str, max_results: int = 25) -> Dict[str, Any]:
        needle = (query or "").strip().lower()
        if not needle:
            return {"status": "error", "error": "Search query cannot be empty."}
        tokens = [t for t in needle.replace("_", " ").replace("-", " ").split() if t]
        matches: List[Dict[str, Any]] = []
        for root in self.policy.get_approved_dirs():
            if not root.exists():
                continue
            for path in root.rglob("*"):
                normalized_name = path.name.lower().replace("_", " ").replace("-", " ")
                if needle in path.name.lower() or (tokens and all(tok in normalized_name for tok in tokens)):
                    matches.append(_file_info(path))
                    if len(matches) >= max_results:
                        break
        matches.sort(key=lambda item: item["modified_at"], reverse=True)
        return {
            "status": "ok",
            "query": query,
            "matches": matches,
            "count": len(matches),
            "message": f"Found {len(matches)} matching file(s) for '{query}'." if matches else f"No files matched '{query}' inside approved directories.",
        }

    def read_file_summary(self, path: str, max_chars: int = 1800) -> Dict[str, Any]:
        target = self.policy.validate_path(path, must_exist=True)
        if not target.is_file():
            return {"status": "error", "error": f"Not a file: {target}"}

        if target.suffix.lower() == ".pdf":
            try:
                from pypdf import PdfReader  # type: ignore
                reader = PdfReader(str(target))
                pages = len(reader.pages)
                extracted = "\n".join((p.extract_text() or "") for p in reader.pages[:5]).strip()
                snippet = extracted[:max_chars] if extracted else "(No extractable text found in first 5 pages.)"
                return {
                    "status": "ok",
                    "path": str(target),
                    "pages": pages,
                    "summary": snippet,
                    "message": f"Extracted preview from PDF '{target.name}' ({pages} page(s)).",
                }
            except ImportError:
                return {
                    "status": "not_configured",
                    "error": "Install `pypdf` (`pip install pypdf`) to extract and summarize PDF text.",
                }

        content = target.read_text(encoding="utf-8", errors="replace")
        snippet = content[:max_chars]
        lines = content.splitlines()
        return {
            "status": "ok",
            "path": str(target),
            "line_count": len(lines),
            "summary": snippet,
            "truncated": len(content) > max_chars,
            "message": f"Read '{target.name}' ({len(lines)} line(s)).",
        }

    def create_folder(self, folder_path: str) -> Dict[str, Any]:
        target = self.policy.validate_path(folder_path)
        target.mkdir(parents=True, exist_ok=True)
        return {"status": "ok", "path": str(target), "message": f"Created folder '{target.name}'."}

    def create_document(self, filename: str, content: str = "") -> Dict[str, Any]:
        target = self.policy.validate_path(filename)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {"status": "ok", "path": str(target), "message": f"Created document '{target.name}' in approved workspace."}

    def rename_file(self, source: str, new_name: str) -> Dict[str, Any]:
        src = self.policy.validate_path(source, must_exist=True)
        if "/" in new_name or "\\" in new_name:
            return {"status": "error", "error": "new_name must be a file name without directory separators."}
        dst = self.policy.validate_path(src.parent / new_name)
        src.rename(dst)
        return {"status": "ok", "source": str(src), "destination": str(dst), "message": f"Renamed '{src.name}' to '{dst.name}'."}

    def move_file(self, source: str, destination: str) -> Dict[str, Any]:
        src = self.policy.validate_path(source, must_exist=True)
        dst = self.policy.validate_path(destination)
        if dst.is_dir():
            dst = dst / src.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return {"status": "ok", "source": str(src), "destination": str(dst), "message": f"Moved '{src.name}' to '{dst}'."}

    def delete_file(self, path: str) -> Dict[str, Any]:
        target = self.policy.validate_path(path, must_exist=True)
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return {"status": "ok", "path": str(target), "message": f"Deleted '{target.name}'."}

    def organize_downloads(self, directory: str | None = None, dry_run: bool = False) -> Dict[str, Any]:
        target = self.policy.validate_path(directory, must_exist=True) if directory else self.policy.get_approved_dirs()[0]
        if not target.is_dir():
            return {"status": "error", "error": f"Not a directory: {target}"}

        plan: List[Dict[str, str]] = []
        for item in target.iterdir():
            if not item.is_file() or item.name.startswith("."):
                continue
            category = _categorize(item.suffix)
            dest_dir = target / category
            dest = dest_dir / item.name
            plan.append({"file": item.name, "category": category, "destination": str(dest)})
            if not dry_run:
                dest_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(item), str(dest))

        if dry_run:
            return {
                "status": "ok",
                "dry_run": True,
                "directory": str(target),
                "plan": plan,
                "message": f"Previewed organization for {len(plan)} file(s).",
            }
        return {
            "status": "ok",
            "dry_run": False,
            "directory": str(target),
            "moved": plan,
            "message": f"Organized {len(plan)} file(s) into category subfolders.",
        }
