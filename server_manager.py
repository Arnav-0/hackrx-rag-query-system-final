#!/usr/bin/env python3
"""
API Server & Test Runner

This script helps you:
1. Start the FastAPI server
2. Run API tests
3. Monitor server performance
"""

import subprocess
import time
import sys
import os
import signal
import argparse
from pathlib import Path

class ServerManager:
    def __init__(self):
        self.server_process = None
        self.server_url = "http://127.0.0.1:8000"
    
    def start_server(self):
        """Start the FastAPI server"""
        print("🚀 Starting FastAPI server...")
        
        try:
            # Start server in background
            self.server_process = subprocess.Popen([
                sys.executable, "main.py"
            ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            
            # Wait for server to start
            print("⏳ Waiting for server to start...")
            time.sleep(5)
            
            # Check if server is running
            if self.server_process.poll() is None:
                print(f"✅ Server started successfully at {self.server_url}")
                print(f"📋 API Documentation: {self.server_url}/docs")
                return True
            else:
                stdout, stderr = self.server_process.communicate(timeout=1)
                print(f"❌ Server failed to start")
                print(f"stdout: {stdout}")
                print(f"stderr: {stderr}")
                return False
                
        except Exception as e:
            print(f"❌ Failed to start server: {e}")
            return False
    
    def stop_server(self):
        """Stop the FastAPI server"""
        if self.server_process and self.server_process.poll() is None:
            print("🛑 Stopping server...")
            self.server_process.terminate()
            try:
                self.server_process.wait(timeout=5)
                print("✅ Server stopped successfully")
            except subprocess.TimeoutExpired:
                print("⚠️ Server didn't stop gracefully, killing process...")
                self.server_process.kill()
                self.server_process.wait()
                print("✅ Server killed")
        else:
            print("ℹ️ Server is not running")
    
    def run_tests(self, test_type="basic"):
        """Run API tests"""
        if test_type == "quick":
            print("🧪 Running quick test...")
            subprocess.run([sys.executable, "quick_test.py"])
        elif test_type == "basic":
            print("🧪 Running basic API tests...")
            subprocess.run([sys.executable, "test_api.py", "--basic-only"])
        elif test_type == "full":
            print("🧪 Running comprehensive API tests...")
            subprocess.run([sys.executable, "test_api.py"])
        else:
            print(f"❌ Unknown test type: {test_type}")
    
    def show_server_logs(self):
        """Show server logs in real-time"""
        if self.server_process and self.server_process.poll() is None:
            print("📋 Server logs (Ctrl+C to stop watching):")
            print("-" * 50)
            try:
                for line in iter(self.server_process.stdout.readline, ''):
                    print(line.rstrip())
            except KeyboardInterrupt:
                print("\n⏹️ Stopped watching logs")
        else:
            print("❌ Server is not running")

def main():
    parser = argparse.ArgumentParser(description="API Server & Test Runner")
    parser.add_argument("action", choices=["start", "test", "stop", "restart", "logs", "full"], 
                       help="Action to perform")
    parser.add_argument("--test-type", choices=["quick", "basic", "full"], default="basic",
                       help="Type of test to run")
    
    args = parser.parse_args()
    
    manager = ServerManager()
    
    def signal_handler(sig, frame):
        print("\n🛑 Interrupted by user")
        manager.stop_server()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    
    try:
        if args.action == "start":
            success = manager.start_server()
            if success:
                print("\n💡 Server is running. Use Ctrl+C to stop or run tests with:")
                print("   python3 server_manager.py test")
                try:
                    # Keep script running
                    while True:
                        time.sleep(1)
                except KeyboardInterrupt:
                    manager.stop_server()
        
        elif args.action == "test":
            # Check if server is running, start if needed
            import requests
            try:
                requests.get(manager.server_url + "/docs", timeout=5)
                print("✅ Server is already running")
            except:
                print("⚠️ Server not running, starting it first...")
                if not manager.start_server():
                    print("❌ Failed to start server for testing")
                    sys.exit(1)
                # Wait a bit more for server to be fully ready
                time.sleep(3)
            
            manager.run_tests(args.test_type)
        
        elif args.action == "stop":
            manager.stop_server()
        
        elif args.action == "restart":
            manager.stop_server()
            time.sleep(2)
            manager.start_server()
        
        elif args.action == "logs":
            manager.show_server_logs()
        
        elif args.action == "full":
            # Full workflow: start server, run tests, show results
            print("🎬 Running full workflow...")
            
            if manager.start_server():
                time.sleep(3)  # Wait for server to be ready
                
                print("\n🧪 Running comprehensive tests...")
                manager.run_tests("full")
                
                print("\n⏹️ Stopping server...")
                manager.stop_server()
                
                print("\n✅ Full workflow completed!")
            else:
                print("❌ Failed to start server")
                sys.exit(1)
    
    except Exception as e:
        print(f"❌ Error: {e}")
        manager.stop_server()
        sys.exit(1)

if __name__ == "__main__":
    main()
