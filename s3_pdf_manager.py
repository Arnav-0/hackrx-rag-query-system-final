#!/usr/bin/env python3
"""
S3 PDF Manager Script

This script:
1. Searches for PDF files in all folders
2. Creates S3 bucket using AWS CLI
3. Uploads PDFs to S3 bucket
4. Gets public URLs for each file
5. Extracts questions from existing QA JSON files
6. Creates a comprehensive JSON with file info, URLs, and questions
"""

import os
import json
import subprocess
import glob
from pathlib import Path
from datetime import datetime
import hashlib
import re

# Configuration
BUCKET_NAME = "hackrx-pdf-documents"
AWS_REGION = "us-east-1"
OUTPUT_JSON = "s3_pdf_catalog.json"

class S3PDFManager:
    def __init__(self):
        self.bucket_name = BUCKET_NAME
        self.region = AWS_REGION
        self.pdf_files = []
        self.s3_urls = {}
        self.questions_data = {}
        
    def find_all_pdfs(self, search_path="."):
        """Find all PDF files in current directory and subdirectories"""
        print(f"🔍 Searching for PDF files in {os.path.abspath(search_path)}...")
        
        # Search patterns for PDF files
        patterns = [
            "**/*.pdf",
            "**/*.PDF"
        ]
        
        pdf_files = []
        for pattern in patterns:
            files = glob.glob(os.path.join(search_path, pattern), recursive=True)
            pdf_files.extend(files)
        
        # Remove duplicates and filter out hidden files
        pdf_files = list(set([f for f in pdf_files if not os.path.basename(f).startswith('.')]))
        
        self.pdf_files = pdf_files
        print(f"📋 Found {len(pdf_files)} PDF files:")
        for pdf in pdf_files:
            size_mb = os.path.getsize(pdf) / (1024 * 1024)
            print(f"   • {pdf} ({size_mb:.2f} MB)")
        
        return pdf_files
    
    def check_aws_cli(self):
        """Check if AWS CLI is installed and configured"""
        try:
            result = subprocess.run(['aws', '--version'], 
                                  capture_output=True, text=True, check=True)
            print(f"✅ AWS CLI found: {result.stdout.strip()}")
            
            # Check if AWS is configured
            result = subprocess.run(['aws', 'sts', 'get-caller-identity'], 
                                  capture_output=True, text=True, check=True)
            print("✅ AWS credentials configured")
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("❌ AWS CLI not found or not configured")
            print("Please install AWS CLI and configure with: aws configure")
            return False
    
    def create_s3_bucket(self):
        """Create S3 bucket and set up public read policy"""
        print(f"🪣 Creating S3 bucket: {self.bucket_name}")
        
        try:
            # Create bucket
            result = subprocess.run([
                'aws', 's3', 'mb', f's3://{self.bucket_name}'
            ], capture_output=True, text=True, check=True)
            
            print(f"✅ Bucket created: {self.bucket_name}")
            
            # Create bucket policy for public read access
            bucket_policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Sid": "PublicReadGetObject",
                        "Effect": "Allow",
                        "Principal": "*",
                        "Action": "s3:GetObject",
                        "Resource": f"arn:aws:s3:::{self.bucket_name}/*"
                    }
                ]
            }
            
            # Write policy to temporary file
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
                json.dump(bucket_policy, f)
                policy_file = f.name
            
            # Apply bucket policy
            try:
                subprocess.run([
                    'aws', 's3api', 'put-bucket-policy',
                    '--bucket', self.bucket_name,
                    '--policy', f'file://{policy_file}'
                ], capture_output=True, text=True, check=True)
                print("✅ Public read policy applied to bucket")
            except subprocess.CalledProcessError as e:
                print(f"⚠️  Warning: Could not apply public policy: {e.stderr}")
            finally:
                # Clean up temporary file
                os.unlink(policy_file)
            
        except subprocess.CalledProcessError as e:
            if "BucketAlreadyOwnedByYou" in e.stderr:
                print(f"✅ Bucket {self.bucket_name} already exists")
            else:
                print(f"❌ Failed to create bucket: {e.stderr}")
                raise
        
        return True
    
    def configure_bucket_public_access(self):
        """Configure bucket for public read access"""
        print("🔧 Configuring bucket for public access...")
        
        # Remove public access block
        try:
            subprocess.run([
                'aws', 's3api', 'delete-public-access-block',
                '--bucket', self.bucket_name
            ], capture_output=True, text=True, check=True)
        except:
            pass  # May not exist
        
        # Create bucket policy for public read access
        bucket_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "PublicReadGetObject",
                    "Effect": "Allow",
                    "Principal": "*",
                    "Action": "s3:GetObject",
                    "Resource": f"arn:aws:s3:::{self.bucket_name}/*"
                }
            ]
        }
        
        # Write policy to temp file
        policy_file = "/tmp/bucket_policy.json"
        with open(policy_file, 'w') as f:
            json.dump(bucket_policy, f)
        
        try:
            subprocess.run([
                'aws', 's3api', 'put-bucket-policy',
                '--bucket', self.bucket_name,
                '--policy', f'file://{policy_file}'
            ], capture_output=True, text=True, check=True)
            print("✅ Bucket configured for public access")
        except subprocess.CalledProcessError as e:
            print(f"⚠️ Warning: Could not set public policy: {e.stderr}")
    
    def check_file_exists_in_s3(self, s3_key):
        """Check if a file already exists in S3 bucket"""
        try:
            result = subprocess.run([
                'aws', 's3api', 'head-object',
                '--bucket', self.bucket_name,
                '--key', s3_key
            ], capture_output=True, text=True, check=True)
            return True
        except subprocess.CalledProcessError:
            return False
    
    def upload_pdfs_to_s3(self):
        """Upload all PDF files to S3 bucket (skip if already exists)"""
        print(f"📤 Checking and uploading {len(self.pdf_files)} PDF files to S3...")
        
        uploaded_count = 0
        skipped_count = 0
        
        for pdf_path in self.pdf_files:
            try:
                # Generate S3 key (filename with path structure)
                relative_path = os.path.relpath(pdf_path)
                s3_key = relative_path.replace('\\', '/')  # Ensure forward slashes
                
                # Check if file already exists in S3
                if self.check_file_exists_in_s3(s3_key):
                    print(f"   ⏭️  Skipping {pdf_path} (already exists in S3)")
                    skipped_count += 1
                    
                    # Still add to URLs dict for catalog generation
                    public_url = f"https://{self.bucket_name}.s3.amazonaws.com/{s3_key}"
                    self.s3_urls[pdf_path] = {
                        's3_key': s3_key,
                        'public_url': public_url,
                        'bucket': self.bucket_name
                    }
                    continue
                
                print(f"   📤 Uploading {pdf_path} -> s3://{self.bucket_name}/{s3_key}")
                
                # Upload file using AWS CLI (without ACL)
                result = subprocess.run([
                    'aws', 's3', 'cp',
                    pdf_path,
                    f's3://{self.bucket_name}/{s3_key}'
                ], capture_output=True, text=True, check=True)
                
                # Generate public URL
                public_url = f"https://{self.bucket_name}.s3.amazonaws.com/{s3_key}"
                self.s3_urls[pdf_path] = {
                    's3_key': s3_key,
                    'public_url': public_url,
                    'bucket': self.bucket_name
                }
                
                print(f"   ✅ Uploaded: {public_url}")
                uploaded_count += 1
                
            except subprocess.CalledProcessError as e:
                print(f"   ❌ Failed to upload {pdf_path}: {e.stderr}")
        
        print(f"✅ Upload complete! {uploaded_count} new files uploaded, {skipped_count} files skipped (already existed)")
    
    def extract_questions_from_json_files(self):
        """Extract questions from existing QA JSON files"""
        print("📋 Extracting questions from QA JSON files...")
        
        # Find all QA JSON files
        qa_json_files = glob.glob("qa_results/*.json", recursive=True)
        
        for json_file in qa_json_files:
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # Extract document filename from JSON
                doc_filename = data.get('document_info', {}).get('filename', '')
                if not doc_filename:
                    doc_filename = data.get('session_info', {}).get('document_filename', '')
                
                # Extract questions
                questions = []
                qa_pairs = data.get('qa_pairs', [])
                
                for qa in qa_pairs:
                    questions.append({
                        'question_id': qa.get('question_id'),
                        'question': qa.get('question'),
                        'answer': qa.get('answer', '')
                    })
                
                if doc_filename and questions:
                    self.questions_data[doc_filename] = {
                        'source_json': json_file,
                        'total_questions': len(questions),
                        'questions': questions,
                        'processing_info': data.get('document_info', {})
                    }
                    
                    print(f"   📝 Extracted {len(questions)} questions from {json_file} for {doc_filename}")
                
            except Exception as e:
                print(f"   ❌ Error reading {json_file}: {e}")
        
        print(f"✅ Extracted questions for {len(self.questions_data)} documents")
    
    def match_pdfs_with_questions(self):
        """Match PDF files with their corresponding questions"""
        matched_data = {}
        
        for pdf_path in self.pdf_files:
            pdf_filename = os.path.basename(pdf_path)
            
            # Try to find matching questions by filename
            matched_questions = None
            
            # Direct filename match
            if pdf_filename in self.questions_data:
                matched_questions = self.questions_data[pdf_filename]
            else:
                # Try partial matches (remove extensions, numbers, etc.)
                base_name = os.path.splitext(pdf_filename)[0]
                
                for qa_filename, qa_data in self.questions_data.items():
                    qa_base = os.path.splitext(qa_filename)[0]
                    
                    # Remove common suffixes like _1, _2, etc.
                    clean_pdf = re.sub(r'_\d+$', '', base_name)
                    clean_qa = re.sub(r'_\d+$', '', qa_base)
                    
                    if clean_pdf in clean_qa or clean_qa in clean_pdf:
                        matched_questions = qa_data
                        break
            
            # Get file info
            file_size = os.path.getsize(pdf_path)
            file_hash = self.get_file_hash(pdf_path)
            
            matched_data[pdf_path] = {
                'file_info': {
                    'filename': pdf_filename,
                    'full_path': os.path.abspath(pdf_path),
                    'size_bytes': file_size,
                    'size_mb': round(file_size / (1024 * 1024), 2),
                    'md5_hash': file_hash,
                    'upload_timestamp': datetime.now().isoformat()
                },
                's3_info': self.s3_urls.get(pdf_path, {}),
                'questions_data': matched_questions or {
                    'total_questions': 0,
                    'questions': [],
                    'note': 'No matching QA data found'
                }
            }
        
        return matched_data
    
    def get_file_hash(self, file_path):
        """Generate MD5 hash for file"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()
    
    def create_comprehensive_json(self):
        """Create comprehensive JSON with all data"""
        print("📄 Creating comprehensive JSON catalog...")
        
        matched_data = self.match_pdfs_with_questions()
        
        catalog = {
            'catalog_info': {
                'created_at': datetime.now().isoformat(),
                'bucket_name': self.bucket_name,
                'region': self.region,
                'total_pdfs': len(self.pdf_files),
                'successful_uploads': len(self.s3_urls),
                'pdfs_with_questions': sum(1 for data in matched_data.values() 
                                         if data['questions_data']['total_questions'] > 0)
            },
            'documents': matched_data,
            'summary': {
                'files_by_folder': self.get_files_by_folder(),
                'total_questions': sum(data['questions_data']['total_questions'] 
                                     for data in matched_data.values()),
                'unique_question_sources': len(self.questions_data)
            }
        }
        
        # Save to JSON file
        with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
            json.dump(catalog, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Comprehensive catalog saved to: {OUTPUT_JSON}")
        return catalog
    
    def get_files_by_folder(self):
        """Get count of files by folder"""
        folder_counts = {}
        for pdf_path in self.pdf_files:
            folder = os.path.dirname(pdf_path) or '.'
            folder_counts[folder] = folder_counts.get(folder, 0) + 1
        return folder_counts
    
    def print_summary(self, catalog):
        """Print summary of operations"""
        print("\n" + "="*60)
        print("📊 OPERATION SUMMARY")
        print("="*60)
        
        catalog_info = catalog['catalog_info']
        summary = catalog['summary']
        
        print(f"🪣 S3 Bucket: {catalog_info['bucket_name']}")
        print(f"🌍 Region: {catalog_info['region']}")
        print(f"📁 Total PDFs Found: {catalog_info['total_pdfs']}")
        print(f"☁️ Successful Uploads: {catalog_info['successful_uploads']}")
        print(f"❓ PDFs with Questions: {catalog_info['pdfs_with_questions']}")
        print(f"📝 Total Questions: {summary['total_questions']}")
        print(f"📄 Output JSON: {OUTPUT_JSON}")
        
        print(f"\n📂 Files by Folder:")
        for folder, count in summary['files_by_folder'].items():
            print(f"   • {folder}: {count} files")
        
        print(f"\n🔗 Sample URLs:")
        count = 0
        for doc_data in catalog['documents'].values():
            if 'public_url' in doc_data['s3_info'] and count < 3:
                print(f"   • {doc_data['s3_info']['public_url']}")
                count += 1
        
        print("\n✅ All operations completed successfully!")
    
    def run(self):
        """Run the complete workflow"""
        print("🚀 Starting S3 PDF Manager...")
        print("="*60)
        
        # Step 1: Check AWS CLI
        if not self.check_aws_cli():
            return False
        
        # Step 2: Find all PDFs
        if not self.find_all_pdfs():
            print("❌ No PDF files found!")
            return False
        
        # Step 3: Create S3 bucket
        if not self.create_s3_bucket():
            return False
        
        # Step 4: Extract questions from JSON files
        self.extract_questions_from_json_files()
        
        # Step 5: Upload PDFs to S3
        self.upload_pdfs_to_s3()
        
        # Step 6: Create comprehensive JSON
        catalog = self.create_comprehensive_json()
        
        # Step 7: Print summary
        self.print_summary(catalog)
        
        return True

def main():
    """Main function"""
    manager = S3PDFManager()
    success = manager.run()
    
    if not success:
        print("\n❌ Script completed with errors!")
        exit(1)
    else:
        print(f"\n🎉 Script completed successfully!")
        print(f"📄 Check {OUTPUT_JSON} for complete catalog")

if __name__ == "__main__":
    main()
