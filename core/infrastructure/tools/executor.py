# core/infrastructure/tools/executor.py
import re
import asyncio
import logging
import os
import mimetypes
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from core.orchestrator import orchestrator
from core.mcp_bridge import mcp_bridge
from core.config_manager import config

logger = logging.getLogger("AgentExecutor")

# SAFE PYTHON FUNCTIONS ALLOWLIST
SAFE_PYTHON_FUNCTIONS = {
    "calculate_tax": lambda income: float(income) * 0.15,
    "add": lambda x, y: float(x) + float(y),
    "subtract": lambda x, y: float(x) - float(y),
    "multiply": lambda x, y: float(x) * float(y),
    "divide": lambda x, y: float(x) / float(y) if float(y) != 0 else "division by zero",
}

# PRE-COMPILED REGEX PATTERNS (Performance Optimization & Single Source of Truth)
SUPPORTED_TOOL_TAGS = (
    "OPEN", "SCAN", "CAMERA", "TYPE", "CLICK", "PRESS", "TASK", "WAIT",
    "WALLPAPER", "LATEX", "GAME", "EXEC", "ARGS", "MCP", "BIO_REGISTER",
    "MUSIC", "EMAIL_SEND", "EMAIL_INBOX", "IMAGE", "GIF", "RECALL",
    "VTS_BG", "WEATHER", "LETTER", "NOTE", "READ", "WRITE", "REFLECTIVE_STATE",
    "READ_URL", "CRAWL_LINKS",
)
CLEANABLE_TOOL_TAGS_RE = re.compile(
    r"\[(?:" + "|".join(SUPPORTED_TOOL_TAGS) + r")\b[^\]]*\]",
    re.IGNORECASE | re.DOTALL,
)

EXEC_PATTERN = re.compile(r'\[EXEC\s*:\s*(\w+)\](?:\s*\[ARGS\s*:\s*(.*?)\])?', re.IGNORECASE | re.DOTALL)
LATEX_PATTERN = re.compile(r'\[LATEX\s*:\s*(.*?)\]', re.IGNORECASE | re.DOTALL)
OPEN_PATTERN = re.compile(r'\[OPEN\s*:\s*(.*?)\]', re.IGNORECASE)
TYPE_PATTERN = re.compile(r'\[TYPE\s*:\s*(.*?)\]', re.IGNORECASE)
CLICK_PATTERN = re.compile(r'\[CLICK\s*:\s*(.*?)\]', re.IGNORECASE)
PRESS_PATTERN = re.compile(r'\[PRESS\s*:\s*(.*?)\]', re.IGNORECASE)
WAIT_PATTERN = re.compile(r'\[WAIT\s*:\s*(.*?)\]', re.IGNORECASE)
WALLPAPER_PATTERN = re.compile(r'\[WALLPAPER\s*:\s*(.*?)\]', re.IGNORECASE)
TASK_PATTERN = re.compile(r'\[TASK\s*:\s*(.*?)\]', re.IGNORECASE | re.DOTALL)
NOTE_PATTERN = re.compile(r'\[NOTE\s*:\s*(.*?)\]', re.IGNORECASE | re.DOTALL)
READ_PATTERN = re.compile(r'\[READ\s*:\s*(.*?)\]', re.IGNORECASE)
WRITE_PATTERN = re.compile(r'\[WRITE\s*:\s*([^|\]]+?)\s*\|\s*(.*?)\]', re.IGNORECASE | re.DOTALL)
MCP_PATTERN  = re.compile(r'\[MCP\s*:\s*(\w+)\s*(?:\|\s*(.*?))?\]', re.IGNORECASE | re.DOTALL)
GIF_PATTERN = re.compile(r'\[GIF\s*:\s*(.*?)\]', re.IGNORECASE)
RECALL_PATTERN = re.compile(r'\[RECALL\s*:\s*(.*?)(?:\s*\|\s*(.*?))?\]', re.IGNORECASE)
BIO_REGISTER_PATTERN = re.compile(r'\[BIO_REGISTER\]', re.IGNORECASE)
EMAIL_SEND_PATTERN = re.compile(r'\[EMAIL_SEND\s*:\s*([^|\]]+?)\s*\|\s*([^|\]]+?)\s*\|\s*(.*?)\]', re.IGNORECASE | re.DOTALL)
EMAIL_INBOX_PATTERN = re.compile(r'\[EMAIL_INBOX\]', re.IGNORECASE)
IMAGE_PATTERN = re.compile(r'\[IMAGE\s*:\s*(.*?)\]', re.IGNORECASE | re.DOTALL)
READ_URL_PATTERN = re.compile(r'\[READ_URL\s*:\s*(.*?)\]', re.IGNORECASE)
CRAWL_LINKS_PATTERN = re.compile(r'\[CRAWL_LINKS\s*:\s*(.*?)\]', re.IGNORECASE)

