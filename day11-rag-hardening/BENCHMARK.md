# Day 11 - Benchmark notes

## Setup

- **Knowledge base:** Acme employee handbook, 3 pages, 6 sections, each tagged with a category (hr / it / finance / general)
- **Questions:**
  - 19 in-scope golden questions from Day 10, each with key facts and expected pages
  - 5 out-of-scope questions, used for the no-answer threshold
- **Embeddings:** all-MiniLM-L6-v2, Chroma with cosine similarity, k = 3
- **Full numbers:** `results/chunking_comparison.md`

## Chunking strategies compared

The four strategies from the lecture. `chunking_demo.py` shows each one on a small example first.

| Strategy | How it splits | Strength | Problem (from the lecture) |
|---|---|---|---|
| Fixed-size | Every 300 characters, no overlap, ignores words | Simple, predictable sizes | Too strict. It cuts words and sentences, like "The man who did the crime was \| John", so the meaning is lost |
| Paragraph | On blank lines (one paragraph = one chunk, max 1000) | Keeps the meaning of a paragraph together | Paragraph sizes depend on the writer, so chunks are too small or too big. Here every section is one paragraph |
| Recursive | Paragraph → line → sentence → word, max 300, **overlap 50** | Keeps sentences whole, has a size limit, and the overlap repairs cuts | Can still separate related sentences |
| Semantic | Embeds each sentence and splits where the meaning changes | One topic per chunk (iPhone specs vs Apple revenue) | Chunk sizes vary, it's slower, and it needs an embedding model at indexing time |

All strategies run on the same section documents, so no chunk mixes two sections.
That keeps the `section` and `category` metadata correct for the filters.

As the lecture says, there is no "best" chunking strategy. It depends on the data and the use case,
and the way to decide is to measure it, which is what `benchmark.py` does with the Day 10 golden questions.

## Results

`python benchmark.py` creates the numbers in `results/chunking_comparison.md`:
- chunk statistics
- key facts cut in half
- precision, recall, hit rate and MRR, with and without the category filter
- relevance scores for in-scope vs out-of-scope questions, plus the suggested no-answer threshold

## What I expect to see

- **Fixed-size** (no overlap) cuts some key facts in half, for example "10:00 to 16:00" or "within 30 days". This should give it the lowest recall.
- **Paragraph** gives the fewest, biggest chunks, one per section. Recall should be high, but precision lower, because each chunk holds a whole policy.
- **Recursive** keeps sentences whole and the overlap repairs cuts, so it should be better than fixed-size on recall and MRR.
- **Semantic** depends on the sentence similarities. On such short sections it may behave close to paragraph chunking.
- **The category filter** should raise precision most for questions whose words appear in several sections, like "days" in leave, remote work and travel.
- **Out-of-scope questions** (parental leave, share price) should score clearly lower than the real questions, so one threshold can separate them.

RAG v1 uses recursive chunking by default. You can switch with `CHUNKING=fixed|paragraph|recursive|semantic`.

## No-answer and fallback behaviour

- **Threshold:** if no chunk's relevance score is at or above `RELEVANCE_THRESHOLD`, the LLM is not called. The user gets a clear "I couldn't find this in the handbook" message.
- **The LLM is the second check:** the prompt tells it to reply `NO_ANSWER` when the context doesn't answer the question.
- **Fallback chain:**
  1. search with the metadata filter
  2. search without the filter (in case the user picked the wrong category)
  3. BM25 keyword search (for exact terms like extension numbers)
  4. refuse
- **LLM failure:** if the call fails (no key, rate limit, outage), the API still answers with status `fallback` and the best passages, instead of returning a 500 error.
- **Sources:** every answer includes the file, page, section and relevance score, and the answer text cites `[page, section]`.

## Production recommendations

1. Tune the threshold on a larger golden set, and re-check it whenever the embedding model or chunking changes.
2. Log every `no_answer` question. They show which content is missing from the knowledge base.
3. Add a reranker (Day 10) after retrieval, and hybrid BM25 + vector search (Day 8) instead of BM25 only as a fallback.
4. Store the document version and date in the metadata, so outdated policies can be filtered out.
