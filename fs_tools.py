"""
fs_tools.py
===========
Core file system tools for the LLM-Powered File System Assistant.

Provides four primary tools:
  - read_file      : Read PDF, DOCX, or TXT files and return text content + metadata
  - list_files     : List files in a directory with optional extension filter
  - write_file     : Write text content to a file, creating directories as needed
  - search_in_file : Case-insensitive keyword search returning matches with context

All tools return structured dicts with a `success` boolean for easy LLM consumption.
"""

import os
import json
import datetime
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _file_metadata(filepath: str) -> dict:
    """Return basic metadata dict for a given filepath."""
    p = Path(filepath)
    stat = p.stat()
    return {
        "filename": p.name,
        "extension": p.suffix.lower(),
        "size_bytes": stat.st_size,
        "modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(),
    }


def _read_txt(filepath: str) -> str:
    """Read plain-text file content."""
    with open(filepath, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _read_pdf(filepath: str) -> str:
    """Read text content from a PDF using pypdf."""
    try:
        import pypdf  # type: ignore
    except ImportError:
        raise ImportError(
            "pypdf is required to read PDF files. Install it with: pip install pypdf"
        )

    text_parts = []
    with open(filepath, "rb") as fh:
        reader = pypdf.PdfReader(fh)
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return "\n".join(text_parts)


def _read_docx(filepath: str) -> str:
    """Read text content from a DOCX file using python-docx."""
    try:
        import docx  # type: ignore
    except ImportError:
        raise ImportError(
            "python-docx is required to read DOCX files. Install it with: pip install python-docx"
        )

    doc = docx.Document(filepath)
    paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
    return "\n".join(paragraphs)


# ---------------------------------------------------------------------------
# Tool 1: read_file
# ---------------------------------------------------------------------------

def read_file(filepath: str) -> dict:
    """
    Read a file (PDF, DOCX, or TXT) and return its text content along with metadata.

    Args:
        filepath (str): Absolute or relative path to the file to read.

    Returns:
        dict: {
            "success"  : bool,
            "content"  : str   – extracted text (empty string on failure),
            "metadata" : dict  – filename, extension, size_bytes, modified,
            "error"    : str   – error message (only present on failure)
        }

    Supported formats: .txt, .pdf, .docx
    """
    filepath = os.path.abspath(filepath)

    if not os.path.exists(filepath):
        return {
            "success": False,
            "content": "",
            "metadata": {},
            "error": f"File not found: {filepath}",
        }

    if not os.path.isfile(filepath):
        return {
            "success": False,
            "content": "",
            "metadata": {},
            "error": f"Path is not a file: {filepath}",
        }

    ext = Path(filepath).suffix.lower()
    readers = {
        ".txt": _read_txt,
        ".pdf": _read_pdf,
        ".docx": _read_docx,
    }

    if ext not in readers:
        return {
            "success": False,
            "content": "",
            "metadata": _file_metadata(filepath),
            "error": (
                f"Unsupported file extension '{ext}'. "
                f"Supported: {', '.join(readers)}"
            ),
        }

    try:
        content = readers[ext](filepath)
        return {
            "success": True,
            "content": content,
            "metadata": _file_metadata(filepath),
        }
    except Exception as exc:  # pylint: disable=broad-except
        return {
            "success": False,
            "content": "",
            "metadata": {},
            "error": f"Failed to read file: {exc}",
        }


# ---------------------------------------------------------------------------
# Tool 2: list_files
# ---------------------------------------------------------------------------

def list_files(directory: str, extension: Optional[str] = None) -> list:
    """
    List all files in a directory, optionally filtered by extension.

    Args:
        directory (str): Path to the directory to scan.
        extension (str, optional): Extension filter, e.g. '.pdf' or 'pdf'.
                                   Pass None to list all files.

    Returns:
        list: A list of dicts, one per file:
              {
                  "name"      : str  – filename,
                  "path"      : str  – absolute path,
                  "size_bytes": int,
                  "modified"  : str  – ISO-8601 timestamp,
                  "extension" : str
              }
              Returns an empty list if directory does not exist.
    """
    directory = os.path.abspath(directory)

    if not os.path.isdir(directory):
        return []

    # Normalise extension filter
    if extension is not None:
        ext_filter = extension if extension.startswith(".") else f".{extension}"
        ext_filter = ext_filter.lower()
    else:
        ext_filter = None

    results = []
    for entry in os.scandir(directory):
        if not entry.is_file():
            continue
        file_ext = Path(entry.name).suffix.lower()
        if ext_filter and file_ext != ext_filter:
            continue
        stat = entry.stat()
        results.append(
            {
                "name": entry.name,
                "path": os.path.abspath(entry.path),
                "size_bytes": stat.st_size,
                "modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "extension": file_ext,
            }
        )

    results.sort(key=lambda f: f["name"])
    return results


# ---------------------------------------------------------------------------
# Tool 3: write_file
# ---------------------------------------------------------------------------

def write_file(filepath: str, content: str) -> dict:
    """
    Write text content to a file, creating any missing parent directories.

    Args:
        filepath (str): Destination path (absolute or relative).
        content  (str): Text content to write.

    Returns:
        dict: {
            "success"      : bool,
            "filepath"     : str – absolute path that was written,
            "bytes_written": int,
            "message"      : str,
            "error"        : str – only present on failure
        }
    """
    filepath = os.path.abspath(filepath)

    try:
        parent = Path(filepath).parent
        parent.mkdir(parents=True, exist_ok=True)

        with open(filepath, "w", encoding="utf-8") as fh:
            fh.write(content)

        bytes_written = os.path.getsize(filepath)
        return {
            "success": True,
            "filepath": filepath,
            "bytes_written": bytes_written,
            "message": f"Successfully wrote {bytes_written} bytes to '{filepath}'.",
        }
    except Exception as exc:  # pylint: disable=broad-except
        return {
            "success": False,
            "filepath": filepath,
            "bytes_written": 0,
            "error": f"Failed to write file: {exc}",
        }


# ---------------------------------------------------------------------------
# Tool 4: search_in_file
# ---------------------------------------------------------------------------

def search_in_file(filepath: str, keyword: str) -> dict:
    """
    Search for a keyword (case-insensitive) in a file and return matching lines
    with surrounding context.

    Args:
        filepath (str): Path to the file to search.
        keyword  (str): The keyword or phrase to search for.

    Returns:
        dict: {
            "success"    : bool,
            "keyword"    : str,
            "filepath"   : str,
            "match_count": int,
            "matches"    : list of {
                "line_number": int (1-indexed),
                "line"       : str,
                "context"    : str  – up to 1 line before and after
            },
            "error"      : str  – only present on failure
        }
    """
    filepath = os.path.abspath(filepath)

    if not os.path.exists(filepath):
        return {
            "success": False,
            "keyword": keyword,
            "filepath": filepath,
            "match_count": 0,
            "matches": [],
            "error": f"Path not found: {filepath}",
        }

    # Helper function to search a single file
    def _search_single_file(fpath: str) -> list:
        ext = Path(fpath).suffix.lower()
        if ext in (".pdf", ".docx"):
            res = read_file(fpath)
            if not res["success"]:
                return []
            lines = res["content"].splitlines()
        else:
            try:
                with open(fpath, "r", encoding="utf-8", errors="replace") as fh:
                    lines = fh.read().splitlines()
            except Exception:
                return []

        kw_lower = keyword.lower()
        file_matches = []
        fname = Path(fpath).name
        for idx, line in enumerate(lines):
            if kw_lower in line.lower():
                ctx_lines = []
                if idx > 0:
                    ctx_lines.append(lines[idx - 1])
                ctx_lines.append(line)
                if idx < len(lines) - 1:
                    ctx_lines.append(lines[idx + 1])
                context = "\n".join(ctx_lines)

                file_matches.append({
                    "file": fname,
                    "filepath": fpath,
                    "line_number": idx + 1,
                    "line": line,
                    "context": context,
                })
        return file_matches

    matches = []
    if os.path.isdir(filepath):
        for entry in list_files(filepath):
            matches.extend(_search_single_file(entry["path"]))
    else:
        matches.extend(_search_single_file(filepath))

    return {
        "success": True,
        "keyword": keyword,
        "filepath": filepath,
        "match_count": len(matches),
        "matches": matches,
    }


# ---------------------------------------------------------------------------
# Self-test (run directly: python fs_tools.py)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import tempfile

    print("=" * 60)
    print("fs_tools.py – Self-Test")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmp:
        # --- write_file ---
        test_path = os.path.join(tmp, "subdir", "hello.txt")
        result = write_file(test_path, "Hello, World!\nThis is a test file.\nPython is great.")
        print(f"\n[write_file] {result}")
        assert result["success"], "write_file failed"

        # --- read_file ---
        result = read_file(test_path)
        print(f"\n[read_file] success={result['success']}, chars={len(result['content'])}")
        assert result["success"]

        # --- list_files ---
        files = list_files(os.path.join(tmp, "subdir"), extension=".txt")
        print(f"\n[list_files] found {len(files)} .txt file(s): {[f['name'] for f in files]}")
        assert len(files) == 1

        # --- search_in_file ---
        result = search_in_file(test_path, "python")
        print(f"\n[search_in_file] keyword='python', matches={result['match_count']}")
        assert result["match_count"] == 1

        # --- error handling ---
        bad = read_file("/nonexistent/path/file.txt")
        print(f"\n[error handling] {bad['error']}")
        assert not bad["success"]

    print("\n[PASS] All self-tests passed!")
