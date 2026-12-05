import json
import subprocess

from app.skills import load_skill_by_name_and_args

FUNCTION_FILE_READ_NAME = "Read"
FUNCTION_FILE_WRITE_NAME = "Write"
FUNCTION_BASH_NAME = "Bash"
FUNCTION_SKILL_NAME = "Skill"

FUNCTION_FILE_READ = {
    "type": "function",
    "function": {
        "name": FUNCTION_FILE_READ_NAME,
        "description": "Read and return the contents of a file",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "The path to the file to read",
                }
            },
            "required": ["file_path"],
        },
    },
}

FUNCTION_FILE_WRITE = {
    "type": "function",
    "function": {
        "name": FUNCTION_FILE_WRITE_NAME,
        "description": "Write content to a file",
        "parameters": {
            "type": "object",
            "required": ["file_path", "content"],
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "The path of the file to write to",
                },
                "content": {
                    "type": "string",
                    "description": "The content to write to the file",
                },
            },
        },
    },
}

FUNCTION_BASH = {
    "type": "function",
    "function": {
        "name": FUNCTION_BASH_NAME,
        "description": "Execute a shell command",
        "parameters": {
            "type": "object",
            "required": ["command"],
            "properties": {
                "command": {"type": "string", "description": "The command to execute"}
            },
        },
    },
}

FUNCTION_SKILL = {
    "type": "function",
    "function": {
        "name": FUNCTION_SKILL_NAME,
        "description": "Load a skill's instructions into the conversation",
        "parameters": {
            "type": "object",
            "required": ["name"],
            "properties": {
                "name": {
                    "type": "string",
                    "description": "The name of the skill to use",
                },
                "args": {
                    "type": "string",
                    "description": "Optional arguments for the skill",
                },
            },
        },
    },
}


def execute_read(tool_call, is_debug=False):
    """
    exceute read tool for reading file
    """
    try:
        if tool_call.function.name == FUNCTION_FILE_READ_NAME:
            args = json.loads(tool_call.function.arguments)
            with open(args["file_path"], "r") as file:
                return file.read()
    except Exception as e:
        if is_debug:
            print("[execute_read] - Error ", e)
        return


def execute_write(tool_call, is_debug=False):
    """
    exceute write tool for writing file
    """
    try:
        if tool_call.function.name == FUNCTION_FILE_WRITE_NAME:
            args = json.loads(tool_call.function.arguments)
            with open(args["file_path"], "w") as file:
                file.write(args["content"])
                return f"file {args['file_path']} written"
    except Exception as e:
        if is_debug:
            print("[execute_write] - Error ", e)
        return


def execute_bash(tool_call, is_debug=False):
    """
    exceute bash tool for excecuting bash command
    """
    try:
        if tool_call.function.name == FUNCTION_BASH_NAME:
            args = json.loads(tool_call.function.arguments)
            try:
                timeout = 30
                command = args["command"]
                proc = subprocess.run(
                    ["bash", "-c", command],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
            except subprocess.TimeoutExpired:
                return f"Command timed out after {timeout}s: {command}"
            except OSError as exc:
                return f"Failed to execute command: {exc}"

            output = proc.stdout
            if proc.stderr:
                output = (
                    f"{output}\n{proc.stderr}".strip()
                    if output
                    else proc.stderr.strip()
                )

            if proc.returncode != 0:
                return output or f"Command exited with code {proc.returncode}"
            return output or "(no output)"

    except Exception as e:
        if is_debug:
            print("[execute_bash] - Error ", e)
        return


def execute_skill(tool_call, is_debug=False):
    """
    exceute skill tool
    """
    try:
        if tool_call.function.name == FUNCTION_SKILL_NAME:
            args = json.loads(tool_call.function.arguments)
            meta, body = load_skill_by_name_and_args(
                name=args["name"], args=args.get("args")
            )
            if not meta:
                return f"Skill '{args['name']}' not found."
            return body
    except Exception as e:
        if is_debug:
            print("[execute_write] - Error ", e)
        return


def execute_tool(tool_call, is_debug=False):
    """
    exceute read tool for reading file
    """
    try:
        if tool_call.function.name == FUNCTION_FILE_READ_NAME:
            return execute_read(tool_call, is_debug)
        elif tool_call.function.name == FUNCTION_FILE_WRITE_NAME:
            return execute_write(tool_call, is_debug)
        elif tool_call.function.name == FUNCTION_BASH_NAME:
            return execute_bash(tool_call, is_debug)
        elif tool_call.function.name == FUNCTION_SKILL_NAME:
            return execute_skill(tool_call, is_debug)
    except Exception as e:
        if is_debug:
            print("[execute_tool] - Error ", e)
        return
