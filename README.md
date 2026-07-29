# 🤖 LLM-Powered File System Assistant

A Python project that integrates **OpenAI function calling** with a file system tool suite to answer natural-language queries about files — especially resume documents.

---

## 📁 Project Structure

```
LLM-Powered-File-System-Assistant/
├── fs_tools.py              # Core file system tools (Part A)
├── llm_file_assistant.py    # LLM integration with function calling (Part B)
├── requirements.txt         # Python dependencies
├── .env.example             # Environment variable template
├── README.md                # This file
└── resumes/                 # Sample resume data
    ├── resume_john_doe.txt
    ├── resume_jane_smith.txt
    ├── resume_alice_johnson.txt
    ├── resume_bob_williams.txt
    ├── resume_carol_davis.txt
    ├── resume_david_lee.txt
    └── resume_eve_martin.txt
```

---

## ⚙️ Setup

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd LLM-Powered-File-System-Assistant
```

### 2. Create and activate a virtual environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure your OpenRouter API key

Copy the example env file and fill in your key:

```bash
cp .env.example .env
```

Edit `.env`:

```
OPENROUTER_API_KEY=sk-or-v1-your-key-here
OPENROUTER_MODEL=nvidia/nemotron-3-super-120b-a12b:free
```

> **Get a free API key**: https://openrouter.ai/keys (Sign in with Google, no credit card required)

---

## 🚀 Usage

### Run the interactive assistant

```bash
python llm_file_assistant.py
```

You'll see a prompt where you can type natural-language queries:

```
You: Read all resumes in the resumes folder
You: Find resumes mentioning Python experience
You: Create a summary file for resume_john_doe.txt
You: List all files in the resumes directory
You: Which candidates have Kubernetes experience?
You: exit
```

### Run the fs_tools self-test

```bash
python fs_tools.py
```

---

## 🔧 Part A — Core File System Tools (`fs_tools.py`)

Four tools are available, each returning a structured `dict`:

### `read_file(filepath)`

Reads a `.txt`, `.pdf`, or `.docx` file and returns its text content.

```python
from fs_tools import read_file

result = read_file("resumes/resume_john_doe.txt")
print(result["content"])       # full text
print(result["metadata"])      # filename, size, modified date
```

**Returns:**
```json
{
  "success": true,
  "content": "John Doe\nEmail: ...",
  "metadata": {
    "filename": "resume_john_doe.txt",
    "extension": ".txt",
    "size_bytes": 2048,
    "modified": "2026-07-24T10:00:00"
  }
}
```

---

### `list_files(directory, extension=None)`

Lists files in a directory, with optional extension filter.

```python
from fs_tools import list_files

files = list_files("resumes", extension=".txt")
for f in files:
    print(f["name"], f["size_bytes"])
```

**Returns:** A list of file metadata dicts.

---

### `write_file(filepath, content)`

Writes text to a file, creating directories automatically.

```python
from fs_tools import write_file

result = write_file("output/summary.txt", "This is the summary...")
print(result["message"])
```

**Returns:**
```json
{
  "success": true,
  "filepath": "C:/absolute/path/output/summary.txt",
  "bytes_written": 512,
  "message": "Successfully wrote 512 bytes to '...'"
}
```

---

### `search_in_file(filepath, keyword)`

Searches for a keyword (case-insensitive) and returns matching lines with context.

```python
from fs_tools import search_in_file

result = search_in_file("resumes/resume_john_doe.txt", "Python")
print(f"Found {result['match_count']} match(es)")
for match in result["matches"]:
    print(f"Line {match['line_number']}: {match['line']}")
```

**Returns:**
```json
{
  "success": true,
  "keyword": "Python",
  "match_count": 3,
  "matches": [
    {
      "line_number": 12,
      "line": "Programming Languages : Python, Go, JavaScript, SQL",
      "context": "TECHNICAL SKILLS\n...\nProgramming Languages : Python, Go..."
    }
  ]
}
```

---

## 🧠 Part B — LLM Integration (`llm_file_assistant.py`)

Uses **OpenAI GPT-4o** with the `tools` parameter to enable function calling:

1. **User query** → sent to GPT-4o with all 4 tool schemas
2. **LLM decides** which tool(s) to call and with what arguments
3. **Tool executes** and result is returned to the LLM
4. **Agentic loop** continues until the LLM produces a final natural-language answer

### Architecture

```
User Query
    │
    ▼
┌──────────────────────────────┐
│  GPT-4o (function calling)   │
│  Tools: read_file,           │
│         list_files,          │
│         write_file,          │
│         search_in_file       │
└──────────────────────────────┘
    │ tool_call
    ▼
┌──────────────┐
│  fs_tools.py │  ← actual Python execution
└──────────────┘
    │ result
    ▼
┌──────────────────────────────┐
│  GPT-4o (synthesizes answer) │
└──────────────────────────────┘
    │
    ▼
Final Answer → User
```

---

## 💡 Example Queries & Outputs

| Query | Tools Called |
|-------|-------------|
| "List all resumes" | `list_files` |
| "Read John Doe's resume" | `read_file` |
| "Find resumes mentioning Python" | `list_files` → `search_in_file` × N |
| "Create a summary file for John Doe" | `read_file` → `write_file` |
| "Who has Kubernetes experience?" | `list_files` → `search_in_file` × N |

---

## 📦 Dependencies

| Package | Purpose |
|---------|---------|
| `openai` | OpenAI API client (function calling) |
| `pypdf` | Read PDF files |
| `python-docx` | Read DOCX files |
| `python-dotenv` | Load `.env` configuration |

---

## 👤 Sample Resumes

| File | Candidate | Speciality |
|------|-----------|-----------|
| `resume_john_doe.txt` | John Doe | Python, Backend, AWS |
| `resume_jane_smith.txt` | Jane Smith | ML/NLP, PyTorch, TensorFlow |
| `resume_alice_johnson.txt` | Alice Johnson | Full-Stack, React, Node.js |
| `resume_bob_williams.txt` | Bob Williams | DevOps, Kubernetes, Terraform |
| `resume_carol_davis.txt` | Carol Davis | Data Engineering, Spark, dbt |
| `resume_david_lee.txt` | David Lee | Java, Microservices, Kafka |
| `resume_eve_martin.txt` | Eve Martin | Cybersecurity, Python, AWS |

---

## 🔒 Notes

- Never commit your `.env` file — it's in `.gitignore` by default
- The assistant limits tool iterations to 20 per query to prevent runaway loops
- Very large file contents are truncated at 12,000 characters before being sent to the LLM
