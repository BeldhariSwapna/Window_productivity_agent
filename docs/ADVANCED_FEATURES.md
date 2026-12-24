# Advanced features

Added on top of the original WPA (voice, wake word, apps/files/system tools,
SQLite + ChromaDB memory, system tray). Each feature is a small module in
`src/wpa/features/`, exposed to the agent as a tool in
`src/wpa/agent/tools/advanced_tools.py`, listed in the intent classifier's
tool catalogue, and gated by WPA's confirmation flow (`RISKY_TOOLS` in
`tool_router.py`) because each one edits, clicks, submits, or rewrites code.

| Capability | Module | Tool | How it works |
|---|---|---|---|
| Edit documents inside Word | `features/word_editor.py` | `edit_word_document`, `edit_open_word` | `.docx` edited directly with python-docx (read / append / heading / find-replace, timestamped backup first). A document already open in Word is edited live via COM (`pywin32`) and left unsaved for review. |
| Operate any application interface | `features/ui_operator.py` | `operate_app_ui` | UI Automation via pywinauto: focus a window, list its controls, click a control by its visible label, type text, press keys. No blind x/y clicking; destructive key chords (Alt+F4, Ctrl+W, Shift+Delete) are blocked. |
| Complete online job applications | `features/job_applications.py` | `apply_for_job` | Playwright opens the form in a visible browser and fills fields from a local `profile.json` (copy `profile.example.json`; the real file is git-ignored). Unknown fields are reported, never guessed. CAPTCHA/login walls stop the run for the user. Fills only by default — submission needs `submit=True` plus WPA confirmation. |
| Debug and fix code automatically | `features/code_debugger.py` | `debug_code` | Runs the test command, sends the error + relevant files to the local Ollama model, applies its corrected files, re-runs (max 3 attempts). Writes stay inside the project; if still failing, originals are restored. |
| Multi-agent collaboration | `features/multi_agent.py` | `plan_multi_agent_task` | A supervisor splits a compound goal into steps and routes each to a specialist (document / desktop / job / coder / general). Steps share a blackboard of results and run through WPA's existing executor, so safety rules stay in one place. |

## Setup (Windows)

```powershell
pip install -r requirements.txt
playwright install chromium   # one-time, for job applications
copy profile.example.json profile.json   # then fill in your details
```

Ollama must be running with your model pulled (`ollama pull qwen2.5:7b`)
for intent classification and code fixing.

## Example commands

- "Append 'Meeting moved to Friday' to C:/Users/me/Documents/notes.docx"
- "In my Word document, replace 'Draft' with 'Final'"
- "Click the Save button in Notepad" / "List the controls in the Settings window"
- "Apply for the job at <url>" → fills the form, waits for your review
- "Debug the code in C:/Users/me/projects/my-app"
- "Edit my resume document and then apply for this job" → planned across agents

## Tests

```powershell
python -m unittest tests.test_advanced_features -v
```

These cover Word editing with backups, UI action validation, job field
mapping, the fix-and-rerun loop (including restore-on-failure), and
multi-agent routing — without needing Windows, Ollama, or a browser.

## Honest limits

- Live Word/COM and pywinauto only work on Windows with the apps installed;
  `.docx` file editing works anywhere.
- Job sites vary: some forms use custom widgets Playwright cannot fill, and
  sites that forbid automation in their terms should be filled manually.
  The agent stops at CAPTCHAs and logins instead of bypassing them.
- Auto-fixing is only as good as the local model and the test command you
  give it. Give it a real test suite; "it runs" is not "it is correct".
- UI Automation sees standard controls. Games, canvas apps, and some
  Electron apps expose few controls — those need screenshot/OCR fallback,
  which is future work.
