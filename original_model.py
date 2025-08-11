from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List
from utils import load_pdf, chunk_text, build_faiss_index
import cohere
import numpy as np
import requests
import fitz  # PyMuPDF
from pathlib import Path
import os
import uuid
from dotenv import load_dotenv
import logging
from docx import Document
import json
from datetime import datetime
import asyncio
import gc  # For garbage collection
from concurrent.futures import ThreadPoolExecutor
import aiohttp
import time
import faiss
import hashlib

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

# Configuration for large-scale processing
MAX_CACHE_SIZE = 50  # Maximum number of cached results
MAX_CONCURRENT_QUESTIONS = 10  # Maximum concurrent questions to process
CHUNK_BATCH_SIZE = 35  # Process embeddings in batches of 20 chunks
REQUEST_TIMEOUT = 300  # 5 minutes timeout for individual requests
EMBEDDING_TIMEOUT = 60  # 1 minute timeout for embedding requests

# Global executor with controlled worker count for large-scale processing
executor = ThreadPoolExecutor(max_workers=8)

# Cache for storing document processing results
document_cache = {}
embedding_cache = {}

# Multiple API keys for fallback
def validate_api_key(api_key):
    """Validate API key format and structure"""
    if not api_key:
        return False
    
    # Basic validation for Cohere API key format
    if not isinstance(api_key, str) or len(api_key) < 10:
        return False
    
    # Cohere API keys typically start with specific patterns
    # This is a basic check - adjust based on actual Cohere key format
    return True

API_KEYS = [
    os.getenv("COHERE_API_KEY"),
    # Add more API keys as needed for high-volume processing
    os.getenv("COHERE_API_KEY_2"),
    os.getenv("COHERE_API_KEY_3"),
    os.getenv("COHERE_API_KEY_4"),
    os.getenv("COHERE_API_KEY_5"),
    os.getenv("COHERE_API_KEY_6"),
    os.getenv("COHERE_API_KEY_7"),
    os.getenv("COHERE_API_KEY_8"),
    os.getenv("COHERE_API_KEY_9"),
    os.getenv("COHERE_API_KEY_10"),
    os.getenv("COHERE_API_KEY_11"),
    os.getenv("COHERE_API_KEY_12"),
    os.getenv("COHERE_API_KEY_13"),
    os.getenv("COHERE_API_KEY_14"),
    os.getenv("COHERE_API_KEY_15"),
    os.getenv("COHERE_API_KEY_16"),
    os.getenv("COHERE_API_KEY_17"),
    os.getenv("COHERE_API_KEY_18"),
    os.getenv("COHERE_API_KEY_19"),
    os.getenv("COHERE_API_KEY_20"),
    os.getenv("COHERE_API_KEY_21"),
    os.getenv("COHERE_API_KEY_22"),
    os.getenv("COHERE_API_KEY_23"),
    os.getenv("COHERE_API_KEY_24"),
    os.getenv("COHERE_API_KEY_25"),
    os.getenv("COHERE_API_KEY_26"),
    os.getenv("COHERE_API_KEY_27"),
    os.getenv("COHERE_API_KEY_28"),
    os.getenv("COHERE_API_KEY_29"),
    os.getenv("COHERE_API_KEY_30"),
    os.getenv("COHERE_API_KEY_31"),
    # os.getenv("COHERE_API_KEY_32"),
    # os.getenv("COHERE_API_KEY_33"),
    # os.getenv("COHERE_API_KEY_34"),
    # os.getenv("COHERE_API_KEY_35"),
    # os.getenv("COHERE_API_KEY_36"),
    # os.getenv("COHERE_API_KEY_37"),
    # os.getenv("COHERE_API_KEY_38"),
    # os.getenv("COHERE_API_KEY_39"),
    # os.getenv("COHERE_API_KEY_40"),
    # os.getenv("COHERE_API_KEY_41"),
    # os.getenv("COHERE_API_KEY_42"),
]

# Remove None values and validate keys
API_KEYS = [key for key in API_KEYS if key is not None and validate_api_key(key)]

if not API_KEYS:
    raise ValueError("At least one valid COHERE_API_KEY must be provided")

