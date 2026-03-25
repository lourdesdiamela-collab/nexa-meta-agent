"""Script para matar todos los procesos python.exe corriendo el bot."""
import subprocess
import sys
import time

print("Matando procesos python.exe...", flush=True)
result = subprocess.run(
    ["taskkill", "/F", "/IM", "python.exe", "/T"],
    capture_output=True,
    text=True
)
print("stdout:", result.stdout, flush=True)
print("stderr:", result.stderr, flush=True)
print("returncode:", result.returncode, flush=True)
time.sleep(2)
print("Listo.", flush=True)
