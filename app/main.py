import argparse
import os
import sys
import json

from openai import OpenAI

# CodeCrafters sets OPENROUTER_API_KEY and OPENROUTER_BASE_URL when it runs your tests.
# To run your program locally, set OPENROUTER_API_KEY to your own OpenRouter key.
API_KEY = os.getenv("OPENROUTER_API_KEY")
BASE_URL = os.getenv("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")

# CodeCrafters sets OPENROUTER_MODEL to anthropic/claude-haiku-4.5 when it runs your tests. Locally, you can set it to any model.
MODEL = os.getenv("OPENROUTER_MODEL", default="anthropic/claude-haiku-4.5")


def call_chatapi(client, messages):
    return client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=[
            {
                "type": "function",
                "function": {
                    "name": "Read",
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
        ],
    )


def execute_read(tool_call, is_debug=False):
    """
    exceute read tool for reading file
    """
    try:
        args = json.loads(tool_call.function.arguments)
        with open(args["file_path"], "r") as file:
            return file.read()
    except Exception as e:
        if is_debug:
            print("[execute_read] - Error ", e)
        return


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-p", required=True)
    p.add_argument("-d", required=False)
    args = p.parse_args()

    if not API_KEY:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. CodeCrafters sets it when you run `codecrafters test` or `codecrafters submit`. To run your program directly, set it to your own OpenRouter key."
        )

    is_debug = args.d

    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    messages = [{"role": "user", "content": args.p}]
    call_api = True
    message_content = None
    while call_api:
        chat = call_chatapi(client, messages)
        print(chat)
        if not chat.choices or len(chat.choices) == 0:
            # raise RuntimeError("no choices in response")
            call_api = False
        message_content = chat.choices[0].message.content
        messages.append(
            {"role": chat.choices[0].message.role, "content": message_content}
        )
        try:
            tool_calls = chat.choices[0].message.tool_calls
            if not tool_calls:
                call_api = False
            for tool_call in tool_calls:
                result = execute_read(tool_call)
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
                print("Error ", e)
            call_api = False
            pass

    print(message_content)

    try:
        tool_call = chat.choices[0].message.tool_calls[0]
        # function_name = tool_call.function.name
        args = json.loads(tool_call.function.arguments)
        with open(args["file_path"], "r") as file:
            content = file.read()
            print(content)
    except Exception:
        # print("Error ", e)
        pass
    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    # Uncomment the following line to pass the first stage
    if chat.choices[0].message.content:
        print(chat.choices[0].message.content)


if __name__ == "__main__":
    main()
