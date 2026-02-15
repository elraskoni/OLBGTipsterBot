#!/usr/bin/env python3
"""
Stop all background services for TipsterBot project.
This script terminates Python and Node.js processes that are likely
related to the TipsterBot application.
"""

import subprocess
import sys
import platform
import time


def run_command(command, shell=True):
    """Run a command and return the output."""
    try:
        result = subprocess.run(
            command, 
            shell=shell, 
            capture_output=True, 
            text=True, 
            check=False
        )
        return result.returncode, result.stdout, result.stderr
    except Exception as e:
        print(f"Error running command '{command}': {e}")
        return -1, "", str(e)


def stop_python_processes():
    """Stop all Python processes."""
    print("🔄 Stopping Python processes...")
    
    if platform.system() == "Windows":
        returncode, stdout, stderr = run_command("taskkill /f /im python.exe")
        if returncode == 0:
            print("✅ Python processes stopped successfully")
            if stdout.strip():
                print(f"   {stdout.strip()}")
        else:
            print("ℹ️  No Python processes were running")
    else:
        # For Unix-like systems
        returncode, stdout, stderr = run_command("pkill -f python")
        if returncode == 0:
            print("✅ Python processes stopped successfully")
        else:
            print("ℹ️  No Python processes were running")


def stop_node_processes():
    """Stop all Node.js processes."""
    print("🔄 Stopping Node.js processes...")
    
    if platform.system() == "Windows":
        returncode, stdout, stderr = run_command("taskkill /f /im node.exe")
        if returncode == 0:
            print("✅ Node.js processes stopped successfully")
            if stdout.strip():
                print(f"   {stdout.strip()}")
        else:
            print("ℹ️  No Node.js processes were running")
    else:
        # For Unix-like systems
        returncode, stdout, stderr = run_command("pkill -f node")
        if returncode == 0:
            print("✅ Node.js processes stopped successfully")
        else:
            print("ℹ️  No Node.js processes were running")


def stop_bun_processes():
    """Stop all Bun processes."""
    print("🔄 Stopping Bun processes...")
    
    if platform.system() == "Windows":
        returncode, stdout, stderr = run_command("taskkill /f /im bun.exe")
        if returncode == 0:
            print("✅ Bun processes stopped successfully")
            if stdout.strip():
                print(f"   {stdout.strip()}")
        else:
            print("ℹ️  No Bun processes were running")
    else:
        # For Unix-like systems
        returncode, stdout, stderr = run_command("pkill -f bun")
        if returncode == 0:
            print("✅ Bun processes stopped successfully")
        else:
            print("ℹ️  No Bun processes were running")


def check_running_processes():
    """Check what processes are currently running."""
    print("🔍 Checking for running processes...")
    
    if platform.system() == "Windows":
        returncode, stdout, stderr = run_command('tasklist | findstr /i "python node bun vite"')
    else:
        returncode, stdout, stderr = run_command('ps aux | grep -E "(python|node|bun|vite)" | grep -v grep')
    
    if returncode == 0 and stdout.strip():
        print("📋 Currently running processes:")
        for line in stdout.strip().split('\n'):
            if line.strip():
                print(f"   {line.strip()}")
        return True
    else:
        print("✅ No relevant processes found running")
        return False


def main():
    """Main function to stop all services."""
    print("🛑 TipsterBot Service Stopper")
    print("=" * 40)
    
    # Check what's running first
    processes_found = check_running_processes()
    
    if not processes_found:
        print("\n✅ All services are already stopped!")
        return
    
    print("\n🔄 Stopping all services...")
    print("-" * 30)
    
    # Stop all types of processes
    stop_python_processes()
    time.sleep(1)  # Small delay between operations
    
    stop_node_processes()
    time.sleep(1)
    
    stop_bun_processes()
    time.sleep(1)
    
    # Verify everything is stopped
    print("\n🔍 Verifying all services are stopped...")
    print("-" * 40)
    
    if platform.system() == "Windows":
        returncode, stdout, stderr = run_command('tasklist | findstr /i "python node bun vite"')
    else:
        returncode, stdout, stderr = run_command('ps aux | grep -E "(python|node|bun|vite)" | grep -v grep')
    
    if returncode == 0 and stdout.strip():
        print("⚠️  Some processes may still be running:")
        for line in stdout.strip().split('\n'):
            if line.strip():
                print(f"   {line.strip()}")
    else:
        print("✅ All services have been successfully stopped!")
    
    print("\n🎉 Service stopping complete!")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ An error occurred: {e}")
        sys.exit(1)
