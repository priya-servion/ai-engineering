"""Chunking strategies from the lecture, on small examples.

1. fixed-size  - CharacterTextSplitter, no separator, cuts every 100 characters
2. paragraph   - CharacterTextSplitter, separator "\n\n" (blank line between paragraphs)
3. recursive   - RecursiveCharacterTextSplitter, tries paragraph -> line -> space, with overlap
4. code        - recursive with our own separators (def / if / else) for Python code
5. semantic    - SemanticChunker, splits where the meaning changes (Apple iPhone vs revenue)

    uv add langchain-text-splitters      (or pip install -r requirements.txt)
    python chunking_demo.py
"""
from langchain_text_splitters import CharacterTextSplitter, RecursiveCharacterTextSplitter

text = """The detective entered the room where the silence felt heavy. The curtains were closed and the windows were locked from the inside. On the table lay a blood-stained letter that nobody had opened.

He read the letter slowly. It described the night of the murder, the missing key and the footsteps on the stairs. The man who did the crime was John.

The next morning the police arrested John at the railway station. He did not say a word."""


def show(title, chunks):
    print(f"\n===== {title} ({len(chunks)} chunks) =====")
    for i, chunk in enumerate(chunks, start=1):
        print(f"Chunk {i} ({len(chunk)} chars): {chunk!r}")


# 1. Fixed size - no separator, just cuts at 100 characters (even in the middle of a word)
fixed = CharacterTextSplitter(separator="", chunk_size=100, chunk_overlap=0)
show("Fixed size", fixed.split_text(text))

# 2. Paragraph - split on blank lines. A paragraph bigger than chunk_size is NOT cut,
#    LangChain keeps it whole and prints a "Created a chunk of size ..." warning
paragraph = CharacterTextSplitter(separator="\n\n", chunk_size=100, chunk_overlap=0)
show("Paragraph", paragraph.split_text(text))

# 3. Recursive - knows the normal separators already, just give size and overlap
recursive = RecursiveCharacterTextSplitter(chunk_size=100, chunk_overlap=20)
show("Recursive (overlap 20)", recursive.split_text(text))

# Does "The man who did the crime was John." survive in one chunk?
sentence = "The man who did the crime was John."
for name, splitter in [("fixed", fixed), ("paragraph", paragraph), ("recursive", recursive)]:
    kept = any(sentence in c for c in splitter.split_text(text))
    print(f"\n{name:10} keeps the key sentence in one chunk: {kept}")


# 4. Code - the splitter doesn't know Python, so we give the separators ourselves
code = '''def sum_and_check(a, b):
    c = a + b
    if c % 2 == 0:
        return "even"
    else:
        return "odd"

def multiply(a, b):
    result = a * b
    return result
'''
code_splitter = RecursiveCharacterTextSplitter(
    separators=["\ndef ", "\n    if ", "\n    else", "\n", " "],
    chunk_size=60,
    chunk_overlap=0,
)
show("Code (custom separators)", code_splitter.split_text(code))


# 5. Semantic - needs an embedding model, splits where the topic changes
report = ("We launched iPhone 18 today. It has a 200 MP camera and a brighter display. "
          "The battery lasts two full days. "
          "Apple's revenue went up by 18% this quarter. Profit grew in every region. "
          "Services revenue reached a new record.")
try:
    from langchain_experimental.text_splitter import SemanticChunker
    from langchain_huggingface import HuggingFaceEmbeddings

    embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
    semantic = SemanticChunker(embeddings, breakpoint_threshold_type="percentile", breakpoint_threshold_amount=50)
    show("Semantic", semantic.split_text(report))
except ImportError:
    print("\nSemantic chunking skipped - install langchain-experimental and langchain-huggingface")
