#!/usr/bin/env python3
"""
Test script to demonstrate the improved API key rotation system
"""

import requests
import json
import time

def test_key_rotation():
    """Test the improved key rotation with a small document"""
    print("🔑 Testing Improved API Key Rotation System")
    print("=" * 50)
    
    # Use a document that should process quickly
    test_payload = {
        "documents": "https://hackrx-pdf-documents.s3.amazonaws.com/documents/Family_20Medicare_20Policy_20(UIN-_20UIIHLIP22070V042122)_201.pdf",
        "questions": ["What is the grace period?", "What is the waiting period?"]
    }
    
    print("📤 Sending test request...")
    start_time = time.time()
    
    try:
        response = requests.post(
            "http://127.0.0.1:8000/hackrx/run",
            json=test_payload,
            timeout=60
        )
        
        response_time = time.time() - start_time
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Success! Response time: {response_time:.2f}s")
            print(f"📋 Received {len(result.get('answers', []))} answers")
            for i, answer in enumerate(result.get('answers', [])[:2], 1):
                print(f"💡 Answer {i}: {answer[:100]}...")
        else:
            print(f"❌ Failed with status {response.status_code}: {response.text}")
            
    except Exception as e:
        print(f"❌ Request failed: {e}")

if __name__ == "__main__":
    test_key_rotation()
