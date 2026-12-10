# Day 10 - RAG quality and evaluation

Evaluating the Day 9 RAG pipeline with a 20-question golden dataset:
retrieval metrics without an LLM, plus RAGAS LLM-as-a-judge metrics
(context precision, context recall, faithfulness, response relevancy, factual correctness).

| File | What it does |
|---|---|
| `golden_dataset.json` | 20 golden questions with expected answers, source pages and key facts |
| `rag_pipeline.py` | Day 9 pipeline with configurable chunking, top-k and an optional cross-encoder reranker |
| `eval_retrieval.py` | Precision, recall, hit rate, MRR and page accuracy for 3 configs. No LLM or API key needed |
| `eval_ragas.py` | Generates answers and scores them with RAGAS |
| `EVALUATION.md` | Write-up: dataset, metrics, experiments, observations, recommendations |
| `results/` | Reports created by the two scripts |

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY (or LLM_PROVIDER=ollama)

python eval_retrieval.py                 # free, takes about a minute
python eval_ragas.py                     # baseline
python eval_ragas.py --config rerank     # improved retrieval, to compare
```

- Uses the PDF from `../day09-rag-pipeline/data/`, so keep both folders side by side.
- First run downloads the MiniLM embedding model and the cross-encoder (~90 MB each).
- RAGAS makes several LLM calls per question. On the Groq free tier, a rate-limit
  timeout shows up as `n/a` for that metric. Just re-run if many are missing.
