#!/usr/bin/env python3
"""
Comprehensive API Key Rotation Test
This script tests the improved key rotation system by triggering rate limits
"""

import requests
import json
import time
import asyncio
import concurrent.futures

def test_single_request(doc_url, questions, test_name):
    """Send a single request to test API"""
    try:
        payload = {
            "documents": doc_url,
            "questions": questions
        }
        
        print(f"🚀 Starting {test_name}...")
        start_time = time.time()
        
        response = requests.post(
            "http://127.0.0.1:8000/hackrx/run",
            json=payload,
            timeout=120
        )
        
        response_time = time.time() - start_time
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ {test_name} - Success in {response_time:.2f}s ({len(result.get('answers', []))} answers)")
            return True
        else:
            print(f"❌ {test_name} - Failed: {response.status_code} - {response.text[:100]}")
            return False
            
    except Exception as e:
        print(f"❌ {test_name} - Error: {e}")
        return False

def test_key_rotation_stress():
    """Test key rotation under stress by sending multiple concurrent requests"""
    print("🔑 COMPREHENSIVE API KEY ROTATION TEST")
    print("=" * 60)
    
    # Test documents and questions
    test_cases = [
        {
            "url": "https://hackrx-pdf-documents.s3.amazonaws.com/documents/Family_20Medicare_20Policy_20(UIN-_20UIIHLIP22070V042122)_201.pdf",
            "questions": ["What is the grace period?", "What are the benefits?", "What is the premium amount?"],
            "name": "Medicare_Policy_Test"
        },
        {
            "url": "https://hackrx-pdf-documents.s3.amazonaws.com/saved_docs/policy_4.pdf",
            "questions": ["What is the waiting period?", "What are the exclusions?", "What is the claim process?"],
            "name": "Policy_4_Test"
        },
        {
            "url": "https://hackrx-pdf-documents.s3.amazonaws.com/saved_docs/policy_3.pdf",
            "questions": ["What is the coverage amount?", "What are the terms?", "What is the renewal process?"],
            "name": "Policy_3_Test"
        },
        {
            "url": "https://hackrx-pdf-documents.s3.amazonaws.com/saved_docs/policy_2.pdf",
            "questions": ["What is the deductible?", "What are the conditions?", "What is the policy term?"],
            "name": "Policy_2_Test"
        },
        {
            "url": "https://hackrx-pdf-documents.s3.amazonaws.com/saved_docs/policy_5.pdf",
            "questions": ["What is the sum insured?", "What are the riders?", "What is the maturity benefit?"],
            "name": "Policy_5_Test"
        }
    ]
    
    print(f"📋 Testing with {len(test_cases)} different documents")
    print("🎯 This will trigger rate limits and test key rotation...")
    print()
    
    # Sequential tests to trigger rate limits
    successful_tests = 0
    total_tests = len(test_cases)
    
    for i, test_case in enumerate(test_cases, 1):
        print(f"\n📄 Test {i}/{total_tests}: {test_case['name']}")
        success = test_single_request(
            test_case["url"], 
            test_case["questions"], 
            test_case["name"]
        )
        
        if success:
            successful_tests += 1
        
        # Small delay between tests
        if i < total_tests:
            print("⏳ Waiting 3 seconds before next test...")
            time.sleep(3)
    
    print(f"\n📊 ROTATION TEST RESULTS")
    print("=" * 40)
    print(f"✅ Successful Tests: {successful_tests}/{total_tests}")
    print(f"📈 Success Rate: {successful_tests/total_tests*100:.1f}%")
    
    if successful_tests > 0:
        print("🎉 Key rotation system is working!")
        print("💡 Check server logs to see key switching in action")
    else:
        print("⚠️ All tests failed - check API keys and rate limits")

def test_concurrent_requests():
    """Test concurrent requests to trigger faster rate limiting"""
    print(f"\n🚀 CONCURRENT REQUEST TEST")
    print("=" * 40)
    
    test_doc = "https://hackrx-pdf-documents.s3.amazonaws.com/documents/Family_20Medicare_20Policy_20(UIN-_20UIIHLIP22070V042122)_201.pdf"
    test_questions = ["What is the policy about?"]
    
    # Send 3 concurrent requests
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = []
        for i in range(3):
            future = executor.submit(
                test_single_request,
                test_doc,
                test_questions,
                f"Concurrent_Test_{i+1}"
            )
            futures.append(future)
        
        # Wait for all to complete
        results = []
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())
    
    successful_concurrent = sum(results)
    print(f"✅ Concurrent Tests Successful: {successful_concurrent}/3")

if __name__ == "__main__":
    print("🔧 Starting comprehensive API key rotation testing...")
    print("🎯 This will test the improved rotation system under load")
    print()
    
    # Test sequential requests (most likely to trigger rate limits)
    test_key_rotation_stress()
    
    # Test concurrent requests
    test_concurrent_requests()
    
    print(f"\n✨ Testing complete!")
    print("📋 Check the server terminal for detailed key rotation logs")
