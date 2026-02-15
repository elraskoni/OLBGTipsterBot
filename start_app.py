"""
Startup script for TipsterBot application.
Runs both backend and frontend servers.
"""

import subprocess
import sys
import os
import time
import threading
from pathlib import Path

def run_backend():
    """Run the FastAPI backend server."""
    backend_dir = Path("src/app/backend")
    if not backend_dir.exists():
        print(f"Backend directory not found: {backend_dir.absolute()}")
        return
    
    original_dir = os.getcwd()
    os.chdir(backend_dir)
    
    print("Starting backend server...")
    try:
        subprocess.run([sys.executable, "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--reload"], check=True)
    except KeyboardInterrupt:
        print("Backend server stopped.")
    except Exception as e:
        print(f"Error starting backend server: {e}")
    finally:
        os.chdir(original_dir)

def run_frontend():
    """Run the React frontend development server."""
    frontend_dir = Path("src/app/frontend")
    if not frontend_dir.exists():
        print(f"Frontend directory not found: {frontend_dir.absolute()}")
        return
    
    original_dir = os.getcwd()
    os.chdir(frontend_dir)
    
    print("Starting frontend server...")
    try:
        subprocess.run(["npm", "run", "dev"], check=True)
    except KeyboardInterrupt:
        print("Frontend server stopped.")
    except Exception as e:
        print(f"Error starting frontend server: {e}")
    finally:
        os.chdir(original_dir)

def main():
    """Main function to start both servers."""
    print("Starting TipsterBot application...")
    print("Backend will run on http://localhost:8000")
    print("Frontend will run on http://localhost:5173")
    print("Press Ctrl+C to stop both servers")
    print("-" * 50)
    
    # Start backend in a separate thread
    backend_thread = threading.Thread(target=run_backend, daemon=True)
    backend_thread.start()
    
    # Give backend time to start
    time.sleep(3)
    
    # Start frontend in the main thread
    try:
        run_frontend()
    except KeyboardInterrupt:
        print("\nShutting down TipsterBot application...")
        sys.exit(0)

if __name__ == "__main__":
    main()
