import argparse
import os
import sys
from pathlib import Path
import traceback

from openai import OpenAI

from app.tools import (
    FUNCTION_FILE_READ,
    FUNCTION_FILE_WRITE,
    execute_tool,
    FUNCTION_BASH,
)

# CodeCrafters sets OPENROUTER_API_KEY and OPENROUTER_BASE_URL when it runs your tests.
# To run your program locally, set OPENROUTER_API_KEY to your own OpenRouter key.
API_KEY = os.getenv("OPENROUTER_API_KEY")
BASE_URL = os.getenv("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")

# CodeCrafters sets OPENROUTER_MODEL to anthropic/claude-haiku-4.5 when it runs your tests. Locally, you can set it to any model.
MODEL = os.getenv("OPENROUTER_MODEL", default="anthropic/claude-haiku-4.5")

AGENT_NAME = ".claude"


def call_chatapi(client, messages, is_debug=False):
    if is_debug:
        print("messages = ", messages)
    return client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=[FUNCTION_FILE_READ, FUNCTION_FILE_WRITE, FUNCTION_BASH],
    )


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("-p", required=True)
    p.add_argument("-d", required=False)
    return p.parse_args()


def get_openai_client():
    if not API_KEY:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. CodeCrafters sets it when you run `codecrafters test` or `codecrafters submit`. To run your program directly, set it to your own OpenRouter key."
        )
    return OpenAI(api_key=API_KEY, base_url=BASE_URL)


def convert_user_prompt(user_input: str) -> str:
    text = user_input.strip()
    if not text.startswith("/"):
        return user_input

    _, prompt = load_skill(text)
    return prompt


def load_skill(user_input: str) -> dict[str, str] | str:
    text = user_input.strip()
    if not text.startswith("/"):
        return {}, user_input

    skill_name = text[1:].split(maxsplit=1)[0]
    skill_path = Path(f"{AGENT_NAME}/skills/{skill_name}/SKILL.md")
    if not skill_path.is_file():
        return {}, user_input

    _, metadata, body = skill_path.read_text(encoding="utf-8").split("---", 2)

    meta = {}
    for line in metadata.strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    print("here we will subsutitue arguments")
    return {
        "name": meta.get("name", skill_name),
        "description": meta.get("description", ""),
    }, body.strip() if body else user_input


def find_all_skills(base_dir: str | Path = ".") -> str:
    skills_dir = Path(base_dir) / AGENT_NAME / "skills"
    if not skills_dir.is_dir():
        return ""

    entries: list[str] = []
    for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
        skill_name = skill_md.parent.name
        content = skill_md.read_text(encoding="utf-8")
        description = ""

        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) == 3:
                for line in parts[1].strip().splitlines():
                    if line.startswith("description:"):
                        description = line.split(":", 1)[1].strip()
                        break

        entries.append(f"- {skill_name}: {description}")

    return "\n".join(entries)


def main():
    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    args = parse_args()
    print("args = ", args)
    is_debug = args.d

    client = get_openai_client()

    all_skills = find_all_skills()
    user_prompt = convert_user_prompt(args.p)
    messages = [
        {
            "role": "system",
            "content": f"You have access to the following skills:\n\n- {all_skills}",
        },
        {"role": "user", "content": user_prompt},
    ]
    call_api = True
    message_content = None
    count = 1
    while call_api:
        count += 1
        chat = call_chatapi(client, messages, is_debug)
        if not chat.choices or len(chat.choices) == 0:
            # raise RuntimeError("no choices in response")
            call_api = False
            break

        message_content = chat.choices[0].message.content
        agent_msg = {"role": chat.choices[0].message.role, "content": message_content}
        try:
            tool_calls = chat.choices[0].message.tool_calls
            if not tool_calls:
                call_api = False
            else:
                agent_msg["tool_calls"] = []
            for tool_call in tool_calls:
                agent_msg["tool_calls"].append(
                    {
                        "id": tool_call.id,
                        "type": tool_call.type,
                        "function": {
                            "name": tool_call.function.name,
                            "arguments": tool_call.function.arguments,
                        },
                    }
                )
            messages.append(agent_msg)

            for tool_call in tool_calls:
                result = execute_tool(tool_call, is_debug)
                if result:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": result,
                        }
                    )
        except Exception as e:
            if is_debug:
                print("200 -> Error ", e)
                traceback.print_exc()
            call_api = False
            pass

        if is_debug and count == 5:
            call_api = False

    # Uncomment the following line to pass the first stage
    print(message_content)


if __name__ == "__main__":
    main()
