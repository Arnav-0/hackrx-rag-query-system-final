import asyncio
import json
import numpy as np
import logging
import aiohttp
import time
from typing import List, Dict, Tuple
from dataclasses import dataclass
from sentence_transformers import SentenceTransformer, util

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class TestResult:
    """Data class to store test results"""
    question: str
    expected_answer: str
    model_answer: str
    model_time: float
    correct: bool
    semantic_similarity: float

class FastAPIModelTester:
    """Framework for testing FastAPI model performance via HTTP requests"""
    
    def __init__(self, base_url: str, similarity_model_name: str = 'all-MiniLM-L6-v2'):
        self.base_url = base_url
        self.results = []
        self.similarity_model = SentenceTransformer(similarity_model_name)
        logger.info(f"Loaded SentenceTransformer model: {similarity_model_name}")

    def evaluate_answer_correctness_semantic(self, predicted: str, expected: str, 
                                             threshold: float = 0.7) -> Tuple[bool, float]:
        """
        Evaluate if predicted answer is correct based on semantic similarity.
        Returns (is_correct, similarity_score)
        """
        if not predicted.strip() or not expected.strip():
            return False, 0.0
        
        try:
            # Encode sentences to embeddings
            embeddings1 = self.similarity_model.encode(predicted, convert_to_tensor=True)
            embeddings2 = self.similarity_model.encode(expected, convert_to_tensor=True)
            
            # Compute cosine similarity
            cosine_scores = util.pytorch_cos_sim(embeddings1, embeddings2)
            similarity_score = cosine_scores.item()
            
            return similarity_score >= threshold, similarity_score
        except Exception as e:
            logger.error(f"Error during semantic similarity calculation: {e}")
            return False, 0.0 # Fallback in case of error

    async def test_single_question(self, document_url: str, question: str, expected_answer: str) -> TestResult:
        """Test a single question by sending a request to the FastAPI service"""
        payload = {
            "documents": document_url,
            "questions": [question]
        }
        headers = {"Content-Type": "application/json"}
        
        start_time = time.time()
        model_answer = "Error: Could not get response"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(f"{self.base_url}/hackrx/run", json=payload, headers=headers) as response:
                    response.raise_for_status()  # Raise an exception for HTTP errors
                    result = await response.json()
                    model_answer = result.get("answers", [""])[0]
        except aiohttp.ClientError as e:
            logger.error(f"HTTP request failed: {e}")
            model_answer = f"Error: HTTP request failed - {e}"
        except Exception as e:
            logger.error(f"An unexpected error occurred: {e}")
            model_answer = f"Error: Unexpected error - {e}"
        model_time = time.time() - start_time
        
        correct, semantic_similarity = self.evaluate_answer_correctness_semantic(model_answer, expected_answer)
        
        return TestResult(
            question=question,
            expected_answer=expected_answer,
            model_answer=model_answer,
            model_time=model_time,
            correct=correct,
            semantic_similarity=semantic_similarity
        )

    async def run_test_suite(self, test_data: List[Dict], document_url: str) -> Dict:
        """Run complete test suite and return performance metrics"""
        
        logger.info(f"Starting test suite with {len(test_data)} questions against {self.base_url}...")
        
        for i, test_case in enumerate(test_data):
            question = test_case["question"]
            expected_answer = test_case["expected_answer"]
            
            logger.info(f"Testing question {i+1}/{len(test_data)}: {question[:50]}...")
            
            result = await self.test_single_question(
                document_url, question, expected_answer
            )
            self.results.append(result)
        
        return self.calculate_metrics()
    
    def calculate_metrics(self) -> Dict:
        """Calculate performance metrics from test results"""
        
        if not self.results:
            return {}
        
        # Accuracy metrics
        correct_answers = [r.correct for r in self.results]
        accuracy = sum(correct_answers) / len(correct_answers)
        
        # Average semantic similarity
        avg_semantic_similarity = np.mean([r.semantic_similarity for r in self.results])

        # Timing metrics
        model_times = [r.model_time for r in self.results]
        avg_time = np.mean(model_times)
        
        metrics = {
            'test_count': len(self.results),
            'accuracy': accuracy,
            'avg_semantic_similarity': avg_semantic_similarity,
            'avg_time': avg_time,
            'detailed_results': [
                {
                    'question': r.question,
                    'expected': r.expected_answer,
                    'model_answer': r.model_answer,
                    'correct': r.correct,
                    'semantic_similarity': r.semantic_similarity,
                    'model_time': r.model_time
                }
                for r in self.results
            ]
        }
        
        return metrics
    
    def save_results(self, filename: str):
        """Save test results to JSON file"""
        metrics = self.calculate_metrics()
        # Convert numpy types to native Python types for JSON serialization
        metrics['avg_time'] = float(metrics['avg_time'])
        metrics['avg_semantic_similarity'] = float(metrics['avg_semantic_similarity'])
        for res in metrics['detailed_results']:
            res['model_time'] = float(res['model_time'])
            res['semantic_similarity'] = float(res['semantic_similarity'])

        with open(filename, 'w') as f:
            json.dump(metrics, f, indent=2)
        logger.info(f"Results saved to {filename}")

async def main():
    # IMPORTANT: Replace with your actual ngrok URL or local FastAPI URL
    # Example: "http://your-ngrok-url.ngrok.io"
    # Example: "http://127.0.0.1:8000"
    FASTAPI_BASE_URL = "https://36cedf2095ae.ngrok-free.app" 
    
    # IMPORTANT: Replace with the URL of the document you want to test against
    # This should be a publicly accessible URL to your document (PDF, DOCX, DOC)
    DOCUMENT_URL = "https://hackrx.blob.core.windows.net/assets/policy.pdf?sv=2023-01-03&st=2025-07-04T09%3A11%3A24Z&se=2027-07-05T09%3A11%3A00Z&sr=b&sp=r&sig=N4a9OU0w0QXO6AOIBiu4bpl7AXvEZogeT%2FjUHNO7HzQ%3D"

    if FASTAPI_BASE_URL == "YOUR_FASTAPI_URL_HERE":
        logger.error("Please update FASTAPI_BASE_URL in run_tests_fastapi.py with your ngrok or local FastAPI URL.")
        return
    
    if DOCUMENT_URL == "YOUR_DOCUMENT_URL_HERE":
        logger.error("Please update DOCUMENT_URL in run_tests_fastapi.py with the URL of your test document.")
        return

    # Load your test data
    try:
        with open("test_data.json", "r") as f:
            test_data = json.load(f)
    except FileNotFoundError:
        logger.error("test_data.json not found. Please create it as per the instructions.")
        return

    tester = FastAPIModelTester(base_url=FASTAPI_BASE_URL)

    # Run the test suite
    metrics = await tester.run_test_suite(test_data, DOCUMENT_URL)

    # Save and print results
    tester.save_results("fastapi_test_results.json")
    print("\n--- FastAPI Model Test Results Summary ---")
    print(f"Accuracy (Semantic): {metrics['accuracy']:.2f}")
    print(f"Average Semantic Similarity: {metrics['avg_semantic_similarity']:.4f}")
    print(f"Average Time per Question: {metrics['avg_time']:.4f}s")

if __name__ == "__main__":
    asyncio.run(main())