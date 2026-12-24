"""LangChain tool wrappers for the advanced features in wpa.features."""

from langchain_core.tools import tool

from ...features.code_debugger import debug_and_fix
from ...features.job_applications import fill_job_application
from ...features.multi_agent import plan_task
from ...features.ui_operator import UIAction, operate_ui
from ...features.word_editor import (
    append_to_word,
    edit_open_word_document,
    read_word_document,
    replace_in_word,
)


@tool
def edit_word_document(file_path: str = "", action: str = "read", text: str = "", find: str = "") -> str:
    """Edit a .docx Word document. action: 'read', 'append' (uses text),
    'heading' (uses text), or 'replace' (find -> text). A backup is kept."""
    try:
        if action == "read":
            return read_word_document(file_path)
        if action == "append":
            return str(append_to_word(file_path, text))
        if action == "heading":
            return str(append_to_word(file_path, text, style="Heading 1"))
        if action == "replace":
            return str(replace_in_word(file_path, find, text))
        return f"Unknown action '{action}'. Use read, append, heading or replace."
    except Exception as exc:
        return f"Word edit failed: {exc}"


@tool
def edit_open_word(text: str = "", action: str = "append") -> str:
    """Type into the document currently open in Microsoft Word.
    action: 'append' (end of document) or 'insert' (at cursor). Does not save."""
    try:
        return edit_open_word_document(text, action)
    except Exception as exc:
        return f"Live Word edit failed: {exc}"


@tool
def operate_app_ui(
    action: str = "list_controls",
    window_title: str = "",
    control_text: str = "",
    control_type: str = "",
    text: str = "",
    keys: str = "",
) -> str:
    """Operate any application window. action: 'focus_window', 'click'
    (window_title + control_text label), 'list_controls', 'type_text'
    (text), or 'press_keys' (keys like '{ENTER}' or '^s')."""
    # Small models often choose 'click' without a label when the user only
    # asked to see the controls; listing them is the safe, useful fallback.
    if action == "click" and not control_text:
        action = "list_controls"
    if action == "type_text" and not text:
        action = "list_controls"
    if action == "press_keys" and not keys:
        action = "list_controls"
    result = operate_ui(
        UIAction(action, window_title, control_text, control_type, text, keys)
    )
    if result.controls:
        return result.message + "\n" + "\n".join(result.controls)
    return result.message


@tool
def apply_for_job(url: str = "", profile_path: str = "profile.json", submit: bool = False) -> str:
    """Fill an online job application from the local candidate profile.
    submit=False (default) fills only, for review; submit=True also submits."""
    from pathlib import Path as _Path
    if not _Path(profile_path).exists():
        profile_path = "profile.json"
    try:
        return fill_job_application(url, profile_path, submit=submit)
    except Exception as exc:
        return f"Job application failed: {exc}"


@tool
def debug_code(project_dir: str = ".", command: str = "python -m pytest -q") -> str:
    """Run a project's tests/command, automatically fix failures with the
    local LLM, and re-run. Restores original files if the fix does not work."""
    return str(debug_and_fix(project_dir, command))


@tool
def plan_multi_agent_task(goal: str = "", task: str = "") -> str:
    """Break a compound goal into steps and show which specialist agent
    (document, desktop, job, coder, general) owns each step.
    Pass the full request as goal (task is accepted as an alias, since
    small local models sometimes choose that name)."""
    text = (goal or task).strip()
    if not text:
        return "Tell me the goal to plan, e.g. 'edit my Word document and then apply for a job'."
    return plan_task(text).summary()
