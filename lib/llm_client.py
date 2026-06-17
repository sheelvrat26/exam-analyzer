import os
import json
import time
from pathlib import Path
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

LMSTUDIO_URL = os.getenv("LMSTUDIO_URL", "http://localhost:1234/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "local-model")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "8000"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.3"))

_client = None


def get_client():
    global _client
    if _client is None:
        _client = OpenAI(base_url=LMSTUDIO_URL, api_key="lm-studio")
    return _client


def chat(messages, json_mode=False, max_tokens=None, retries=2):
    client = get_client()
    kwargs = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": TEMPERATURE,
        "max_tokens": max_tokens or MAX_TOKENS,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    last_err = None
    for attempt in range(retries + 1):
        try:
            resp = client.chat.completions.create(**kwargs)
            return resp.choices[0].message.content
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"LM Studio call failed after {retries+1} attempts: {last_err}")


def chat_json(messages, max_tokens=None, retries=2):
    raw = chat(messages, json_mode=True, max_tokens=max_tokens, retries=retries)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            return json.loads(raw[start:end + 1])
        raise


def build_vision_message(text_prompt, image_b64_list):
    content = [{"type": "text", "text": text_prompt}]
    for b64 in image_b64_list:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/png;base64,{b64}"},
        })
    return {"role": "user", "content": content}


def build_pdf_message(text_prompt, pdf_path):
    import base64
    pdf_b64 = base64.b64encode(Path(pdf_path).read_bytes()).decode("ascii")
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": text_prompt},
            {
                "type": "file",
                "file": {
                    "filename": Path(pdf_path).name,
                    "file_data": f"data:application/pdf;base64,{pdf_b64}",
                },
            },
        ],
    }
