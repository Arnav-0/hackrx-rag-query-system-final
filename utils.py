import fitz  # PyMuPDF
import cohere
import faiss
import numpy as np
import os
import asyncio
import aiohttp
from dotenv import load_dotenv

load_dotenv()
co = cohere.Client(os.getenv("COHERE_API_KEY"))

def load_pdf(path):
    doc = fitz.open(path)
    text = " ".join([page.get_text() for page in doc])
    return text

def chunk_text(text, chunk_size=300, overlap=50):
    words = text.split()
    chunks = []
    for i in range(0, len(words), chunk_size - overlap):
        chunk = " ".join(words[i:i + chunk_size])
        chunks.append(chunk)
    return chunks

async def cohere_embed_async_local(texts, api_key, input_type="search_document", timeout=60):
    """Local async embedding function to avoid circular imports"""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "texts": texts,
        "model": "embed-english-v3.0",
        "input_type": input_type
    }
    
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
        async with session.post(
            "https://api.cohere.ai/v1/embed",
            headers=headers,
            json=payload
        ) as response:
            response.raise_for_status()
            result = await response.json()
            return result["embeddings"]

async def embed_chunks(chunks, client=None):
    """Async version of embed_chunks using direct API calls"""
    if client is None:
        client = co
    
    # Get API key from client or environment
    api_key = client.api_key if hasattr(client, 'api_key') else os.getenv("COHERE_API_KEY")
    
    # Use local async function
    embeddings = await cohere_embed_async_local(chunks, api_key, input_type="search_document")
    return np.array(embeddings).astype("float32")

def embed_chunks_sync(chunks, client=None):
    """Synchronous version for backward compatibility"""
    if client is None:
        client = co
    embeddings = client.embed(
        texts=chunks, 
        model="embed-english-v3.0",
        input_type="search_document"
    ).embeddings
    return np.array(embeddings).astype("float32")

def build_faiss_index(embeddings):
    dim = embeddings.shape[1]
    index = faiss.IndexFlatL2(dim)
    index.add(embeddings)
    return index
