"""
Start frontend server only.
"""

import subprocess
import os
from pathlib import Path

def main():
    """Start the React frontend development server."""
    frontend_dir = Path("src/app/frontend")
    
    if not frontend_dir.exists():
        print(f"Frontend directory not found: {frontend_dir.absolute()}")
        print("Please run this script from the project root directory.")
        return
    
    os.chdir(frontend_dir)
    
    print("Starting TipsterBot frontend server...")
    print("Frontend will run on http://localhost:5173")
    print("Press Ctrl+C to stop the server")
    print("-" * 50)
    
    try:
        subprocess.run(["npm", "run", "dev"], check=True)
    except KeyboardInterrupt:
        print("\nFrontend server stopped.")
    except Exception as e:
        print(f"Error starting frontend server: {e}")

if __name__ == "__main__":
    main()
