import argparse
import os
import sys
import traceback

from openai import OpenAI

from app.tools import (
    FUNCTION_FILE_READ,
    FUNCTION_FILE_WRITE,
    execute_tool,
    FUNCTION_BASH,
    FUNCTION_SKILL,
)

from app.skills import (
    process_user_prompt,
    find_all_available_skills,
)

# CodeCrafters sets OPENROUTER_API_KEY and OPENROUTER_BASE_URL when it runs your tests.
# To run your program locally, set OPENROUTER_API_KEY to your own OpenRouter key.
API_KEY = os.getenv("OPENROUTER_API_KEY")
BASE_URL = os.getenv("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")

# CodeCrafters sets OPENROUTER_MODEL to anthropic/claude-haiku-4.5 when it runs your tests. Locally, you can set it to any model.
MODEL = os.getenv("OPENROUTER_MODEL", default="anthropic/claude-haiku-4.5")


def call_chatapi(client, messages, is_debug=False):
    if is_debug:
        print("messages = ", messages)
    return client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=[FUNCTION_FILE_READ, FUNCTION_FILE_WRITE, FUNCTION_BASH, FUNCTION_SKILL],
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


def main():
    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    args = parse_args()
    is_debug = args.d

    client = get_openai_client()

    all_skills = find_all_available_skills()
    user_prompts = process_user_prompt(args.p)
    messages = [
        {
            "role": "system",
            "content": f"You have access to the following skills:\n\n- {all_skills} \n\nIf a skill matches the user's request, call the Skill tool with its name and follow the instructions it returns.",
        },
    ]
    for user_prompt in user_prompts:
        messages.append({"role": "user", "content": user_prompt})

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
            if tool_calls:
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