def initialize_api_keys():
    """Initialize and log API key status"""
    logger.info(f"🔑 Initialized with {len(API_KEYS)} valid API keys")
    for i, key in enumerate(API_KEYS):
        masked_key = f"{key[:8]}...{key[-4:]}" if len(key) > 12 else "***masked***"
        logger.info(f"🔑 API Key #{i+1}: {masked_key}")

# Initialize API keys
initialize_api_keys()

# Current API key index for rotation
current_key_index = 0
current_client = cohere.Client(API_KEYS[current_key_index])

# Track failed keys in current cycle to reset after full cycle
failed_keys_in_cycle = set()

def reset_key_cycle():
    """Reset to first key after all keys have been tried (quotas may have reset)"""
    global current_key_index, failed_keys_in_cycle
    current_key_index = 0
    failed_keys_in_cycle.clear()
    logger.info("🔄 Resetting to API key #1 - new cycle started (quotas may have reset)")

def cleanup_memory():
    """Force garbage collection to manage memory for large documents"""
    gc.collect()
    logger.info("🧹 Memory cleanup performed")

def monitor_memory_usage():
    """Log current memory usage (basic monitoring)"""
    try:
        import psutil
        memory_percent = psutil.virtual_memory().percent
        logger.info(f"📊 Memory usage: {memory_percent:.1f}%")
        
        if memory_percent > 80:  # Warning threshold
            logger.warning(f"⚠️ High memory usage detected: {memory_percent:.1f}%")
            cleanup_memory()
        
        return memory_percent
    except ImportError:
        logger.info("📊 psutil not available for memory monitoring")
        return 0

def switch_to_next_api_key():
    """Switch to the next available API key with cycle reset logic"""
    global current_key_index, current_client, failed_keys_in_cycle
    
    # Mark current key as failed in this cycle
    failed_keys_in_cycle.add(current_key_index)
    
    # If all keys have been tried in this cycle, reset to beginning
    if len(failed_keys_in_cycle) >= len(API_KEYS):
        reset_key_cycle()
    else:
        # Move to next key
        current_key_index = (current_key_index + 1) % len(API_KEYS)
    
    # Update client with new key
    current_client = cohere.Client(API_KEYS[current_key_index])
    logger.info(f"🔄 Switched to API key #{current_key_index + 1}")

def get_cache_key(url, questions):
    """Generate cache key for document + questions combination"""
    key_string = f"{url}_{'-'.join(questions)}"
    return hashlib.md5(key_string.encode()).hexdigest()

