#!/usr/bin/env python3
"""
Quick API Test Runner

Simple script to quickly test the API with a few documents and questions.
"""

import requests
import json
import time
from datetime import datetime

def quick_test():
    """Run a quick test with one document"""
    
    # API endpoint
    api_url = "http://127.0.0.1:8000/hackrx/run"
    
    # Load test data
    try:
        with open("s3_pdf_catalog.json", "r") as f:
            catalog = json.load(f)
        print("✅ Loaded S3 catalog")
    except FileNotFoundError:
        print("❌ s3_pdf_catalog.json not found. Run the S3 workflow first.")
        return
    
    # Load questions separately
    try:
        with open("question_bank.json", "r") as f:
            question_bank = json.load(f)
        print("✅ Loaded question bank")
    except FileNotFoundError:
        print("⚠️ question_bank.json not found. Will use sample questions.")
        question_bank = None
    
    # Find a document with S3 URL and questions
    test_doc = None
    for doc_path, doc_info in catalog.get("documents", {}).items():
        s3_info = doc_info.get("s3_info", {})
        public_url = s3_info.get("public_url")
        
        if public_url:
            filename = doc_info["file_info"]["filename"]
            
            # Try to find questions for this document
            questions = []
            if question_bank:
                # Look for questions by filename match
                for doc_name, doc_questions in question_bank.get("questions_by_document", {}).items():
                    if filename.lower() in doc_name.lower() or doc_name.lower() in filename.lower():
                        questions = [q["question"] for q in doc_questions[:3]]
                        break
            
            # If no questions found, use sample questions
            if not questions:
                questions = [
                    "What is this document about?",
                    "What are the main points covered in this document?",
                    "Who is the target audience for this document?"
                ]
            
            test_doc = {
                "filename": filename,
                "url": public_url,
                "questions": questions
            }
            break
    
    if not test_doc:
        print("❌ No suitable test document found with S3 URL")
        return
    
    print(f"🧪 Quick API Test")
    print(f"📄 Document: {test_doc['filename']}")
    print(f"🔗 URL: {test_doc['url']}")
    print(f"❓ Questions: {len(test_doc['questions'])}")
    
    for i, question in enumerate(test_doc['questions'], 1):
        print(f"   {i}. {question}")
    
    print(f"\n🚀 Sending request to API...")
    
    # Prepare request
    payload = {
        "documents": test_doc["url"],
        "questions": test_doc["questions"]
    }
    
    # Send request
    start_time = time.time()
    try:
        response = requests.post(api_url, json=payload, timeout=120)
        response_time = time.time() - start_time
        
        if response.status_code == 200:
            result = response.json()
            answers = result.get("answers", [])
            
            print(f"✅ Success! Response time: {response_time:.2f}s")
            print(f"📋 Received {len(answers)} answers:")
            
            for i, (question, answer) in enumerate(zip(test_doc['questions'], answers), 1):
                print(f"\n❓ Q{i}: {question}")
                print(f"💡 A{i}: {answer[:200]}{'...' if len(answer) > 200 else ''}")
        
        else:
            print(f"❌ API returned error: {response.status_code}")
            print(f"📝 Response: {response.text}")
    
    except requests.exceptions.Timeout:
        print("⏰ Request timed out after 120 seconds")
    except requests.exceptions.RequestException as e:
        print(f"❌ Request failed: {e}")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")

if __name__ == "__main__":
    quick_test()