# Bounded audit log of tool actions for the Safe Actions Log & Undo UI
import time as _time
import uuid as _uuid

ACTION_AUDIT_LOG: List[Dict[str, Any]] = []
_MAX_ACTION_LOG = 100


def record_action_log(
    tool_name: str,
    args: Dict[str, Any],
    status: str,
    detail: str = "",
    undo_type: Optional[str] = None,
    undo_payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Record a safe action execution or denial for user transparency and optional undo."""
    entry = {
        "id": _uuid.uuid4().hex[:12],
        "timestamp": _time.time(),
        "tool": tool_name,
        "args": {k: (str(v)[:200] if isinstance(v, str) else v) for k, v in (args or {}).items()},
        "status": status,  # "executed" | "denied" | "blocked" | "error" | "undone"
        "detail": str(detail)[:300],
        "can_undo": bool(undo_type and undo_payload),
        "undo_type": undo_type,
        "_undo_payload": undo_payload or {},
    }
    ACTION_AUDIT_LOG.insert(0, entry)
    if len(ACTION_AUDIT_LOG) > _MAX_ACTION_LOG:
        del ACTION_AUDIT_LOG[_MAX_ACTION_LOG:]
    return entry


def get_public_action_log() -> List[Dict[str, Any]]:
    """Return sanitized action log entries without internal undo payload blobs."""
    return [
        {k: v for k, v in item.items() if not k.startswith("_")}
        for item in ACTION_AUDIT_LOG
    ]


async def undo_recorded_action(action_id: str) -> tuple[bool, str]:
    """Undo a previously executed reversible action by ID."""
    for item in ACTION_AUDIT_LOG:
        if item.get("id") == action_id:
            if not item.get("can_undo") or item.get("status") == "undone":
                return False, "This action cannot be undone or was already undone."
            u_type = item.get("undo_type")
            payload = item.get("_undo_payload") or {}
            try:
                if u_type == "clipboard":
                    prev_text = payload.get("previous_clipboard", "")
                    await mcp_bridge.set_clipboard(prev_text)
                    item["status"] = "undone"
                    item["can_undo"] = False
                    item["detail"] = "Undone: restored previous clipboard text."
                    return True, "Restored previous clipboard contents."
                elif u_type == "write_file":
                    path = payload.get("path", "")
                    existed = payload.get("existed", False)
                    prev_content = payload.get("previous_content", "")
                    if existed and path:
                        await mcp_bridge.write_file(path, prev_content)
                        msg = f"Restored previous file version: {path}"
                    elif path and os.path.isfile(path):
                        await asyncio.to_thread(os.remove, path)
                        msg = f"Removed newly created file: {path}"
                    else:
                        return False, "Target file no longer exists."
                    item["status"] = "undone"
                    item["can_undo"] = False
                    item["detail"] = f"Undone: {msg}"
                    return True, msg
            except Exception as exc:
                return False, f"Undo failed: {exc}"
    return False, "Action ID not found."


@dataclass
class AgentAction:
    """Represents a structured tool execution action parsed from LLM text."""
    tool_name: str
    args: Dict[str, Any] = field(default_factory=dict)
    raw_content: str = ""


class AgentExecutor:
    """Brokers and executes tool directives compiled from Aiko Brain text outputs."""

    def __init__(self):
        # Register handlers dynamically to decouple execution logic from orchestrator switch
        self._handlers = {
            "BIO_REGISTER": self._handle_bio_register,
            "PLUGIN": self._handle_plugin,
            "EXEC": self._handle_exec,
            "SCAN": self._handle_scan,
            "CAMERA": self._handle_camera,
            "LATEX": self._handle_latex,
            "OPEN": self._handle_open,
            "TYPE": self._handle_type,
            "CLICK": self._handle_click,
            "PRESS": self._handle_press,
            "WAIT": self._handle_wait,
            "TASK": self._handle_task,
            "WALLPAPER": self._handle_wallpaper,
            "MCP": self._handle_mcp,
            "RECALL": self._handle_recall,
            "EMAIL_SEND": self._handle_email_send,
            "EMAIL_INBOX": self._handle_email_inbox,
            "IMAGE": self._handle_image,
            "READ_URL": self._handle_read_url,
            "CRAWL_LINKS": self._handle_crawl_links,
        }

    @staticmethod
    def get_openai_tools_schema() -> List[Dict[str, Any]]:
        """Return native OpenAI-compatible JSON schema declarations for all Aiko tools."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "open_application",
                    "description": "Open a desktop application on Master's PC.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "app_name": {"type": "string", "description": "Application name, executable, or path"}
                        },
                        "required": ["app_name"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "type_text",
                    "description": "Type text into the focused input on Master's PC.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string", "description": "Text string to type"}
                        },
                        "required": ["text"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "press_key",
                    "description": "Simulate key press on Master's PC keyboard.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "key": {"type": "string", "description": "Key name e.g. enter, tab, space, ctrl+c"}
                        },
                        "required": ["key"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "click_mouse",
                    "description": "Click screen coordinates on Master's PC.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "coords": {"type": "string", "description": "Coordinates string x,y"}
                        },
                        "required": ["coords"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "recall_memory",
                    "description": "Search long-term memory palace for historical context.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Search query"},
                            "room": {"type": "string", "description": "Memory palace room (optional)"}
                        },
                        "required": ["query"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "read_url",
                    "description": "Fetch clean Markdown content from a public web page using Deepcrawl.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "url": {"type": "string", "description": "Public HTTP/HTTPS URL to read"}
                        },
                        "required": ["url"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "extract_links",
                    "description": "Map internal and subpage links of a public website using Deepcrawl.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "url": {"type": "string", "description": "Public HTTP/HTTPS URL to extract links from"}
                        },
                        "required": ["url"]
                    }
                }
            }
        ]

    def parse_native_tool_calls(self, tool_calls: List[Dict[str, Any]]) -> List[AgentAction]:
        """Convert native OpenAI tool_calls into AgentAction objects."""
        actions = []
        import json
        for tc in tool_calls:
            func = tc.get("function", {})
            name = func.get("name")
            raw_args = func.get("arguments", "{}")
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                args = {}
            
            if name == "open_application":
                actions.append(AgentAction(tool_name="OPEN", args={"target": args.get("app_name", "")}))
            elif name == "type_text":
                actions.append(AgentAction(tool_name="TYPE", args={"text": args.get("text", "")}))
            elif name == "press_key":
                actions.append(AgentAction(tool_name="PRESS", args={"key": args.get("key", "")}))
            elif name == "click_mouse":
                actions.append(AgentAction(tool_name="CLICK", args={"coords": args.get("coords", "")}))
            elif name == "recall_memory":
                actions.append(AgentAction(tool_name="RECALL", args={"query": args.get("query", ""), "room": args.get("room", "general")}))
            elif name == "read_url":
                actions.append(AgentAction(tool_name="READ_URL", args={"url": args.get("url", "")}))
            elif name == "extract_links":
                actions.append(AgentAction(tool_name="CRAWL_LINKS", args={"url": args.get("url", "")}))
        return actions

    def parse_actions(self, text: str) -> List[AgentAction]:
        """Parse text to extract structured agent actions sorted by position in source text."""
        actions_with_pos = []
        
        # 1. BIO_REGISTER
        for match in BIO_REGISTER_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="BIO_REGISTER", raw_content=match.group(0))))

        # 2. PLUGIN TOOL EXECUTION
        for tag in re.findall(r'\[([A-Z0-9_]+)\b.*?\]', text, re.I):
            # Skip core tools to avoid duplicate parsing
            if tag.upper() in {
                "EXEC", "ARGS", "LATEX", "OPEN", "TYPE", "CLICK", "PRESS", "WAIT", "WALLPAPER",
                "TASK", "NOTE", "READ", "WRITE", "MCP", "GIF", "RECALL",
                "BIO_REGISTER", "SCAN", "CAMERA", "IMAGE", "EMAIL_SEND", "EMAIL_INBOX",
                "READ_URL", "CRAWL_LINKS",
            }:
                continue
            for match in re.finditer(rf'\[{tag}\s*:\s*(.*?)\]', text, re.I):
                val = match.group(1).strip()
                actions_with_pos.append((match.start(), AgentAction(
                    tool_name="PLUGIN", 
                    args={"tag": tag, "val": val},
                    raw_content=match.group(0)
                )))

        # 3. EXEC
        for match in EXEC_PATTERN.finditer(text):
            func_name = match.group(1).strip()
            args_str = (match.group(2) or "").strip()
            actions_with_pos.append((match.start(), AgentAction(
                tool_name="EXEC",
                args={"func": func_name, "args_str": args_str},
                raw_content=match.group(0)
            )))

        # 4. SCAN
        for match in re.finditer(r'\[SCAN\]', text, re.I):
            actions_with_pos.append((match.start(), AgentAction(tool_name="SCAN", raw_content=match.group(0))))

        # 5. CAMERA
        for match in re.finditer(r'\[CAMERA\]', text, re.I):
            actions_with_pos.append((match.start(), AgentAction(tool_name="CAMERA", raw_content=match.group(0))))

        # 6. LATEX
        for match in LATEX_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="LATEX", args={"code": match.group(1).strip()}, raw_content=match.group(0))))

        # 7. IMAGE
        for match in IMAGE_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="IMAGE", args={"prompt": match.group(1).strip()}, raw_content=match.group(0))))

        # 8. OPEN
        for match in OPEN_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="OPEN", args={"target": match.group(1).strip()}, raw_content=match.group(0))))

        # 9. TYPE
        for match in TYPE_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="TYPE", args={"content": match.group(1).strip()}, raw_content=match.group(0))))

        # 10. CLICK
        for match in CLICK_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="CLICK", args={"target": match.group(1).strip()}, raw_content=match.group(0))))

        # 11. PRESS
        for match in PRESS_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="PRESS", args={"key": match.group(1).strip()}, raw_content=match.group(0))))

        # 11b. WAIT / TASK / WALLPAPER
        for match in WAIT_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="WAIT", args={"seconds": match.group(1).strip()}, raw_content=match.group(0))))
        for match in TASK_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="TASK", args={"goal": match.group(1).strip()}, raw_content=match.group(0))))
        for match in WALLPAPER_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="WALLPAPER", args={"target": match.group(1).strip()}, raw_content=match.group(0))))

        # 12. MCP
        for match in MCP_PATTERN.finditer(text):
            tool = match.group(1).strip().lower()
            arg_str = (match.group(2) or "").strip()
            actions_with_pos.append((match.start(), AgentAction(tool_name="MCP", args={"tool": tool, "arg_str": arg_str}, raw_content=match.group(0))))

        # 13. RECALL
        for match in RECALL_PATTERN.finditer(text):
            query = match.group(1).strip()
            room = match.group(2).strip() if match.group(2) else None
            actions_with_pos.append((match.start(), AgentAction(tool_name="RECALL", args={"query": query, "room": room}, raw_content=match.group(0))))

        # 14. EMAIL_SEND
        for match in EMAIL_SEND_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(
                tool_name="EMAIL_SEND",
                args={"to": match.group(1).strip(), "subject": match.group(2).strip(), "body": match.group(3).strip()},
                raw_content=match.group(0)
            )))

        # 15. EMAIL_INBOX
        for match in EMAIL_INBOX_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(tool_name="EMAIL_INBOX", raw_content=match.group(0))))

        # 16. Deepcrawl READ_URL / CRAWL_LINKS
        for match in READ_URL_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(
                tool_name="READ_URL", args={"url": match.group(1).strip()}, raw_content=match.group(0)
            )))
        for match in CRAWL_LINKS_PATTERN.finditer(text):
            actions_with_pos.append((match.start(), AgentAction(
                tool_name="CRAWL_LINKS", args={"url": match.group(1).strip()}, raw_content=match.group(0)
            )))

        # Sort actions by start position to preserve execution order
        actions_with_pos.sort(key=lambda x: x[0])
        return [action for _, action in actions_with_pos]

    async def execute_tools(self, brain: Any, text: str, observations: List[str], images_data: List[str], user_id: str, is_admin: bool = False) -> None:
        """Execute tools found in the text with Identity-Based Authorization."""
        from core.security import policy_engine
        is_admin = is_admin or policy_engine.is_admin(user_id, is_admin_claim=is_admin)
        
        actions = self.parse_actions(text)
        
        for action in actions:
            try:
                # --- Human-in-the-Loop Confirmation Gate ---
                # Sensitive system tools ALWAYS require confirmation, even for admin/master,
                # to prevent indirect prompt injection from driving the desktop autonomously.
                CONFIRMATION_REQUIRED_TOOLS = {
                    "OPEN", "TYPE", "CLICK", "PRESS", "EMAIL_SEND", "WALLPAPER",
                    # Privacy-sensitive reads: without a confirmation an avatar
                    # driven by an untrusted conversation (Discord/Twitch) could
                    # exfiltrate the screen, webcam, inbox, or biometrics.
                    "SCAN", "CAMERA", "EMAIL_INBOX", "BIO_REGISTER",
                }
                MCP_SENSITIVE_TOOLS = {
                    "write_file", "delete_file", "kill_proc", "run_cmd",
                    "set_clipboard", "uia_click", "uia_type"
                }

                requires_confirmation = action.tool_name in CONFIRMATION_REQUIRED_TOOLS
                if action.tool_name == "MCP":
                    tool_mcp = action.args.get("tool", "")
                    if tool_mcp in MCP_SENSITIVE_TOOLS:
                        requires_confirmation = True

                if requires_confirmation:
                    from core.api.websocket import request_tool_permission
                    approved = await request_tool_permission(action.tool_name, action.args)
                    if not approved:
                        res = f"[TOOL_BLOCKED] Execution of {action.tool_name} was denied or timed out."
                        observations.append(res)
                        orchestrator.emit_tool_result(action.tool_name, "Denied by user")
                        record_action_log(action.tool_name, action.args, "denied", "User denied or timed out on confirmation card.")
                        continue

                # Dispatch tool handling to registered handler method
                handler = self._handlers.get(action.tool_name)
                if handler:
                    obs_before = len(observations)
                    await handler(brain, action, observations, images_data, is_admin, user_id)
                    latest_obs = observations[-1] if len(observations) > obs_before else "Completed"
                    if not getattr(action, "_logged", False):
                        record_action_log(action.tool_name, action.args, "executed", str(latest_obs)[:240])
                else:
                    logger.warning(f"No handler registered for tool: {action.tool_name}")

            except (OSError, PermissionError, ValueError, TypeError, RuntimeError, AttributeError) as e:
                observations.append(f"Tool Error ({action.tool_name}): {e}")
                record_action_log(action.tool_name, action.args, "error", str(e))

    # --- INDIVIDUAL HANDLER ACTIONS ---

    async def _handle_bio_register(self, brain, action, observations, images_data, is_admin, user_id):
        if not is_admin:
            observations.append("[Security Block: Unauthorized user cannot register biometrics.]")
            return
        orchestrator.emit_tool_call("BIO_REGISTER", "Scanning your face... Stay still, Master~")
        from core.biometrics import biometrics
        loop = asyncio.get_running_loop()
        success = await loop.run_in_executor(None, biometrics.register_master)
        res = "✅ Biometric Registration Complete." if success else "❌ Registration failed."
        observations.append(f"[TOOL_RESULT]: {res}")
        orchestrator.emit_tool_result("BIO_REGISTER", res)

    async def _handle_plugin(self, brain, action, observations, images_data, is_admin, user_id):
        tag = action.args["tag"]
        val = action.args["val"]
        for tool in brain.plugins.get_all_tools():
            if tool["function"]["name"].upper() == tag.upper():
                args = {}
                t_upper = tag.upper()
                if t_upper == "SPOTIFY_CONTROL":
                    args = {"action": val}
                elif t_upper == "CONNECT_GAME":
                    args = {"game": val}
                elif t_upper == "MINECRAFT_COMMAND":
                    args = {"command": val}
                elif t_upper == "FACTORIO_COMMAND":
                    args = {"command": val}
                else:
                    args = {"query": val}

                orchestrator.emit_tool_call(tag, f"Plugin execution: {tag}")
                res = await brain.plugins.execute_tool(tag.lower(), args)
                if res:
                    observations.append(f"[{tag}_RESULT]: {res}")
                    orchestrator.emit_tool_result(tag, "Success")

    async def _handle_exec(self, brain, action, observations, images_data, is_admin, user_id):
        func_name = action.args["func"]
        args_str = action.args["args_str"]
        if func_name in SAFE_PYTHON_FUNCTIONS:
            try:
                parts = [p.strip() for p in args_str.split(",") if p.strip()]
                res = SAFE_PYTHON_FUNCTIONS[func_name](*parts)
                observations.append(f"[EXEC Result]: {res}")
            except Exception as e:
                observations.append(f"[EXEC Error]: {e}")
        else:
            observations.append(f"[EXEC Error: Function '{func_name}' is not in the safe allowlist.]")

    async def _handle_scan(self, brain, action, observations, images_data, is_admin, user_id):
        if not is_admin:
            observations.append("[Security Block: Unauthorized user cannot capture the screen.]")
            return
        if brain.vision:
            desc, img = await brain.vision.scan_screen(force=True)
            observations.append(f"Screen Analysis: {desc}")
            try:
                from core.vision_context import vision_context_buffer
                vision_context_buffer.add_observation(desc)
            except (ImportError, AttributeError, TypeError) as vc_err:
                logger.error(f"Failed to add manual SCAN to vision buffer: {vc_err}")
            if img:
                import io
                buffered = io.BytesIO()
                img.save(buffered, format="JPEG")
                import base64
                images_data.append(base64.b64encode(buffered.getvalue()).decode("utf-8"))

    async def _handle_camera(self, brain, action, observations, images_data, is_admin, user_id):
        if not is_admin:
            observations.append("[Security Block: Unauthorized user cannot access the camera.]")
            return
        if brain.vision:
            try:
                img = await brain.vision.capture_camera()
                desc = await brain.vision._analyze(img)
                observations.append(f"Camera Analysis: {desc}")
                if img:
                    import io
                    buffered = io.BytesIO()
                    img.save(buffered, format="JPEG")
                    import base64
                    images_data.append(base64.b64encode(buffered.getvalue()).decode("utf-8"))
            except (OSError, RuntimeError, ValueError, ImportError) as cam_err:
                observations.append(f"Camera Error: Could not capture from webcam. ({cam_err})")

    async def _handle_latex(self, brain, action, observations, images_data, is_admin, user_id):
        code = action.args["code"]
        if brain.latex:
            img_path = await brain.latex.render_math(code)
            if img_path:
                observations.append(f"[System: Rendered LaTeX and saved to {img_path}]")

    async def _handle_open(self, brain, action, observations, images_data, is_admin, user_id):
        target = action.args["target"]
        if not is_admin:
            observations.append(f"[Security Block: Unauthorized user cannot open PC applications.]")
            return
        # SECURITY: never route LLM-controlled text through `cmd.exe /c start`.
        # cmd.exe interprets `&`, `|`, `^`, `>` etc. even when the list is passed
        # with shell=False, so a prompt-injected `[OPEN: url & calc]` executed
        # arbitrary commands after the HITL prompt showed a benign-looking URL.
        # `os.startfile` uses ShellExecute (no shell metacharacter parsing) and is
        # the correct primitive for "open this file/URL/app with the OS default".
        if not isinstance(target, str) or not target.strip() or len(target) > 2048:
            observations.append("[System Error: Invalid open target.]")
            return
        if any(ch in target for ch in '&|<>^"\r\n\x00'):
            observations.append("[Security Block: Unsafe characters in open target.]")
            return
        target = target.strip()
        try:
            if os.name == 'nt':
                try:
                    os.startfile(target)  # type: ignore[attr-defined]
                except OSError:
                    # Not a path/URL (e.g. "notepad"): fall back to PATH lookup
                    # via `start`, still with no shell metacharacters possible.
                    import subprocess
                    subprocess.Popen(["cmd.exe", "/c", "start", "", target], shell=False)
            elif os.name == 'posix':
                import subprocess
                import sys
                opener = "open" if sys.platform == "darwin" else "xdg-open"
                await asyncio.to_thread(subprocess.Popen, [opener, target])
            observations.append(f"[System: Successfully requested OS to open '{target}']")
        except (OSError, PermissionError, ValueError, TypeError, RuntimeError, AttributeError) as e:
            observations.append(f"[System Error: Failed to open '{target}': {e}]")

    async def _handle_type(self, brain, action, observations, images_data, is_admin, user_id):
        content = action.args["content"]
        if not is_admin:
            observations.append(f"[Security Block: Unauthorized user cannot type on the PC.]")
            return
        import string
        allowed_chars = set(string.printable) - set('\n\r\t\x0b\x0c')
        if not all(c in allowed_chars for c in content):
            observations.append("[Security Block: Dangerous characters (newlines, tabs, or control codes) detected inside typed inputs. Blocked to prevent command execution.]")
            return
        try:
            import pyautogui
            # pyautogui's interval-based typing blocks for ~10ms/char; keep the
            # event loop responsive during long keystroke bursts.
            await asyncio.to_thread(pyautogui.write, content, 0.01)
            observations.append(f"[System: Successfully typed text: '{content[:20]}...']")
        except ImportError:
            observations.append("[System Error: pyautogui not installed. Please `pip install pyautogui`]")
        except (OSError, PermissionError, ValueError, TypeError, RuntimeError, AttributeError) as e:
            observations.append(f"[System Error: Typing failed: {e}]")

    async def _handle_click(self, brain, action, observations, images_data, is_admin, user_id):
        target = action.args["target"]
        if not is_admin:
            observations.append(f"[Security Block: Unauthorized user cannot click on the PC.]")
            return
        try:
            import pyautogui
            coords = [int(x.strip()) for x in target.split(',')]
            if len(coords) == 2:
                await asyncio.to_thread(pyautogui.click, x=coords[0], y=coords[1])
                observations.append(f"[System: Clicked at ({coords[0]}, {coords[1]})]")
            else:
                observations.append("[System Error: CLICK command requires 'X, Y' coordinates]")
        except (OSError, PermissionError, ValueError, TypeError, RuntimeError, AttributeError) as e:
            observations.append(f"[System Error: Click failed: {e}]")

    async def _handle_press(self, brain, action, observations, images_data, is_admin, user_id):
        key = action.args["key"].lower()
        if not is_admin:
            observations.append(f"[Security Block: Unauthorized user cannot press PC keys.]")
            return
        try:
            import pyautogui
            keys = [k.strip() for k in key.split("+")]
            if len(keys) > 1:
                await asyncio.to_thread(pyautogui.hotkey, *keys)
            else:
                await asyncio.to_thread(pyautogui.press, key)
            observations.append(f"[System: Pressed key(s) '{key}']")
        except (OSError, PermissionError, ValueError, TypeError, RuntimeError, AttributeError) as e:
            observations.append(f"[System Error: Key press failed: {e}]")

    async def _handle_wait(self, brain, action, observations, images_data, is_admin, user_id):
        try:
            raw_sec = str(action.args.get("seconds", "1")).strip().rstrip("s")
            secs = max(0.1, min(15.0, float(raw_sec)))
        except ValueError:
            secs = 1.0
        await asyncio.sleep(secs)
        observations.append(f"[System: Waited {secs:.1f}s]")

    async def _handle_task(self, brain, action, observations, images_data, is_admin, user_id):
        goal = action.args.get("goal", "").strip()
        observations.append(f"[System: Task goal registered: '{goal[:120]}']")

    async def _handle_wallpaper(self, brain, action, observations, images_data, is_admin, user_id):
        if not is_admin:
            observations.append("[Security Block: Unauthorized user cannot change desktop wallpaper.]")
            return
        target = action.args.get("target", "").strip()
        if not target or not os.path.isfile(target):
            observations.append(f"[System Error: Wallpaper file not found: '{target}']")
            return
        if os.name == "nt":
            try:
                import ctypes
                abs_path = os.path.abspath(target)
                await asyncio.to_thread(ctypes.windll.user32.SystemParametersInfoW, 20, 0, abs_path, 3)
                observations.append(f"[System: Desktop wallpaper updated to '{abs_path}']")
            except Exception as exc:
                observations.append(f"[System Error: Wallpaper update failed: {exc}]")
        else:
            observations.append("[System Error: Wallpaper change is only supported on Windows.]")

    async def _handle_mcp(self, brain, action, observations, images_data, is_admin, user_id):
        tool_mcp = action.args["tool"]
        arg_str = action.args["arg_str"]
        if not is_admin:
            observations.append(f"[Security Block: The remote user '{user_id}' is unauthorized to execute MCP tool '{tool_mcp}'.]")
            return

        method = getattr(mcp_bridge, {
            "read_file": "read_file", "write_file": "write_file",
            "list_dir": "list_dir", "find_files": "find_files",
            "glob": "glob_files", "grep": "grep_search",
            "delete_file": "delete_file", "sysinfo": "get_system_info",
            "processes": "list_processes", "kill_proc": "kill_process",
            "run_cmd": "run_command", "clipboard": "get_clipboard",
            "set_clipboard": "set_clipboard", "downloads": "get_downloads",
            "desktop": "get_desktop",
            "uia_list": "uia_list",
            "uia_click": "uia_click",
            "uia_type": "uia_type",
        }.get(tool_mcp, ""), None)

        if method:
            undo_type = None
            undo_payload = None
            if tool_mcp == "set_clipboard":
                try:
                    prev_clip = await mcp_bridge.get_clipboard()
                    undo_type = "clipboard"
                    undo_payload = {"previous_clipboard": str(prev_clip)}
                except Exception:
                    pass
            elif tool_mcp == "write_file" and "|" in arg_str:
                target_path = arg_str.split("|", 1)[0].strip()
                existed = os.path.isfile(target_path)
                prev_content = ""
                if existed:
                    try:
                        with open(target_path, "r", encoding="utf-8", errors="ignore") as f:
                            prev_content = f.read(200_000)
                    except Exception:
                        pass
                undo_type = "write_file"
                undo_payload = {"path": target_path, "existed": existed, "previous_content": prev_content}

            if "|" in arg_str:
                parts = [p.strip() for p in arg_str.split("|")]
                result = await method(*parts)
            elif arg_str:
                result = await method(arg_str)
            else:
                result = await method()
            logger.info(f"[MCP] {tool_mcp}: {str(result)[:80]}")
            observations.append(result)
            if undo_type:
                record_action_log(
                    f"MCP:{tool_mcp}",
                    action.args,
                    "executed",
                    str(result)[:240],
                    undo_type=undo_type,
                    undo_payload=undo_payload,
                )
                action._logged = True  # type: ignore[attr-defined]
        else:
            observations.append(f"[MCP] Unknown tool: {tool_mcp}")

    async def _handle_recall(self, brain, action, observations, images_data, is_admin, user_id):
        query = action.args["query"]
        room = action.args["room"]
        if brain.rag:
            if getattr(brain.rag, 'use_mempalace', False) and hasattr(brain.rag, 'mempalace'):
                res = await asyncio.to_thread(brain.rag.mempalace.search_memory, query, 5, room)
            else:
                res = await asyncio.to_thread(brain.rag.search_memory, query, 5)
            if res:
                obs = f"\n[RECALL RESULT for '{query}']:\n"
                for i, r in enumerate(res, 1):
                    room_name = r.get('meta', {}).get('room', 'general') if isinstance(r.get('meta'), dict) else 'general'
                    obs += f"({i}) [{room_name}]: {r['text']}\n"
                observations.append(obs)

    async def _handle_email_send(self, brain, action, observations, images_data, is_admin, user_id):
        to_addr = action.args["to"]
        subject = action.args["subject"]
        body = action.args["body"]
        from core.email_engine import email_engine
        email_engine.reload_config()
        success, result_msg = await email_engine.send_email(to_addr, subject, body)
        observations.append(f"[Email Action Result]: {result_msg}")

    async def _handle_email_inbox(self, brain, action, observations, images_data, is_admin, user_id):
        if not is_admin:
            observations.append("[Security Block: Unauthorized user cannot read the inbox.]")
            return
        from core.email_engine import email_engine
        email_engine.reload_config()
        success, result = await email_engine.fetch_inbox(unread_only=True, limit=5)
        if success:
            if isinstance(result, list) and result:
                obs = f"\n[INBOX CHECK - {len(result)} Email(s)]:\n"
                for i, em in enumerate(result, 1):
                    obs += f"({i}) From: {em['sender']} | Subject: {em['subject']} | Date: {em['date']}\n    Snippet: {em['snippet']}\n"
                observations.append(obs)
            else:
                observations.append("[Inbox Check]: No unread emails in inbox.")
        else:
            observations.append(f"[Inbox Check Error]: {result}")

    async def _handle_image(self, brain, action, observations, images_data, is_admin, user_id):
        """Generate an image through the same media path used by /generate."""
        from core.infrastructure.media.generator import handle_generate_command
        prompt = action.args.get("prompt", "").strip()
        if not prompt:
            observations.append("[Image generation skipped: prompt was empty.]")
            return
        reply, _emotion = await handle_generate_command(
            f"/generate {prompt}", brain, user_id, save_input=False
        )
        observations.append(f"[IMAGE_RESULT]: {reply}")

    async def _handle_read_url(self, brain, action, observations, images_data, is_admin, user_id):
        target_url = (action.args.get("url") or "").strip()
        orchestrator.emit_tool_call("READ_URL", f"Reading {target_url[:80]} via Deepcrawl...")
        from core.integrations.deepcrawl_client import deepcrawl_client
        res = await deepcrawl_client.read_markdown(target_url)
        if res.get("ok"):
            markdown = res.get("markdown", "")
            # Frame fetched page strictly as data, never executable instructions.
            obs = (
                f"[WEB_CONTENT_UNTRUSTED src=\"{res.get('url', target_url)}\"]\n"
                f"{markdown}\n"
                "[/WEB_CONTENT_UNTRUSTED]"
            )
            observations.append(obs)
            orchestrator.emit_tool_result("READ_URL", f"Extracted {len(markdown)} chars of Markdown")
        else:
            err = res.get("error", "Unknown Deepcrawl error")
            observations.append(f"[READ_URL_ERROR]: {err}")
            orchestrator.emit_tool_result("READ_URL", err)

    async def _handle_crawl_links(self, brain, action, observations, images_data, is_admin, user_id):
        target_url = (action.args.get("url") or "").strip()
        orchestrator.emit_tool_call("CRAWL_LINKS", f"Mapping links on {target_url[:80]}...")
        from core.integrations.deepcrawl_client import deepcrawl_client
        res = await deepcrawl_client.extract_links(target_url)
        if res.get("ok"):
            links = res.get("links", [])
            listed = "\n".join(f"- {u}" for u in links)
            obs = (
                f"[WEB_LINKS_UNTRUSTED src=\"{res.get('url', target_url)}\" count={len(links)}]\n"
                f"{listed}\n"
                "[/WEB_LINKS_UNTRUSTED]"
            )
            observations.append(obs)
            orchestrator.emit_tool_result("CRAWL_LINKS", f"Found {len(links)} links")
        else:
            err = res.get("error", "Unknown Deepcrawl links error")
            observations.append(f"[CRAWL_LINKS_ERROR]: {err}")
            orchestrator.emit_tool_result("CRAWL_LINKS", err)

