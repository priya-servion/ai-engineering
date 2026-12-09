# Source-aware RAG - following the video step by step.
# Loads a PDF, chunks it, embeds the chunks into Chroma, retrieves the top 3
# for a question and asks the LLM to answer only from them. Prints the answer
# together with the chunks and page numbers that were used.
from dotenv import load_dotenv

load_dotenv()

# 1. Load the PDF
from langchain_community.document_loaders import PyPDFLoader

loader = PyPDFLoader("data/acme_employee_handbook.pdf")
documents = loader.load()

# 2. Split into chunks
from langchain_text_splitters import RecursiveCharacterTextSplitter

text_splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=100)
chunks = text_splitter.split_documents(documents)

# 3. Create embeddings
from langchain_huggingface import HuggingFaceEmbeddings

embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")

# 4. Store embeddings in Chroma
from langchain_chroma import Chroma

vector_store = Chroma.from_documents(
    documents=chunks,
    embedding=embeddings,
    collection_name="source_aware_rag",
)

# 5. Similarity search
query = "What is this document about?"
retrieved_docs = vector_store.similarity_search(query, k=3)

# 6. Build context + sources
context_text = ""
sources = []

for i, doc in enumerate(retrieved_docs):
    page = doc.metadata.get("page", "N/A")
    source = doc.metadata.get("source", "PDF")

    context_text += f"[Chunk {i + 1} | page {page}]\n{doc.page_content}\n\n"

    sources.append({
        "chunk": i + 1,
        "page": page,
        "source": source,
        "content": doc.page_content,
    })

# 7. Prompt LLM with context
from langchain_groq import ChatGroq
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser

llm = ChatGroq(model="llama-3.3-70b-versatile")

prompt = PromptTemplate(
    template="""Answer the question only using the context below.
Also provide the actual chunk used during the retrieval along with the page number
of the document where I can find that chunk.

Context:
{context}

Question:
{question}
""",
    input_variables=["context", "question"],
)

parser = StrOutputParser()

chain = prompt | llm | parser

answer = chain.invoke({"context": context_text, "question": query})

# 8. Print answer and sources
print("Question:", query)
print("\nAnswer:\n", answer)
print("\nSources:")
for src in sources:
    print(f"\nChunk {src['chunk']} | Page {src['page']} | {src['source']}")
    print(src["content"])
    print("-" * 80)
