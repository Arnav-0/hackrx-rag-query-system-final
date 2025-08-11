#!/usr/bin/env python3
"""
API Testing Script for S3 PDF Document Q&A System

This script tests the FastAPI endpoints using:
1. S3 PDF URLs from the uploaded documents
2. Questions extracted from existing QA sessions
3. Comprehensive test scenarios including load testing
"""

import requests
import json
import time
import asyncio
import aiohttp
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any
import argparse
import sys
from datetime import datetime
import os

class APITester:
    def __init__(self, base_url: str = "http://127.0.0.1:8000"):
        self.base_url = base_url
        self.qa_endpoint = f"{base_url}/hackrx/run"
        self.test_results = []
        self.catalog_data = None
        self.question_bank = None
        
    def load_test_data(self):
        """Load S3 catalog and question bank for testing"""
        print("📂 Loading test data...")
        
        # Load S3 catalog with URLs
        try:
            with open("s3_pdf_catalog.json", "r") as f:
                self.catalog_data = json.load(f)
            print(f"✅ Loaded S3 catalog with {len(self.catalog_data.get('documents', {}))} documents")
        except FileNotFoundError:
            print("❌ s3_pdf_catalog.json not found")
            return False
        
        # Load question bank from extracted QA sessions
        try:
            with open("question_bank.json", "r") as f:
                self.question_bank = json.load(f)
            print(f"✅ Loaded question bank with {len(self.question_bank.get('by_document', {}))} documents")
        except FileNotFoundError:
            print("❌ question_bank.json not found")
            return False
        
        return True
    
    def get_test_documents(self) -> List[Dict[str, Any]]:
        """Get documents with S3 URLs and corresponding questions from JSON files"""
        test_docs = []
        
        if not self.catalog_data or not self.question_bank:
            return test_docs
        
        documents = self.catalog_data.get("documents", {})
        questions_by_doc = self.question_bank.get("by_document", {})
        
        print(f"📋 Available documents in catalog: {len(documents)}")
        print(f"📋 Available question sets: {len(questions_by_doc)}")
        
        for doc_path, doc_info in documents.items():
            s3_info = doc_info.get("s3_info", {})
            public_url = s3_info.get("public_url")
            
            if public_url:
                filename = doc_info["file_info"]["filename"]
                
                # Try to match filename with question bank
                questions = []
                document_type = "Unknown"
                
                # Look for exact or partial filename matches in question bank
                for qa_doc_name, qa_data in questions_by_doc.items():
                    # Check various matching patterns
                    base_filename = filename.replace('.pdf', '').replace('_', ' ').lower()
                    qa_doc_base = qa_doc_name.replace('.pdf', '').replace('_', ' ').lower()
                    
                    if (base_filename in qa_doc_base or 
                        qa_doc_base in base_filename or
                        any(word in qa_doc_base for word in base_filename.split() if len(word) > 3)):
                        
                        questions = [q["question"] for q in qa_data.get("questions", [])[:5]]
                        document_type = qa_data.get("document_info", {}).get("document_type", "PDF")
                        print(f"✅ Found {len(questions)} questions for {filename} (matched with {qa_doc_name})")
                        break
                
                # If no questions found, skip this document for S3-only testing
                if not questions:
                    print(f"⚠️ No questions found for {filename}, skipping...")
                    continue
                
                test_docs.append({
                    "filename": filename,
                    "url": public_url,
                    "questions": questions,
                    "size_mb": doc_info["file_info"]["size_mb"],
                    "document_type": document_type
                })
        
        print(f"🎯 Final test documents with S3 URLs and questions: {len(test_docs)}")
        return test_docs
    
    def test_api_health(self) -> bool:
        """Test if the API is responsive"""
        print("🏥 Testing API health...")
        try:
            response = requests.get(f"{self.base_url}/docs", timeout=10)
            if response.status_code == 200:
                print("✅ API is healthy and responsive")
                return True
            else:
                print(f"⚠️ API returned status code: {response.status_code}")
                return False
        except requests.exceptions.RequestException as e:
            print(f"❌ API health check failed: {e}")
            return False
    
    def single_qa_test(self, document: Dict[str, Any], test_name: str = "") -> Dict[str, Any]:
        """Test a single document with its questions"""
        start_time = time.time()
        
        payload = {
            "documents": document["url"],
            "questions": document["questions"]
        }
        
        test_result = {
            "test_name": test_name or f"Test_{document['filename']}",
            "document": document["filename"],
            "url": document["url"],
            "questions_count": len(document["questions"]),
            "size_mb": document["size_mb"],
            "document_type": document["document_type"],
            "start_time": datetime.now().isoformat(),
            "success": False,
            "response_time": 0,
            "answers": [],
            "error": None
        }
        
        try:
            print(f"📤 Testing {document['filename']} ({document['size_mb']:.2f} MB) with {len(document['questions'])} questions...")
            
            response = requests.post(
                self.qa_endpoint,
                json=payload,
                timeout=300  # 5 minute timeout for large documents
            )
            
            response_time = time.time() - start_time
            test_result["response_time"] = round(response_time, 2)
            
            if response.status_code == 200:
                result_data = response.json()
                test_result["success"] = True
                test_result["answers"] = result_data.get("answers", [])
                print(f"✅ Success! Response time: {response_time:.2f}s")
                print(f"📋 Received {len(test_result['answers'])} answers")
                
                # Show first answer as sample
                if test_result["answers"]:
                    sample_answer = test_result["answers"][0][:100] + "..." if len(test_result["answers"][0]) > 100 else test_result["answers"][0]
                    print(f"💡 Sample answer: {sample_answer}")
                
            else:
                test_result["error"] = f"HTTP {response.status_code}: {response.text}"
                print(f"❌ Failed with status {response.status_code}: {response.text[:200]}")
                
        except requests.exceptions.Timeout:
            test_result["error"] = "Request timeout (300s)"
            test_result["response_time"] = 300
            print("⏰ Request timed out after 300 seconds")
            
        except requests.exceptions.RequestException as e:
            test_result["error"] = str(e)
            test_result["response_time"] = time.time() - start_time
            print(f"❌ Request failed: {e}")
        
        self.test_results.append(test_result)
        return test_result
    
    def run_basic_tests(self):
        """Run basic functionality tests"""
        print("\n🧪 Running Basic Functionality Tests")
        print("=" * 50)
        
        test_docs = self.get_test_documents()
        if not test_docs:
            print("❌ No test documents with S3 URLs found")
            return
        
        print(f"📊 Found {len(test_docs)} documents to test")
        
        # Test each document type
        for i, doc in enumerate(test_docs[:5], 1):  # Limit to 5 documents for basic test
            print(f"\n📄 Test {i}/5: {doc['filename']}")
            self.single_qa_test(doc, f"Basic_Test_{i}")
            time.sleep(2)  # Brief pause between tests
    
    def run_load_tests(self, concurrent_requests: int = 3):
        """Run load tests with multiple concurrent requests"""
        print(f"\n⚡ Running Load Tests ({concurrent_requests} concurrent requests)")
        print("=" * 50)
        
        test_docs = self.get_test_documents()
        if len(test_docs) < concurrent_requests:
            print(f"⚠️ Only {len(test_docs)} documents available, adjusting concurrent requests")
            concurrent_requests = len(test_docs)
        
        # Select documents for load testing
        selected_docs = test_docs[:concurrent_requests]
        
        print(f"🚀 Starting {concurrent_requests} concurrent requests...")
        start_time = time.time()
        
        with ThreadPoolExecutor(max_workers=concurrent_requests) as executor:
            futures = []
            for i, doc in enumerate(selected_docs):
                future = executor.submit(
                    self.single_qa_test, 
                    doc, 
                    f"Load_Test_{i+1}"
                )
                futures.append(future)
            
            # Wait for all requests to complete
            completed = 0
            for future in as_completed(futures):
                completed += 1
                result = future.result()
                print(f"✅ Completed {completed}/{concurrent_requests}: {result['document']} ({result['response_time']}s)")
        
        total_time = time.time() - start_time
        print(f"⏱️ Total load test time: {total_time:.2f}s")
    
    def run_stress_tests(self):
        """Run stress tests with large documents and many questions"""
        print("\n💪 Running Stress Tests")
        print("=" * 50)
        
        test_docs = self.get_test_documents()
        
        # Find the largest document
        largest_doc = max(test_docs, key=lambda x: x['size_mb'], default=None)
        if not largest_doc:
            print("❌ No documents available for stress testing")
            return
        
        print(f"🏋️ Stress testing with largest document: {largest_doc['filename']} ({largest_doc['size_mb']:.2f} MB)")
        
        # Get more questions from question bank for stress test
        all_questions = []
        for doc_data in self.question_bank.get("by_document", {}).values():
            all_questions.extend([q["question"] for q in doc_data.get("questions", [])])
        
        # Create stress test with many questions
        stress_doc = largest_doc.copy()
        stress_doc["questions"] = all_questions[:15]  # Use up to 15 questions
        
        print(f"📝 Using {len(stress_doc['questions'])} questions for stress test")
        self.single_qa_test(stress_doc, "Stress_Test_Large_Doc")
    
    def test_error_scenarios(self):
        """Test error handling scenarios"""
        print("\n🚨 Running Error Scenario Tests")
        print("=" * 50)
        
        error_tests = [
            {
                "name": "Invalid_URL",
                "documents": "https://invalid-url.com/nonexistent.pdf",
                "questions": ["What is this document about?"]
            },
            {
                "name": "Empty_Questions",
                "documents": self.get_test_documents()[0]["url"] if self.get_test_documents() else "https://example.com/test.pdf",
                "questions": []
            },
            {
                "name": "Too_Many_Questions",
                "documents": self.get_test_documents()[0]["url"] if self.get_test_documents() else "https://example.com/test.pdf",
                "questions": [f"Question {i}?" for i in range(100)]  # 100 questions
            }
        ]
        
        for test in error_tests:
            print(f"\n🧨 Testing error scenario: {test['name']}")
            start_time = time.time()
            
            try:
                response = requests.post(
                    self.qa_endpoint,
                    json={
                        "documents": test["documents"],
                        "questions": test["questions"]
                    },
                    timeout=60
                )
                
                response_time = time.time() - start_time
                
                test_result = {
                    "test_name": test["name"],
                    "success": response.status_code == 200,
                    "status_code": response.status_code,
                    "response_time": round(response_time, 2),
                    "error_handled": response.status_code in [400, 422, 500]
                }
                
                if test_result["error_handled"]:
                    print(f"✅ Error properly handled with status {response.status_code}")
                else:
                    print(f"⚠️ Unexpected response: {response.status_code}")
                
                self.test_results.append(test_result)
                
            except Exception as e:
                print(f"❌ Test failed: {e}")
    
    def generate_report(self):
        """Generate comprehensive test report"""
        print("\n📊 COMPREHENSIVE TEST REPORT")
        print("=" * 60)
        
        if not self.test_results:
            print("❌ No test results to report")
            return
        
        # Basic statistics
        total_tests = len(self.test_results)
        successful_tests = sum(1 for r in self.test_results if r.get("success", False))
        failed_tests = total_tests - successful_tests
        
        print(f"📈 Test Summary:")
        print(f"   • Total Tests: {total_tests}")
        print(f"   • Successful: {successful_tests} ({successful_tests/total_tests*100:.1f}%)")
        print(f"   • Failed: {failed_tests} ({failed_tests/total_tests*100:.1f}%)")
        
        # Response time statistics
        response_times = [r.get("response_time", 0) for r in self.test_results if r.get("response_time")]
        if response_times:
            avg_response = sum(response_times) / len(response_times)
            max_response = max(response_times)
            min_response = min(response_times)
            
            print(f"\n⏱️ Response Time Statistics:")
            print(f"   • Average: {avg_response:.2f}s")
            print(f"   • Maximum: {max_response:.2f}s")
            print(f"   • Minimum: {min_response:.2f}s")
        
        # Document type performance
        doc_types = {}
        for result in self.test_results:
            if result.get("document_type") and result.get("success"):
                doc_type = result["document_type"]
                if doc_type not in doc_types:
                    doc_types[doc_type] = {"count": 0, "total_time": 0}
                doc_types[doc_type]["count"] += 1
                doc_types[doc_type]["total_time"] += result.get("response_time", 0)
        
        if doc_types:
            print(f"\n📄 Performance by Document Type:")
            for doc_type, stats in doc_types.items():
                avg_time = stats["total_time"] / stats["count"]
                print(f"   • {doc_type}: {avg_time:.2f}s average ({stats['count']} tests)")
        
        # Failed tests details
        failed_results = [r for r in self.test_results if not r.get("success", False)]
        if failed_results:
            print(f"\n❌ Failed Tests Details:")
            for result in failed_results:
                test_name = result.get("test_name", "Unknown")
                error = result.get("error", "Unknown error")
                print(f"   • {test_name}: {error}")
        
        # Save detailed report to file
        report_filename = f"api_test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_filename, 'w') as f:
            json.dump({
                "test_summary": {
                    "total_tests": total_tests,
                    "successful_tests": successful_tests,
                    "failed_tests": failed_tests,
                    "success_rate": f"{successful_tests/total_tests*100:.1f}%"
                },
                "detailed_results": self.test_results,
                "generated_at": datetime.now().isoformat()
            }, f, indent=2)
        
        print(f"\n💾 Detailed report saved to: {report_filename}")
    
    def run_all_tests(self, skip_load_tests: bool = False):
        """Run all test suites"""
        print("🚀 STARTING COMPREHENSIVE API TESTING")
        print("=" * 60)
        
        # Load test data
        if not self.load_test_data():
            print("❌ Failed to load test data. Exiting.")
            return False
        
        # Check API health
        if not self.test_api_health():
            print("❌ API health check failed. Exiting.")
            return False
        
        # Run test suites
        try:
            self.run_basic_tests()
            
            if not skip_load_tests:
                self.run_load_tests()
                self.run_stress_tests()
            
            self.test_error_scenarios()
            
            # Generate final report
            self.generate_report()
            
            return True
            
        except KeyboardInterrupt:
            print("\n⏹️ Testing interrupted by user")
            self.generate_report()
            return False
        except Exception as e:
            print(f"\n❌ Testing failed with error: {e}")
            self.generate_report()
            return False

def main():
    parser = argparse.ArgumentParser(description="API Testing Script for S3 PDF Q&A System")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL")
    parser.add_argument("--skip-load", action="store_true", help="Skip load and stress tests")
    parser.add_argument("--basic-only", action="store_true", help="Run only basic functionality tests")
    
    args = parser.parse_args()
    
    tester = APITester(args.url)
    
    if args.basic_only:
        tester.load_test_data()
        tester.test_api_health()
        tester.run_basic_tests()
        tester.generate_report()
    else:
        success = tester.run_all_tests(skip_load_tests=args.skip_load)
        sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
