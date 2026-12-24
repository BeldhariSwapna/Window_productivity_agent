"""Double-click launcher: starts WPA voice mode, fully offline.
Sets offline env so Whisper/HF never tries the network (models are
already downloaded), starts Ollama if needed, then runs WPA."""
import os, subprocess, sys, time, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

def ollama_up():
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2)
        return True
    except Exception:
        return False

if not ollama_up():
    exe = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
    if os.path.exists(exe):
        subprocess.Popen([exe, "serve"], creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(30):
            if ollama_up():
                break
            time.sleep(1)

sys.path.insert(0, BASE)
sys.argv = [sys.argv[0]]
from src.wpa.main import main
main()
