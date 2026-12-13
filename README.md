# 🎓 Student Project Proposal Evaluator

An agentic AI system that evaluates student project proposals against departmental policies, technical requirements, laboratory resources, and budget constraints. It combines multi-agent collaboration, Retrieval-Augmented Generation (RAG), Agent-to-Agent (A2A) communication, and human-in-the-loop approval to support transparent, evidence-based academic decisions.

## Key Features

- **PDF proposal evaluation:** Upload a student proposal or select a bundled sample.
- **Multi-agent assessment:** Dedicated agents analyze proposal completeness, technical feasibility, budget, and overall suitability.
- **Evidence-grounded RAG:** Retrieves relevant departmental guidelines from ChromaDB using Ollama embeddings.
- **A2A communication:** The technical reviewer runs as an independent service and exchanges structured requests and responses with the evaluation workflow.
- **Conflict resolution and citation validation:** Identifies conflicting assessments and checks supporting evidence before mentor review.
- **Human-in-the-loop:** Mentors can approve, reject, or request revisions rather than relying entirely on AI decisions.
- **Persistent workflow state:** SQLite checkpoints support resuming evaluations and handling revisions.
- **Interactive dashboard:** View evaluation history, individual agent assessments, retrieved evidence, conflicts, mentor decisions, and downloadable reports.

## System Architecture

```mermaid
flowchart TD
    A[Student proposal PDF] --> B[Prepare proposal and retrieve evidence]
    K[Department policy PDFs] --> E[Ollama embeddings]
    E --> V[(ChromaDB)]
    V --> B
    B --> C[Proposal Analyst]
    C --> D[Technical Reviewer via A2A]
    D --> F[Budget Reviewer]
    F --> G[Evaluation Coordinator]
    G --> H[Validation and conflict detection]
    H -->|Issues detected| I[Escalation]
    H -->|Standard route| J[Standard review]
    I --> M[Mentor approval]
    J --> M
    M -->|Revision required| B
    M -->|Finish| N[Final evaluation]
    M -. Checkpoints .-> S[(SQLite)]
```

LangGraph orchestrates the workflow and its conditional transitions. CrewAI provides agent reasoning, while the A2A specialist service runs separately from the main application.

## Agent Responsibilities

| Agent | Responsibility |
| --- | --- |
| Proposal Analyst | Examines the proposal's objectives, scope, and completeness. |
| Technical Reviewer | Assesses technical feasibility, hardware, software, laboratory resources, and data permissions. |
| Budget Reviewer | Reviews financial requirements and budget constraints. |
| Evaluation Coordinator | Consolidates specialist findings into an overall assessment. |
| Human Mentor | Reviews the findings and makes the final approval, rejection, or revision decision. |

## Technology Stack

| Component | Technology |
| --- | --- |
| Programming language | Python |
| User interface | Streamlit |
| Multi-agent framework | CrewAI |
| Workflow orchestration | LangGraph |
| Agent communication | A2A SDK, Uvicorn |
| Vector database | ChromaDB |
| Embeddings | Ollama, nomic-embed-text |
| LLM providers | Groq, Gemini, Ollama |
| PDF processing | PyPDF |
| State persistence | SQLite |
| Structured validation | Pydantic |
| Testing | pytest |

## Project Structure

```text
Student-Project-Proposal-Evaluator/
├── agents/                  # AI agents, evaluation and validation
├── workflows/               # LangGraph, conflict resolution and approval
├── rag/                     # PDF ingestion, embeddings and retrieval
├── specialist_service/      # A2A technical reviewer client and server
├── documents/               # Departmental policy and resource PDFs
├── sample_proposals/         # Example proposals for demonstration
├── evidence/                # Recorded A2A exchange example
├── diagrams/                # Workflow diagram
├── tests/                   # Conflict and human-review tests
├── .streamlit/              # Streamlit configuration
├── app.py                   # Streamlit entry point
├── config.py                # Application configuration
├── requirements.txt         # Python dependencies
├── .env.example             # Environment configuration template
└── README.md
```

## Installation and Setup

### 1. Clone the repository

