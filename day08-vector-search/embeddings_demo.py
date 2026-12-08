"""Part 1 - what an embedding is.

Turns sentences into vectors with Sentence Transformers and compares them
with cosine similarity. Shows the "Apple" example: same word, different
meaning, so the vectors land near different neighbours.
"""
from sentence_transformers import SentenceTransformer, util

model = SentenceTransformer("all-MiniLM-L6-v2")

sentences = [
    "I ate an apple for breakfast",            # apple the fruit
    "Apple released a new iPhone this year",   # Apple the company
    "Bananas and oranges are healthy fruits",
    "Samsung and Google make smartphones",
]

embeddings = model.encode(sentences)

print("Number of sentences:", len(sentences))
print("Embedding shape:", embeddings.shape)  # (4, 384) -> 384 numbers per sentence
print("First 8 values of sentence 1:", embeddings[0][:8].round(4))
print()

scores = util.cos_sim(embeddings, embeddings)

print("Cosine similarity matrix")
for i, s in enumerate(sentences):
    row = "  ".join(f"{scores[i][j]:.2f}" for j in range(len(sentences)))
    print(f"  [{i}] {row}   {s}")
print()

print("Apple (fruit)   vs fruits sentence :", round(float(scores[0][2]), 3))
print("Apple (fruit)   vs phones sentence :", round(float(scores[0][3]), 3))
print("Apple (company) vs fruits sentence :", round(float(scores[1][2]), 3))
print("Apple (company) vs phones sentence :", round(float(scores[1][3]), 3))
