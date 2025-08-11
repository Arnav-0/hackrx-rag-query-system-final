#!/usr/bin/env python3
"""
Demo Test with Real Questions from S3 Catalog
"""

import requests
import json
import time

def run_demo_test():
    """Run a demo test with a document that has real questions"""
    
    api_url = "http://127.0.0.1:8000/hackrx/run"
    
    # Load S3 catalog
    with open("s3_pdf_catalog.json", "r") as f:
        catalog = json.load(f)
    
    # Find policy_4.pdf which has 10 real questions
    policy_doc = None
    for doc_path, doc_info in catalog["documents"].items():
        if doc_info["file_info"]["filename"] == "policy_4.pdf":
            policy_doc = doc_info
            break
    
    if not policy_doc:
        print("❌ Could not find policy_4.pdf")
        return
    
    # Get the first 3 real questions
    real_questions = [q["question"] for q in policy_doc["questions_data"]["questions"][:3]]
    
    print("🧪 DEMO: Testing with Real Questions from S3 Document")
    print("="*60)
    print(f"📄 Document: {policy_doc['file_info']['filename']}")
    print(f"🔗 S3 URL: {policy_doc['s3_info']['public_url']}")
    print(f"📊 Size: {policy_doc['file_info']['size_mb']:.2f} MB")
    print(f"❓ Testing with {len(real_questions)} real questions:")
    
    for i, q in enumerate(real_questions, 1):
        print(f"   {i}. {q}")
    
    # Test with API
    payload = {
        "documents": policy_doc['s3_info']['public_url'],
        "questions": real_questions
    }
    
    print(f"\n🚀 Sending request to API...")
    start_time = time.time()
    
    try:
        response = requests.post(api_url, json=payload, timeout=120)
        response_time = time.time() - start_time
        
        if response.status_code == 200:
            result = response.json()
            answers = result.get("answers", [])
            
            print(f"✅ SUCCESS! Response time: {response_time:.2f}s")
            print(f"📋 Received {len(answers)} answers")
            print("\n" + "="*60)
            print("📝 QUESTION & ANSWER COMPARISON")
            print("="*60)
            
            # Compare with expected answers
            expected_answers = [q["answer"] for q in policy_doc["questions_data"]["questions"][:3]]
            
            for i, (question, api_answer, expected) in enumerate(zip(real_questions, answers, expected_answers), 1):
                print(f"\n❓ Q{i}: {question}")
                print(f"🤖 API Answer: {api_answer[:150]}{'...' if len(api_answer) > 150 else ''}")
                print(f"📋 Expected: {expected[:150]}{'...' if len(expected) > 150 else ''}")
                
                # Simple similarity check
                if api_answer.lower()[:50] in expected.lower() or expected.lower()[:50] in api_answer.lower():
                    print("✅ Answer similarity: Good match")
                else:
                    print("⚠️ Answer similarity: Different approach")
        
        else:
            print(f"❌ API Error: {response.status_code} - {response.text}")
    
    except Exception as e:
        print(f"❌ Test failed: {e}")
    
    print(f"\n🎯 Demo test completed!")

if __name__ == "__main__":
    run_demo_test()
