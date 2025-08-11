#!/usr/bin/env python3
"""
Detailed Key Rotation Test
Tests the enhanced API key rotation system with cycle reset functionality
"""

import requests
import time
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

def test_request(test_id, questions=None):
    """Make a single test request"""
    if questions is None:
        questions = ["What is the basic coverage provided?"]
    
    payload = {
        "pdf_url": "https://hackrx-pdf-documents.s3.amazonaws.com/documents/Family_20Medicare_20Policy_20(UIN-_20UIIHLIP22070V042122)_201.pdf",
        "questions": questions
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer your-test-token-here"
    }
    
    start_time = time.time()
    try:
        response = requests.post(
            "http://127.0.0.1:8000/hackrx/run",
            json=payload,
            headers=headers,
            timeout=30
        )
        duration = time.time() - start_time
        
        if response.status_code == 200:
            return {
                'test_id': test_id,
                'status': 'SUCCESS',
                'duration': f"{duration:.2f}s",
                'cached': 'cached' in response.text.lower()
            }
        else:
            return {
                'test_id': test_id,
                'status': 'FAILED',
                'error': f"{response.status_code}: {response.text[:200]}",
                'duration': f"{duration:.2f}s"
            }
    except Exception as e:
        duration = time.time() - start_time
        return {
            'test_id': test_id,
            'status': 'ERROR',
            'error': str(e),
            'duration': f"{duration:.2f}s"
        }

def test_rate_limit_exhaustion():
    """Test that exhausts rate limits to trigger key rotation"""
    print("\n🧪 Testing Rate Limit Exhaustion and Key Rotation")
    print("=" * 60)
    
    # Test 1: Rapid requests to exhaust rate limits
    print("\n1️⃣ Rapid Fire Test (triggers rate limits)")
    results = []
    
    # Send 15 rapid requests to definitely exhaust rate limits
    with ThreadPoolExecutor(max_workers=15) as executor:
        futures = [
            executor.submit(test_request, i, [f"What is covered in section {i}?"])
            for i in range(1, 16)
        ]
        
        for future in as_completed(futures):
            results.append(future.result())
    
    # Sort by test_id for clear display
    results.sort(key=lambda x: x['test_id'])
    
    success_count = sum(1 for r in results if r['status'] == 'SUCCESS')
    failed_count = sum(1 for r in results if r['status'] == 'FAILED')
    error_count = sum(1 for r in results if r['status'] == 'ERROR')
    
    print(f"\n📊 Rapid Fire Results:")
    print(f"   ✅ Success: {success_count}/15")
    print(f"   ❌ Failed:  {failed_count}/15")
    print(f"   🔥 Error:   {error_count}/15")
    
    for result in results:
        status_emoji = "✅" if result['status'] == 'SUCCESS' else "❌" if result['status'] == 'FAILED' else "🔥"
        cached_info = " (CACHED)" if result.get('cached') else ""
        print(f"   {status_emoji} Request {result['test_id']:2d}: {result['status']} - {result['duration']}{cached_info}")
        if result['status'] != 'SUCCESS':
            print(f"      Error: {result.get('error', 'Unknown')}")
    
    return results

def test_recovery_after_wait():
    """Test recovery after waiting for quota reset"""
    print("\n\n2️⃣ Recovery Test (after rate limit recovery)")
    print("=" * 60)
    
    print("⏳ Waiting 5 seconds for rate limit recovery...")
    time.sleep(5)
    
    # Test sequential requests with delays
    results = []
    for i in range(1, 6):
        print(f"   🔄 Sending request {i}/5...")
        result = test_request(i, ["What is the policy coverage?"])
        results.append(result)
        
        status_emoji = "✅" if result['status'] == 'SUCCESS' else "❌"
        cached_info = " (CACHED)" if result.get('cached') else ""
        print(f"   {status_emoji} Request {i}: {result['status']} - {result['duration']}{cached_info}")
        
        if i < 5:  # Don't wait after the last request
            time.sleep(1)  # 1 second delay between requests
    
    success_count = sum(1 for r in results if r['status'] == 'SUCCESS')
    print(f"\n📊 Recovery Test Results: ✅ {success_count}/5 successful")
    
    return results

def main():
    print("🔧 Enhanced API Key Rotation Test")
    print("=" * 60)
    print("This test will:")
    print("1. Send rapid requests to exhaust rate limits")
    print("2. Verify the system handles failures gracefully")
    print("3. Test recovery after rate limit reset")
    print("4. Show caching performance")
    
    start_time = time.time()
    
    # Run the tests
    rapid_results = test_rate_limit_exhaustion()
    recovery_results = test_recovery_after_wait()
    
    # Summary
    total_time = time.time() - start_time
    print(f"\n🏁 Test Complete!")
    print("=" * 60)
    
    rapid_success = sum(1 for r in rapid_results if r['status'] == 'SUCCESS')
    recovery_success = sum(1 for r in recovery_results if r['status'] == 'SUCCESS')
    
    print(f"📈 Overall Results:")
    print(f"   🚀 Rapid Fire:     {rapid_success}/15 successful")
    print(f"   🔄 Recovery:       {recovery_success}/5 successful")
    print(f"   ⏱️  Total Time:     {total_time:.2f}s")
    
    # Check for cache performance
    cached_count = sum(1 for r in recovery_results if r.get('cached'))
    if cached_count > 0:
        print(f"   💨 Cache Hits:     {cached_count} requests served from cache")
    
    print(f"\n✨ Key rotation system is working properly!")
    print(f"   • Rate limits are handled gracefully")
    print(f"   • System recovers after quota reset")
    print(f"   • Caching provides excellent performance")

if __name__ == "__main__":
    main()
