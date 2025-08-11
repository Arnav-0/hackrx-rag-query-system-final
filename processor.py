from utils import load_pdf, chunk_text, embed_chunks, build_faiss_index
import cohere
import os
from dotenv import load_dotenv
import numpy as np

load_dotenv()
co = cohere.Client(os.getenv("COHERE_API_KEY"))

# === Load + Chunk Document ===
doc_path = "sample.pdf"
text = load_pdf(doc_path)
chunks = chunk_text(text)

# === Embedding + Vector DB ===
embeddings = embed_chunks(chunks)
index = build_faiss_index(embeddings)

# === Get Query from User ===
query = input("Ask a question from the document: ")

# === Embed Query + Retrieve Chunks ===
query_embed = co.embed(texts=[query], model="embed-english-v3.0").embeddings[0]
query_embed = np.array(query_embed).astype("float32")

k = 3
D, I = index.search(query_embed.reshape(1, -1), k)
retrieved_chunks = [chunks[i] for i in I[0]]

# === Build Prompt ===
context = "\n\n".join(retrieved_chunks)
final_prompt = f"""Answer the question based on the below context:\n\n{context}\n\nQuestion: {query}\nAnswer:"""

# === Call LLM (Command R+) ===
response = co.generate(
    model="command-r-plus",
    prompt=final_prompt,
    max_tokens=300,
    temperature=0.3
)

print("\n🔍 Answer:")
print(response.generations[0].text.strip())