def manage_cache_size():
    """Manage cache size to prevent memory overflow"""
    if len(document_cache) > MAX_CACHE_SIZE:
        # Remove oldest entries (simple FIFO)
        keys_to_remove = list(document_cache.keys())[:-MAX_CACHE_SIZE//2]
        for key in keys_to_remove:
            del document_cache[key]
        logger.info(f"🧹 Cache cleaned: removed {len(keys_to_remove)} entries")

async def cohere_embed_async(texts, input_type="search_document", max_retries=None):
    """Make async embedding request to Cohere API with improved key rotation"""
    if max_retries is None:
        max_retries = len(API_KEYS) * 2  # Allow full cycle plus one more attempt
    
    initial_key_index = current_key_index
    attempts_in_current_cycle = 0
    
    for attempt in range(max_retries):
        try:
            api_key = API_KEYS[current_key_index]
            
            # Validate API key before using
            if not validate_api_key(api_key):
                logger.warning(f"⚠️ Invalid API key format at index {current_key_index}")
                switch_to_next_api_key()
                continue
            
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "X-Client-Name": "hackrx-pdf-processor"
            }
            
            payload = {
                "texts": texts,
                "model": "embed-english-v3.0",
                "input_type": input_type
            }
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=EMBEDDING_TIMEOUT)) as session:
                async with session.post(
                    "https://api.cohere.ai/v1/embed",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        # Success - remove this key from failed list if it was there
                        failed_keys_in_cycle.discard(current_key_index)
                        return result["embeddings"]
                    elif response.status == 429:  # Rate limit
                        raise Exception("Rate limit exceeded")
                    elif response.status == 401:  # Unauthorized
                        raise Exception("Unauthorized - check API key")
                    else:
                        response.raise_for_status()
                    
        except Exception as e:
            error_msg = str(e).lower()
            
            if any(keyword in error_msg for keyword in ['rate limit', 'quota', 'limit exceeded', 'too many requests', '429', 'timeout', 'unauthorized', '401']):
                logger.warning(f"⚠️ API key #{current_key_index + 1} issue: {e}")
                
                if attempt < max_retries - 1:
                    switch_to_next_api_key()
                    
                    # Check if we've completed a full cycle
                    if current_key_index == initial_key_index and attempts_in_current_cycle > 0:
                        logger.info("🔄 Completed full key cycle, waiting before retry...")
                        await asyncio.sleep(2)  # Wait 2 seconds before starting new cycle
                    
                    attempts_in_current_cycle += 1
                    logger.info(f"🔄 Retrying with API key #{current_key_index + 1} (attempt {attempt + 2}/{max_retries})")
                    continue
                else:
                    logger.error("❌ All API keys failed")
                    raise HTTPException(status_code=429, detail="All API keys failed. Please try again later.")
            else:
                # For non-rate-limit errors, don't retry
                logger.error(f"❌ Non-recoverable error: {e}")
                raise e
    
    raise Exception("Max retries exceeded")

async def cohere_generate_async(prompt, max_tokens=300, temperature=0.3, max_retries=None):
    """Make async generation request to Cohere API with improved key rotation"""
    if max_retries is None:
        max_retries = len(API_KEYS) * 3  # Allow full cycle plus one more attempt
    
    initial_key_index = current_key_index
    attempts_in_current_cycle = 0
    
    for attempt in range(max_retries):
        try:
            api_key = API_KEYS[current_key_index]
            
            # Validate API key before using
            if not validate_api_key(api_key):
                logger.warning(f"⚠️ Invalid API key format at index {current_key_index}")
                switch_to_next_api_key()
                continue
            
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "X-Client-Name": "hackrx-pdf-processor"
            }
            
            payload = {
                "prompt": prompt,
                "model": "command-r-plus",
                "max_tokens": max_tokens,
                "temperature": temperature
            }
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)) as session:
                async with session.post(
                    "https://api.cohere.ai/v1/generate",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        # Success - remove this key from failed list if it was there
                        failed_keys_in_cycle.discard(current_key_index)
                        return result["generations"][0]["text"].strip()
                    elif response.status == 429:  # Rate limit
                        raise Exception("Rate limit exceeded")
                    elif response.status == 401:  # Unauthorized
                        raise Exception("Unauthorized - check API key")
                    else:
                        response.raise_for_status()
                    
        except Exception as e:
            error_msg = str(e).lower()
            
            if any(keyword in error_msg for keyword in ['rate limit', 'quota', 'limit exceeded', 'too many requests', '429', 'timeout', 'unauthorized', '401']):
                logger.warning(f"⚠️ API key #{current_key_index + 1} issue: {e}")
                
                if attempt < max_retries - 1:
                    switch_to_next_api_key()
                    
                    # Check if we've completed a full cycle
                    if current_key_index == initial_key_index and attempts_in_current_cycle > 0:
                        logger.info("🔄 Completed full key cycle, waiting before retry...")
                        await asyncio.sleep(2)  # Wait 2 seconds before starting new cycle
                    
                    attempts_in_current_cycle += 1
                    logger.info(f"🔄 Retrying with API key #{current_key_index + 1} (attempt {attempt + 2}/{max_retries})")
                    continue
                else:
                    logger.error("❌ All API keys failed")
                    raise HTTPException(status_code=429, detail="All API keys failed. Please try again later.")
            else:
                # For non-rate-limit errors, don't retry
                logger.error(f"❌ Non-recoverable error: {e}")
                raise e
    
    raise Exception("Max retries exceeded")

def load_docx(path):
    """Extract text from DOCX file"""
    try:
        doc = Document(path)
        text = ""
        for paragraph in doc.paragraphs:
            text += paragraph.text + "\n"
        return text
    except Exception as e:
        logger.error(f"Error reading DOCX file: {e}")
        return ""

def get_file_extension(url):
    """Extract file extension from URL"""
    path = url.split('?')[0].lower()
    if path.endswith('.pdf'):
        return 'pdf'
    elif path.endswith('.docx'):
        return 'docx'
    elif path.endswith('.doc'):
        return 'doc'
    else:
        return 'unknown'

async def download_document_async(url):
    """Download document asynchronously with timeout"""
    try:
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as response:
                response.raise_for_status()
                content = await response.read()
                return content
    except Exception as e:
        logger.error(f"❌ Async download failed: {e}")
        # Fallback to synchronous download
        import requests
        response = requests.get(url, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.content

def extract_text_from_document(file_path, file_type):
    """Extract text based on document type"""
    logger.info(f"🔍 Extracting text from {file_type.upper()} document...")
    
    if file_type == 'pdf':
        return load_pdf(str(file_path))
    elif file_type in ['docx', 'doc']:
        return load_docx(str(file_path))
    else:
        raise ValueError(f"Unsupported file type: {file_type}")

async def process_single_question_with_index(question, chunks, index, question_index):
    """Process a single question asynchronously and return with original index"""
    try:
        question_num = question_index + 1
        
        # Embed query using native async call
        query_embed = await cohere_embed_async([question], input_type="search_query")
        query_embed = np.array(query_embed[0]).astype("float32")
        
        k = 5  # Number of chunks to retrieve
        D, I = index.search(query_embed.reshape(1, -1), k)
        retrieved_chunks = [chunks[i] for i in I[0]]
        
        # Build context and prompt
        context = "\n\n".join(retrieved_chunks)
        final_prompt = f"""Answer the question based on the below context:\n\n{context}\n\nQuestion: {question}\nAnswer:"""
        
        # Generate answer using native async call
        logger.info(f"🤖 Generating answer for question {question_num}...")
        answer = await cohere_generate_async(final_prompt, max_tokens=300, temperature=0.3)
        
        logger.info(f"✅ Answer {question_num} generated")
        
        # Return tuple of (original_index, answer) to maintain order
        return (question_index, answer)
        
    except Exception as e:
        logger.error(f"❌ Error processing question {question_index + 1}: {e}")
        # Return tuple with index for proper ordering even on error
        return (question_index, f"Error processing question: {str(e)}")

async def process_question_batch_large_scale(questions, chunks, index):
    """Process questions in controlled batches for large-scale workloads"""
    all_answers = []
    
    # Monitor memory usage before starting
    monitor_memory_usage()
    
    # Process questions in smaller batches to manage rate limits
    for i in range(0, len(questions), MAX_CONCURRENT_QUESTIONS):
        batch = questions[i:i + MAX_CONCURRENT_QUESTIONS]
        batch_start_idx = i
        
        logger.info(f"🔄 Processing question batch {i//MAX_CONCURRENT_QUESTIONS + 1} ({len(batch)} questions)")
        
        tasks = []
        for j, question in enumerate(batch):
            original_index = batch_start_idx + j
            task = process_single_question_with_index(question, chunks, index, original_index)
            tasks.append(task)
        
        # Process current batch
        batch_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Sort batch results by index
        batch_ordered = sorted(batch_results, key=lambda x: x[0] if not isinstance(x, Exception) else 999999)
        
        # Extract answers from batch
        for result in batch_ordered:
            if isinstance(result, Exception):
                logger.error(f"❌ Error in batch processing: {result}")
                all_answers.append(f"Error processing question: {str(result)}")
            else:
                all_answers.append(result[1])
        
        # Small delay between batches to respect rate limits
        if i + MAX_CONCURRENT_QUESTIONS < len(questions):
            await asyncio.sleep(0.5)  # 500ms delay between batches
            logger.info(f"⏱️ Rate limit pause between batches")
        
        # Memory cleanup after each batch for large workloads
        if (i // MAX_CONCURRENT_QUESTIONS + 1) % 3 == 0:  # Every 3 batches
            cleanup_memory()
    
    return all_answers

def save_document_to_disk(content, doc_url, file_type):
    """Save document content to disk"""
    save_dir = Path("saved_docs")
    save_dir.mkdir(parents=True, exist_ok=True)
    
    # Extract filename from URL or generate with correct extension
    filename = os.path.basename(doc_url.split('?')[0])
    if not filename or not any(filename.lower().endswith(ext) for ext in ['.pdf', '.docx', '.doc']):
        extension = '.pdf' if file_type == 'pdf' else f'.{file_type}'
        filename = f"document_{uuid.uuid4().hex}{extension}"
    
    save_path = save_dir / filename
    
    # Check if file already exists and create unique name if needed
    counter = 1
    original_filename = filename
    while save_path.exists():
        name, ext = os.path.splitext(original_filename)
        filename = f"{name}_{counter}{ext}"
        save_path = save_dir / filename
        counter += 1
    
    with open(save_path, "wb") as f:
        f.write(content)
    
    return save_path, filename

def save_qa_session_sync(filename, document_url, questions, answers, document_info):
    """Save complete Q&A session to JSON file (synchronous version)"""
    try:
        # Create qa_results directory if it doesn't exist
        results_dir = Path("qa_results")
        results_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate unique filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        json_filename = f"{timestamp}_{filename}_qa_session.json"
        json_path = results_dir / json_filename
        
        # Create session data
        session_data = {
            "session_info": {
                "timestamp": timestamp,
                "filename": filename,
                "document_url": document_url,
                "processing_date": datetime.now().isoformat()
            },
            "document_info": document_info,
            "qa_pairs": [
                {
                    "question_id": i + 1,
                    "question": question,
                    "answer": answer
                }
                for i, (question, answer) in enumerate(zip(questions, answers))
            ],
            "summary": {
                "total_questions": len(questions),
                "total_answers": len(answers),
                "processing_complete": True
            }
        }
        
        # Save to JSON file
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(session_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"💾 Q&A session saved to: {json_path}")
        return {
            "session_file": str(json_path),
            "session_data": session_data
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to save Q&A session: {e}")
        return None

async def save_qa_session(filename, document_url, questions, answers, document_info):
    """Save complete Q&A session to JSON file (asynchronous version)"""
    loop = asyncio.get_event_loop()
    
    # Run the synchronous save function in a thread pool
    try:
        result = await loop.run_in_executor(
            executor, 
            save_qa_session_sync, 
            filename, 
            document_url, 
            questions, 
            answers, 
            document_info
        )
        return result
    except Exception as e:
        logger.error(f"❌ Async save failed: {e}")
        return None

# FastAPI application
app = FastAPI(title="LLM Document QA System - Large Scale Optimized")

class QARequest(BaseModel):
    documents: str  # URL to document (PDF, DOCX, DOC)
    questions: List[str]  # List of questions to ask about the document

class QAResponse(BaseModel):
    answers: List[str]  # List of answers corresponding to the questions

@app.post("/hackrx/run", response_model=QAResponse)
async def qa_from_document(body: QARequest):
    start_time = time.time()
    try:
        logger.info(f"📥 Received request with {len(body.questions)} questions")
        logger.info(f"📊 Large-scale processing mode activated for {len(body.questions)} questions")
        
        # Monitor initial memory usage
        monitor_memory_usage()
        
        # Manage cache size for large-scale processing
        manage_cache_size()
        
        # Check cache first
        cache_key = get_cache_key(body.documents, body.questions)
        # if cache_key in document_cache:
        #     logger.info("🚀 Cache hit! Returning cached results")
        #     return {"answers": document_cache[cache_key]}
        
        # Step 1: Analyze document URL and determine file type
        doc_url = body.documents
        file_type = get_file_extension(doc_url)
        logger.info(f"📄 Processing {file_type.upper()} document from URL: {doc_url}")
        
        if file_type == 'unknown':
            logger.warning("⚠️ Unknown file type, assuming PDF")
            file_type = 'pdf'
        
        # Step 2: Download the document asynchronously
        download_start = time.time()
        content = await download_document_async(doc_url)
        download_time = time.time() - download_start
        logger.info(f"✅ Downloaded document in {download_time:.2f}s ({len(content)} bytes)")

        # Step 3: Save the document locally (in thread pool)
        loop = asyncio.get_event_loop()
        save_path, filename = await loop.run_in_executor(
            executor,
            lambda: save_document_to_disk(content, doc_url, file_type)
        )
        
        logger.info(f"💾 Document saved as: {save_path}")
        logger.info(f"📊 File size: {len(content)} bytes")
        logger.info(f"📋 File type: {file_type.upper()}")

        # Step 4: Extract text from the document (in thread pool)
        extract_start = time.time()
        text = await loop.run_in_executor(
            executor,
            lambda: extract_text_from_document(save_path, file_type)
        )
        
        if not text.strip():
            raise ValueError("No text could be extracted from the document")
        
        extract_time = time.time() - extract_start
        logger.info(f"📝 Extracted text in {extract_time:.2f}s ({len(text)} characters)")
        
        # Monitor memory after text extraction
        monitor_memory_usage()
        
        # Step 5: Process document with RAG approach using batched embeddings
        rag_start = time.time()
        
        # Use large-scale processing approach
        chunks = chunk_text(text)
        logger.info(f"📃 Document split into {len(chunks)} chunks")
        
        # Create embeddings for chunks in batches for large documents
        logger.info("🔤 Creating embeddings for chunks with batch processing...")
        embedding_start = time.time()
        
        # Process embeddings in smaller batches for large documents
        all_embeddings = []
        for i in range(0, len(chunks), CHUNK_BATCH_SIZE):
            chunk_batch = chunks[i:i + CHUNK_BATCH_SIZE]
            logger.info(f"🔤 Processing embedding batch {i//CHUNK_BATCH_SIZE + 1} ({len(chunk_batch)} chunks)")
            
            # Use our new async function with key rotation instead of utils.embed_chunks
            batch_embeddings = await cohere_embed_async(chunk_batch, input_type="search_document")
            all_embeddings.extend(batch_embeddings)
            
            # Small delay between embedding batches to manage rate limits
            if i + CHUNK_BATCH_SIZE < len(chunks):
                await asyncio.sleep(0.3)  # 300ms delay
        
        embedding_time = time.time() - embedding_start
        logger.info(f"✅ Embeddings created in {embedding_time:.2f}s")
        
        # Monitor memory after embeddings
        monitor_memory_usage()
        
        # Create FAISS index
        logger.info("🗂️ Creating FAISS index...")
        index_start = time.time()
        
        index = faiss.IndexFlatIP(len(all_embeddings[0]))
        embedding_matrix = np.array(all_embeddings).astype('float32')
        faiss.normalize_L2(embedding_matrix)
        index.add(embedding_matrix)
        
        index_time = time.time() - index_start
        logger.info(f"✅ FAISS index created in {index_time:.2f}s")
        
        rag_time = time.time() - rag_start
        logger.info(f"🗂️ RAG processing completed in {rag_time:.2f}s ({len(chunks)} chunks)")

        # Step 6: Process all questions using large-scale batch processing
        qa_start = time.time()
        answers = await process_question_batch_large_scale(body.questions, chunks, index)
        qa_time = time.time() - qa_start
        
        total_time = time.time() - start_time
        logger.info(f"🎉 Q&A completed in {qa_time:.2f}s (Total: {total_time:.2f}s)")
        
        # Cache the results
        document_cache[cache_key] = answers
        logger.info(f"💨 Results cached for future requests")
        
        # Final memory cleanup
        cleanup_memory()
        
        # Log document information for server monitoring
        document_info = {
            "filename": filename,
            "file_type": file_type.upper(),
            "file_size_bytes": len(content),
            "text_length": len(text),
            "chunks_created": len(chunks),
            "questions_processed": len(body.questions),
            "answers_generated": len(answers),
            "processing_times": {
                "download": f"{download_time:.2f}s",
                "text_extraction": f"{extract_time:.2f}s",
                "embedding_creation": f"{embedding_time:.2f}s",
                "faiss_indexing": f"{index_time:.2f}s",
                "rag_processing": f"{rag_time:.2f}s",
                "qa_processing": f"{qa_time:.2f}s",
                "total": f"{total_time:.2f}s"
            }
        }
        logger.info(f"📋 Document info: {document_info}")
        
        # Save complete Q&A session to JSON (fire-and-forget - no await)
        asyncio.create_task(save_qa_session(filename, doc_url, body.questions, answers, document_info))
        logger.info(f"📁 Session save initiated in background")
        
        return {"answers": answers}
        
    except Exception as e:
        logger.error(f"❌ Error processing document: {str(e)}")
        cleanup_memory()  # Cleanup on error
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    logger.info("🚀 Starting Large-Scale Document QA Server...")
    uvicorn.run(app, host="127.0.0.1", port=8000)