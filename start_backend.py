"""
Start backend server only.
"""

import subprocess
import sys
import os
from pathlib import Path

def main():
    """Start the FastAPI backend server."""
    backend_dir = Path("src/app/backend")
    
    if not backend_dir.exists():
        print(f"Backend directory not found: {backend_dir.absolute()}")
        print("Please run this script from the project root directory.")
        return
    
    os.chdir(backend_dir)
    
    print("Starting TipsterBot backend server...")
    print("Backend will run on http://localhost:8000")
    print("Press Ctrl+C to stop the server")
    print("-" * 50)
    
    try:
        subprocess.run([sys.executable, "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--reload"], check=True)
    except KeyboardInterrupt:
        print("\nBackend server stopped.")
    except Exception as e:
        print(f"Error starting backend server: {e}")

if __name__ == "__main__":
    main()
