#!/usr/bin/env python3
"""
Intensive test to trigger API key rotation by making multiple rapid requests
"""

import requests
import json
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

def test_single_request(request_id):
    """Make a single request to test key rotation"""
    payload = {
        "documents": "https://hackrx-pdf-documents.s3.amazonaws.com/documents/Family_20Medicare_20Policy_20(UIN-_20UIIHLIP22070V042122)_201.pdf",
        "questions": [f"What is the grace period? (Request {request_id})", f"What is covered? (Request {request_id})"]
    }
    
    start_time = time.time()
    try:
        response = requests.post(
            "http://127.0.0.1:8000/hackrx/run",
            json=payload,
            timeout=120
        )
        
        response_time = time.time() - start_time
        
        if response.status_code == 200:
            result = response.json()
            return {
                "request_id": request_id,
                "status": "success",
                "response_time": response_time,
                "answers_count": len(result.get('answers', []))
            }
        else:
            return {
                "request_id": request_id,
                "status": "failed",
                "status_code": response.status_code,
                "response_time": response_time,
                "error": response.text[:200]
            }
            
    except Exception as e:
        return {
            "request_id": request_id,
            "status": "error",
            "response_time": time.time() - start_time,
            "error": str(e)
        }

def test_key_rotation_intensive():
    """Run intensive test to trigger key rotation"""
    print("🔥 INTENSIVE KEY ROTATION TEST")
    print("=" * 50)
    print("Making 5 concurrent requests to trigger rate limits and key rotation...")
    
    num_requests = 5
    results = []
    
    start_time = time.time()
    
    # Make concurrent requests to trigger rate limits
    with ThreadPoolExecutor(max_workers=num_requests) as executor:
        futures = []
        for i in range(num_requests):
            future = executor.submit(test_single_request, i+1)
            futures.append(future)
        
        # Collect results
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            
            status_icon = "✅" if result["status"] == "success" else "❌"
            print(f"{status_icon} Request {result['request_id']}: {result['status']} ({result['response_time']:.2f}s)")
            if result["status"] != "success":
                print(f"   Error: {result.get('error', 'Unknown error')}")
    
    total_time = time.time() - start_time
    
    # Summary
    print(f"\n📊 SUMMARY:")
    print(f"   • Total requests: {num_requests}")
    print(f"   • Successful: {sum(1 for r in results if r['status'] == 'success')}")
    print(f"   • Failed: {sum(1 for r in results if r['status'] != 'success')}")
    print(f"   • Total time: {total_time:.2f}s")
    
    print(f"\n🔍 Check server logs for key rotation messages!")

if __name__ == "__main__":
    test_key_rotation_intensive()
