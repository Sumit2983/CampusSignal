# 📡 CampusSignal — College Opportunity Intelligence

**CampusSignal** is a metadata-filtered RAG system that parses college placement notices, internship announcements, scholarship circulars, and university policies (PDFs and plain-text WhatsApp/email notices) to answer student eligibility and deadline questions with verified citations.

> **Why not vanilla RAG?** Pure semantic search retrieves expired drives, wrong-semester roles, and ineligible CGPA notices because they share the same keywords. CampusSignal extracts strict eligibility schemas at ingestion time and enforces **Qdrant payload filtering before vector retrieval**—raising Precision@5 from **14.7% → 100.0%** and Exact-Set Match from **0.0% → 100.0%** on a 15-query benchmark.

🔗 **Live Demo:** https://campusSignal.streamlit.app  
⚙️ **Live API Docs (FastAPI):** https://campussignal-api.onrender.com/docs


![CampusSignal UI](assets/demo.png)

---

## Architecture

```mermaid
flowchart LR
    subgraph Ingestion ["Phase 1: Ingestion Pipeline"]
        A[PDF / TXT Notices] --> B[pdfplumber + PyMuPDF<br/>SHA-256 Deduplication]
        B --> C[Groq Structured Outputs<br/>Strict JSON Schema]
        C --> D[Context-Header Chunker<br/>+ FastEmbed BGE-Small]
        D --> E[(Qdrant Vector DB<br/>Indexed Payloads)]
    end

    subgraph Query ["Phase 2 & 3: Filtered Retrieval + API"]
        F[Student Query + Profile] --> G[Groq Query Parser<br/>+ Branch Normalizer]
        G --> H[Qdrant Payload Filter<br/>Sem · Branch · CGPA · Deadline]
        H --> E
        E --> I[Grounded Groq Generator<br/>Inline Citations + Refusal]
        I --> J[FastAPI + Streamlit UI]
    end


   