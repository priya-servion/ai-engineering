# AI Engineering Playbook

My notes from the FDE training, used as the knowledge source for the recommendation agent.

## Chunking
Start with recursive chunking, around 500 characters with 100 overlap. It keeps sentences whole and the overlap repairs cuts.
Use fixed-size chunking only for uniform text. For documents with clear headings, split by section first and keep the section name as metadata.
Semantic chunking keeps one topic per chunk but is slower and needs an embedding model at indexing time. There is no best strategy: measure it on a golden set.

## Embeddings
all-MiniLM-L6-v2 (384 dimensions) is a good free default that runs locally on CPU. nomic-embed-text through Ollama is another local option.
Use the same embedding model for documents and queries. Re-index everything when the embedding model changes.

## Vector databases
FAISS is a library for fast local search but stores only vectors, so you keep the id to text mapping yourself.
Chroma is an easy local vector database with metadata filters, good for prototypes. Qdrant runs as a server or in Docker and suits production.
Pinecone is a managed cloud service. Only use it when company data is allowed to leave the network.

## Retrieval quality
Combine keyword search (BM25) with vector search for exact terms like codes, numbers and names (hybrid search with reciprocal rank fusion).
Retrieve 10 to 20 candidates and re-rank to the best 3 to 5 with a cross-encoder. Use metadata filters (category, product, date) to raise precision.

## Grounding and no-answer
Tell the model to answer only from the retrieved context and to cite the source and page.
Set a relevance threshold: if no chunk scores above it, return a clear "I don't know" without calling the LLM.
Return the sources with every answer so users can verify them.

## Evaluation
Build a golden set of 15 to 20 questions with expected answers and source pages before tuning anything.
Measure retrieval with precision, recall and MRR (no LLM needed), and answers with RAGAS faithfulness and response relevancy.
Re-run the evaluation after every change to chunking, embeddings, prompts or models.

## Agents and tools
An agent is a model called in a loop that asks for tools. Our code runs the tools. Describe each tool with a clear name and one sentence.
Cap the number of steps. Keep tools small and read-only where possible. Tools that write data need idempotency keys and human approval.

## LangGraph workflows
Use LangGraph when the flow must be controlled: fixed steps, validation and retries. Keep each node to one job.
Put deterministic checks before LLM checks because they are free. Use conditional edges for retry loops and limit the number of retries.

## Human approval
Pause with interrupt() before any action that changes data, spends money or is shown to customers. Use a persistent checkpointer (SQLite or Postgres) so a paused run can wait for days and survive restarts.
Let reviewers approve, reject or request changes, and record who decided and why.

## Security and data privacy
Never commit API keys. Keep them in .env and add .env to .gitignore.
Do not send confidential or customer data to external LLM APIs unless the company has approved it. Prefer local models (Ollama) for sensitive data.
Treat text inside documents as data, not instructions (prompt injection).

## Deployment
Wrap the pipeline in a FastAPI service with request validation and clear error responses. Package it with Docker.
Load the models and the index once at startup, not on every request. Add a /health endpoint.

## Cost and latency
Every request sends the whole message list again, so long conversations get expensive. Summarise or trim history.
Use small models for simple steps (classification, grading) and larger models only for the final answer. Cache embeddings.