```powershell
git clone https://github.com/Santhosh-M-08/Student-Project-Proposal-Evaluator.git
cd Student-Project-Proposal-Evaluator
```

### 2. Create a virtual environment

Install Python (3.11 recommended) and Ollama before proceeding. The following commands are for Windows PowerShell.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On macOS or Linux, use `python3 -m venv .venv` and `source .venv/bin/activate` instead.

### 3. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Open `.env` and configure the LLM provider. The example configuration uses Groq:

```dotenv
LLM_MODEL=groq/openai/gpt-oss-20b
GROQ_API_KEY=your_groq_api_key
OLLAMA_BASE_URL=http://localhost:11434
EMBEDDING_MODEL=nomic-embed-text
A2A_SERVER_URL=http://127.0.0.1:8001
```

For local inference, set `LLM_MODEL=ollama/<installed-model-tag>` and pull the corresponding model in Ollama. Gemini is also supported using a compatible `gemini/...` model identifier and `GOOGLE_API_KEY`. Never commit your actual API keys.

### 4. Prepare the RAG knowledge base

Ensure Ollama is running. If it is not, start it with `ollama serve` in a separate terminal.

```powershell
ollama pull nomic-embed-text
python -m rag.ingest
```

This loads the policy PDFs, splits them into chunks, generates embeddings, and stores them in ChromaDB. Run ingestion again when the knowledge base changes.

Optionally test the configured LLM connection:

```powershell
python -m agents.llm
```

### 5. Start the A2A specialist service

In an activated terminal at the repository root:

```powershell
python -m specialist_service.server
```

Keep this terminal running. The default service URL is http://127.0.0.1:8001.

### 6. Launch the Streamlit application

Open another terminal at the repository root, activate the virtual environment, and run:

```powershell
python -m streamlit run app.py
```

Open the local URL displayed in the terminal (typically http://localhost:8501).

## How RAG Works

1. Departmental PDFs are loaded and split into overlapping text chunks.
2. Ollama converts chunks into vector embeddings.
3. ChromaDB stores embeddings and source metadata.
4. Relevant policy passages are retrieved during proposal evaluation.
5. Agents use the retrieved passages to support their assessments.
6. Validation checks evidence citations before the mentor makes a decision.

The knowledge base includes department guidelines, evaluation rubrics, budget constraints, laboratory resources, and technology guidelines. These bundled documents should be checked or replaced with authoritative institutional policies before real-world deployment.

## Demonstration

Use the included proposals to demonstrate different evaluation scenarios:

| Sample | Scenario |
| --- | --- |
| `valid_proposal.pdf` | Evaluate a comparatively complete proposal. |
| `incomplete_proposal.pdf` | Demonstrate missing-information detection and revision requests. |
| `over_budget_proposal.pdf` | Demonstrate budget-related concerns and escalation. |

1. Submit a sample proposal through the Streamlit interface.
2. Review the overall assessment and individual agent findings.
3. Inspect retrieved policy evidence and validation results.
4. Record a mentor decision or request a revised proposal.
5. Review the saved evaluation history and export the report.

Final outcomes depend on the proposal, retrieved evidence, model responses, and mentor decision.

## Testing

Run the included tests from the repository root:

```powershell
python -m pytest -q
```

The test suite includes conflict-resolution and human-review scenarios. The `evidence/a2a_exchange.json` file provides an example of the A2A exchange, and `diagrams/workflow.mmd` contains the workflow diagram.

## Docker Deployment

See [DOCKER.md](DOCKER.md) for the Docker Compose setup, service URLs, and persistent storage.

## Limitations and Future Scope

- AI assessments depend on model quality, retrieval accuracy, and the completeness of the supplied policies.
- PDF processing relies on extractable text; scanned documents may require OCR preprocessing.
- The deployment is intended for local use; institution-wide authentication is a future enhancement.
- AI recommendations support rather than replace academic judgment.

## Author

**Santhosh Reddy M**

GitHub: [Santhosh-M-08](https://github.com/Santhosh-M-08)

---

Developed as an academic Agentic AI project demonstrating multi-agent systems, RAG, A2A communication, conditional workflows, and human oversight.