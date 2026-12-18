# RAG Delivery Guide

## Scoping a RAG project
Start by collecting 20-30 real questions from the users and the documents that answer them.
Agree what "good" looks like before building: which questions must be answered, which must be refused,
and how fast an answer has to come back.

## Document ingestion
Extract text page by page and keep the file name and page number with every chunk.
Scanned PDFs need OCR first. Remove headers, footers and repeated boilerplate before chunking.
Re-ingest only the documents that changed, using a hash of the file content.

## Chunking and embeddings
Start with recursive chunking around 500 characters with 100 overlap and measure before tuning.
Use the same embedding model for documents and queries. Changing the model means re-embedding everything.
Store section titles and categories as metadata so retrieval can be filtered.

## Retrieval and answers
Retrieve 3-5 chunks and show the source document and page next to the answer.
Use a relevance threshold so weak matches lead to "I could not find this in the documents" instead of a guess.
Add a keyword (BM25) fallback for exact terms like product codes and policy numbers.

## Evaluation
Keep a golden dataset of questions with expected answers and source pages.
Track retrieval hit rate and MRR, and faithfulness and answer relevancy for the generated answers.
Run the evaluation after every change to chunking, embeddings or prompts.
