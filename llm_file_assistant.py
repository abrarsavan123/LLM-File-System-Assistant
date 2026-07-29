"""
llm_file_assistant.py
=====================
LLM-Powered File System Assistant using OpenRouter (free models).

This module wires the four fs_tools functions into an agentic loop:
  1. User sends a natural-language query.
  2. The LLM decides which tool(s) to call.
  3. Tool results are fed back to the LLM.
  4. Steps 2-3 repeat until the LLM produces a final answer.

Usage:
    python llm_file_assistant.py

Environment variables (via .env file):
    OPENROUTER_API_KEY  - required  (get free key at openrouter.ai)
    OPENROUTER_MODEL    - optional, defaults to meta-llama/llama-3.1-8b-instruct:free
"""

import json
import os
import re
import sys
import time

from dotenv import load_dotenv

load_dotenv(override=True)  # Load .env file, overriding any system env vars

# Force UTF-8 output on Windows (avoids cp1252 UnicodeEncodeError)
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace", line_buffering=True)

try:
    from openai import OpenAI
except ImportError:
    print("openai package not found. Run: pip install openai")
    sys.exit(1)

import fs_tools

# ---------------------------------------------------------------------------
# ANSI colour helpers
# ---------------------------------------------------------------------------

RESET  = "\033[0m"
BOLD   = "\033[1m"
CYAN   = "\033[96m"
GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
DIM    = "\033[2m"


def _c(text: str, colour: str) -> str:
    """Wrap text in ANSI colour codes (skipped on Windows without ANSI support)."""
    return f"{colour}{text}{RESET}"


def _banner() -> None:
    print()
    print(_c("+" + "=" * 50 + "+", CYAN))
    print(_c("|   LLM-Powered File System Assistant            |", CYAN))
    print(_c("|   Powered by OpenRouter (Free)                 |", CYAN))
    print(_c("+" + "=" * 50 + "+", CYAN))
    print()
    print(_c("Type your query below. Examples:", DIM))
    print(_c('  - "Read all resumes in the resumes folder"', DIM))
    print(_c('  - "Find resumes mentioning Python experience"', DIM))
    print(_c('  - "Create a summary file for resume_john_doe.txt"', DIM))
    print(_c('  - "List all files in the resumes directory"', DIM))
    print(_c('  - Type "exit" or "quit" to leave.', DIM))
    print()


# ---------------------------------------------------------------------------
# OpenAI tool schemas (JSON Schema format)
# ---------------------------------------------------------------------------

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": (
                "Read a file from the filesystem (supports .txt, .pdf, .docx). "
                "Returns the full text content of the file along with metadata "
                "such as filename, size, and last-modified timestamp."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "Absolute or relative path to the file to read.",
                    }
                },
                "required": ["filepath"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": (
                "List all files inside a directory. "
                "Optionally filter by file extension (e.g., '.pdf', '.txt'). "
                "Returns file names, paths, sizes, and modification dates."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {
                        "type": "string",
                        "description": "Path to the directory to scan.",
                    },
                    "extension": {
                        "type": "string",
                        "description": (
                            "Optional file-extension filter, e.g. '.pdf' or 'txt'. "
                            "Omit or pass null to return all files."
                        ),
                    },
                },
                "required": ["directory"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": (
                "Write text content to a file. "
                "Creates any missing parent directories automatically. "
                "Use this to save summaries, reports, or any generated text."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "Destination file path.",
                    },
                    "content": {
                        "type": "string",
                        "description": "Text content to write into the file.",
                    },
                },
                "required": ["filepath", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_in_file",
            "description": (
                "Search for a keyword or phrase inside a specific file or across all files "
                "in a directory (case-insensitive). Returns matching lines along with context."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "Path to a single file or a directory to search (e.g. 'resumes' or 'resumes/resume_john_doe.txt').",
                    },
                    "keyword": {
                        "type": "string",
                        "description": "Keyword or phrase to search for.",
                    },
                },
                "required": ["filepath", "keyword"],
            },
        },
    },
]

# Map tool name → Python function
TOOL_DISPATCH = {
    "read_file": fs_tools.read_file,
    "list_files": fs_tools.list_files,
    "write_file": fs_tools.write_file,
    "search_in_file": fs_tools.search_in_file,
}

# ---------------------------------------------------------------------------
# Tool executor
# ---------------------------------------------------------------------------

# Project root = directory where this script lives
_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


def _normalize_path(path: str) -> str:
    """Fix common path mistakes that LLMs generate.

    - Strips leading '/' so '/resumes/' becomes 'resumes/'
    - Resolves relative paths from the project root (not cwd)
    - Handles both forward and backward slashes
    """
    path = path.strip()
    # Strip leading slash (LLMs often generate Unix-style absolute paths)
    path = path.lstrip("/").lstrip("\\")
    # If not already absolute, resolve relative to project root
    if not os.path.isabs(path):
        path = os.path.join(_PROJECT_ROOT, path)
    return os.path.normpath(path)


def _execute_tool(name: str, arguments: dict):
    """Call the appropriate fs_tools function and return a JSON-serialisable result."""
    fn = TOOL_DISPATCH.get(name)
    if fn is None:
        return {"success": False, "error": f"Unknown tool: {name}"}

    # Normalise any path arguments the LLM provides
    for key in ("filepath", "directory"):
        if key in arguments and isinstance(arguments[key], str):
            arguments[key] = _normalize_path(arguments[key])

    try:
        return fn(**arguments)
    except TypeError as exc:
        return {"success": False, "error": f"Invalid arguments for {name}: {exc}"}


