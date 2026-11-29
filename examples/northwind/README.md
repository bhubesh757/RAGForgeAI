# Northwind enterprise assistant (multi-agent RAG demo)

Synthetic data for a fictional company, used to exercise RAGForge end to end with a real LLM.

1. Generate the corpus (macOS; uses `cupsfilter` for PDF and `textutil` for DOCX):
   `python3 make_corpus.py && python3 make_manual.py` → `corpus/` with 9 files
   (handbook PDF, 18-page product manual PDF, Q3 report PDF, security + travel DOCX,
   120-row product CSV, runbooks + 30 postmortems Markdown, support FAQ TXT).
2. Create three Gemini-embedding knowledge bases and upload:
   - People & Policies: handbook PDF, security DOCX, travel DOCX
   - Products: catalog CSV, product manual PDF, support FAQ TXT
   - Engineering & Finance: runbooks MD, postmortems MD, Q3 report PDF
3. Replace the `<..._KB_ID>` placeholders in `northwind-enterprise-assistant.ragforge-flow.json`
   (the generalist uses all KBs; drop `<RAGFORGE_DOCS_KB_ID>` if you don't have one), then
   *Flows → New flow → Import*, save, create a version and deploy.

Flow: Question → Gemini LLM Router → HR / Product / Engineering-Finance / Generalist agents
(KB search + calculator) → Merge → Answer, plus an executive-summary agent → Summary.

Checkable facts: Condor 7 Max − Falcon 8 Pro = USD 79,380 (only the IP67 Condor flies in rain);
7 years of service → 30 PTO days; stipend USD 85 × 12 = 1,020; Q3 revenue USD 48.6M at 58.4%
gross margin; Falcon + Kestrel = USD 29.1M.
