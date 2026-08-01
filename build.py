import os
import subprocess
import sys

def build_executable():
    print("Building Clicky with PyInstaller...")
    
    # We use --noconsole to hide the terminal window in the final build.
    # --onefile creates a single .exe
    # We might need --hidden-import if PyInstaller misses anything
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "Clicky",
        "--onefile",
        "--noconsole",
        "--clean",
        "--hidden-import", "PIL",
        "--hidden-import", "mss",
        "--hidden-import", "pynput.keyboard._win32",
        "--hidden-import", "pynput.mouse._win32",
        "--add-data", ".env;.",
        "main.py"
    ]
    
    # Run PyInstaller
    subprocess.run(cmd, check=True)
    print("Build complete! Check the 'dist' folder for Clicky.exe")

if __name__ == "__main__":
    build_executable()