# ---------------------------------------------------------------------------
# Agentic loop
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a helpful file system assistant. You have access to four tools:

1. list_files(directory, extension)  - list files in a directory
2. read_file(filepath)               - read a file's full text content
3. search_in_file(filepath, keyword) - search for a keyword in a single file or an entire directory
4. write_file(filepath, content)     - write text to a file

CRITICAL RULES:
- When asked to list files in a folder, use list_files (e.g. directory='resumes').
- When asked to search for a keyword across resumes, call search_in_file with filepath='resumes' and the keyword.
- When asked to read a specific resume, call read_file with the file path.
- When asked to create/save a summary, read the relevant file(s) and use write_file.
- Always provide clear, well-structured final answers with relevant details.
"""


def run_query(client: OpenAI, model: str, user_query: str) -> str:
    """
    Run a single user query through the agentic tool-calling loop.

    Args:
        client:     OpenAI-compatible client instance.
        model:      Model name to use.
        user_query: The user's natural-language query.

    Returns the final assistant text response.
    """
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_query},
    ]

    max_iterations = 20
    iteration = 0
    retries = 0
    max_retries = 3

    while iteration < max_iterations:
        iteration += 1

        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                tools=TOOL_DEFINITIONS,
                tool_choice="auto",
            )
        except Exception as api_err:
            err_str = str(api_err)

            # --- Malformed tool call ---
            if "tool_use_failed" in err_str or "tool call validation" in err_str:
                retries += 1
                if retries > max_retries:
                    print(_c("  (retrying without tools...)", DIM))
                    response = client.chat.completions.create(
                        model=model,
                        messages=messages,
                    )
                    return response.choices[0].message.content or ""
                print(_c(f"  (malformed tool call, retrying {retries}/{max_retries}...)", DIM))
                messages.append({
                    "role": "user",
                    "content": (
                        "Please use the provided tools correctly using the "
                        "function calling interface. Do not generate raw "
                        "function text. Call one tool at a time."
                    ),
                })
                continue

            # --- Rate limit (429) → wait and retry ---
            elif "rate_limit" in err_str or "429" in err_str:
                wait = 10
                m = re.search(r'try again in (?:(\d+)m)?([\d.]+)s', err_str)
                if m:
                    mins = int(m.group(1)) if m.group(1) else 0
                    secs = float(m.group(2))
                    wait = mins * 60 + secs + 1
                print(_c(f"  (rate limited, waiting {wait:.0f}s...)", YELLOW))
                time.sleep(wait)
                continue
            else:
                raise

        message = response.choices[0].message

        # If no tool calls -> final answer
        if not message.tool_calls:
            return message.content or ""

        # Append assistant message with tool calls
        messages.append(message)

        # Process each tool call
        for tool_call in message.tool_calls:
            tool_name = tool_call.function.name
            try:
                arguments = json.loads(tool_call.function.arguments)
            except json.JSONDecodeError:
                arguments = {}

            print(
                _c(f"  >> Calling tool: {tool_name}", YELLOW)
                + _c(f"({json.dumps(arguments, indent=None)})", DIM)
            )

            result = _execute_tool(tool_name, arguments)

            # Truncate very large results to avoid token overflow
            result_str = json.dumps(result, ensure_ascii=False)
            if len(result_str) > 12_000:
                result_str = result_str[:12_000] + "... [truncated]"

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result_str,
                }
            )

    return "Maximum tool iterations reached. The task may be incomplete."


# ---------------------------------------------------------------------------
# Interactive CLI
# ---------------------------------------------------------------------------

# OpenRouter API (free models available)
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "nvidia/nemotron-3-super-120b-a12b:free"


def main() -> None:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        print(
            _c(
                "OPENROUTER_API_KEY not found.\n"
                "    1. Get a free key at: https://openrouter.ai/keys\n"
                "       (sign in with Google - no credit card needed)\n"
                "    2. Add to .env file:  OPENROUTER_API_KEY=sk-or-...",
                RED,
            )
        )
        sys.exit(1)

    model = os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL)
    client = OpenAI(
        api_key=api_key,
        base_url=OPENROUTER_BASE_URL,
        default_headers={
            "HTTP-Referer": "https://github.com/llm-file-assistant",
            "X-Title": "LLM File System Assistant",
        },
    )

    _banner()
    print(_c(f"Model: {model}", DIM))
    print()

    while True:
        try:
            user_input = input(_c("You: ", BOLD + GREEN)).strip()
        except (KeyboardInterrupt, EOFError):
            print("\n" + _c("Goodbye!", CYAN))
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "q"}:
            print(_c("Goodbye!", CYAN))
            break

        print()
        print(_c("Assistant is thinking...", DIM))

        try:
            answer = run_query(client, model, user_input)
        except Exception as exc:  # pylint: disable=broad-except
            print(_c(f"Error: {exc}", RED))
            continue

        print()
        print(_c("Assistant:", BOLD + CYAN))
        print(answer)
        print()
        print(_c("-" * 52, DIM))
        print()


if __name__ == "__main__":
    main()
