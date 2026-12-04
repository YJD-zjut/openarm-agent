import base64
import json
import time
from urllib.request import ProxyHandler, Request, build_opener

from .config import ENDPOINT, MODEL
from .schemas import validate


def decide(prompt, schema, *, images=()):
    prompt = prompt.replace("<|", "〈|").replace("|>", "|〉")
    payload = {
        "model": MODEL, "stream": False, "raw": True, "format": schema,
        "prompt": ("<|im_start|>user\n" + prompt +
                   "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"),
        "options": {"num_ctx": 4096, "num_predict": 256, "temperature": 0},
    }
    if images:
        payload["prompt"] = payload["prompt"].replace(
            "<|im_start|>user\n", "<|im_start|>user\n" + "".join(f"[img-{index}]\n" for index in range(len(images))), 1)
        payload["images"] = [base64.b64encode(image).decode("ascii") for image in images]
    request = Request(ENDPOINT + "/api/generate", json.dumps(payload).encode(),
                      {"Content-Type": "application/json"})
    start = time.monotonic()
    with build_opener(ProxyHandler({})).open(request, timeout=90) as response:
        result = json.load(response)
    output = validate(json.loads(result["response"]), schema)
    return output, round((time.monotonic() - start) * 1000, 2)


class QwenBackend:
    model = MODEL
    name = "qwen"

    def __call__(self, prompt, schema, *, images=()):
        return decide(prompt, schema, images=images)


class DeepSeekBackend:
    model = "deepseek-flash"
    name = "deepseek"

    def __init__(self):
        import os
        import stat
        from pathlib import Path
        import httpx
        import openai

        key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if not key:
            path = Path.home() / ".config/openarm/deepseek_api_key"
            if path.is_file():
                if stat.S_IMODE(path.stat().st_mode) & 0o077:
                    raise ValueError("DeepSeek key file must have private permissions (chmod 600)")
                key = path.read_text().strip()
        if not key:
            raise ValueError("Configure DEEPSEEK_API_KEY or ~/.config/openarm/deepseek_api_key")
        proxy = os.environ.get("OPENARM_DEEPSEEK_PROXY", "").strip() or None
        if proxy and not proxy.startswith(("http://", "https://")):
            raise ValueError("OPENARM_DEEPSEEK_PROXY must be an HTTP(S) proxy URL")
        self.client = openai.OpenAI(api_key=key, base_url="https://api.deepseek.com",
                                    timeout=25, max_retries=0,
                                    http_client=httpx.Client(proxy=proxy, trust_env=False, timeout=25))
        self.last_call = None

    def complete(self, prompt, *, images=(), max_tokens=256):
        import openai

        self.last_call = None
        if images:
            content = [{"type": "text", "text": prompt}]
            for image in images:
                if image.startswith(b"\x89PNG\r\n\x1a\n"):
                    mime = "png"
                elif image.startswith(b"\xff\xd8"):
                    mime = "jpeg"
                else:
                    raise ValueError("Unsupported image format; expected PNG or JPEG")
                encoded = base64.b64encode(image).decode("ascii")
                content.append({"type": "image_url",
                                "image_url": {"url": f"data:image/{mime};base64,{encoded}"}})
        else:
            content = prompt
        start = time.monotonic()
        try:
            result = self.client.chat.completions.create(
                model=self.model, messages=[{"role": "user", "content": content}],
                response_format={"type": "json_object"}, max_tokens=max_tokens,
                extra_body={"thinking": {"type": "disabled"}},
            )
        except openai.APIError as exc:
            self.last_call = {"latency_ms": round((time.monotonic()-start)*1000, 2),
                              "error_type": type(exc).__name__}
            if isinstance(exc, openai.APIStatusError):
                self.last_call.update(status=exc.status_code, request_id=exc.request_id)
            raise OSError(f"DeepSeek API error: {self.last_call}") from None
        choice = result.choices[0] if result.choices else None
        self.last_call = {"model": result.model, "latency_ms": round((time.monotonic()-start)*1000, 2),
                          "request_id": result._request_id,
                          "usage": result.usage.model_dump() if result.usage else None,
                          "finish_reason": choice.finish_reason if choice else None,
                          "raw_response": choice.message.content if choice else None}
        if not choice or choice.finish_reason != "stop" or not choice.message.content:
            raise ValueError("DeepSeek returned an incomplete or empty response")
        return json.loads(choice.message.content), self.last_call["latency_ms"]

    def __call__(self, prompt, schema, *, images=()):
        output, latency = self.complete(
            f"{prompt}\nReturn one JSON object matching this schema:\n"
            f"{json.dumps(schema, ensure_ascii=False)}", images=images)
        return validate(output, schema), latency


class GPTBackend:
    """Chat Completions adapter for the explicitly selected third-party gateway."""
    name = "gpt"

    def __init__(self):
        import os
        import stat
        from pathlib import Path
        import httpx
        import openai

        path = Path.home() / ".config/openarm/gpt_api_key"
        key = os.getenv("OPENARM_GPT_API_KEY", "").strip()
        if not key and path.is_file():
            if stat.S_IMODE(path.stat().st_mode) & 0o077:
                raise ValueError("GPT key file must have private permissions")
            key = path.read_text().strip()
        if not key:
            raise ValueError("Configure the project GPT API key")
        self.model = os.getenv("OPENARM_GPT_MODEL", "gpt-6.2-astra")
        proxy = os.getenv("OPENARM_GPT_PROXY", "http://127.0.0.1:7897") or None
        self.client = openai.OpenAI(api_key=key, base_url="https://yes.hubniconico.com/v1",
                                    timeout=25, max_retries=0,
                                    http_client=httpx.Client(proxy=proxy, trust_env=False, timeout=25))
        self.last_call = None

    def complete(self, prompt, *, images=(), max_tokens=256, schema=None):
        import openai

        self.last_call = None
        # JSON mode requires an explicit JSON instruction in input messages.
        if schema is None and "json" not in prompt.lower():
            prompt += "\nReturn one JSON object."
        content = [{"type": "text", "text": prompt}]
        for picture in images:
            if picture.startswith(b"\xff\xd8"):
                mime = "jpeg"
            elif picture.startswith(b"\x89PNG\r\n\x1a\n"):
                mime = "png"
            else:
                raise ValueError("Unsupported image format")
            content.append({"type": "image_url", "image_url": {
                "url": f"data:image/{mime};base64,{base64.b64encode(picture).decode('ascii')}"}})
        response_format = {"type": "json_object"} if schema is None else {
            "type": "json_schema", "json_schema": {"name": "agent_decision", "strict": True, "schema": schema}}
        started = time.monotonic()
        try:
            http = self.client.chat.completions.with_raw_response.create(
                model=self.model, messages=[{"role": "user", "content": content}],
                max_completion_tokens=max_tokens, response_format=response_format)
            reply = http.parse()
        except openai.APIError as error:
            self.last_call = {"http": getattr(error, "status_code", None),
                              "error_type": type(error).__name__, "code": getattr(error, "code", None),
                              "latency_ms": round((time.monotonic()-started)*1000, 2)}
            raise OSError(f"GPT gateway error: {self.last_call}") from None
        choice = reply.choices[0] if reply.choices else None
        self.last_call = {"http": http.status_code, "model": reply.model,
                          "latency_ms": round((time.monotonic()-started)*1000, 2),
                          "request_id": reply._request_id,
                          "usage": reply.usage.model_dump() if reply.usage else None,
                          "finish_reason": choice.finish_reason if choice else None,
                          "raw_response": choice.message.content if choice else None}
        if not choice or choice.finish_reason != "stop" or not choice.message.content:
            raise ValueError("GPT gateway returned an incomplete or empty response")
        output = json.loads(choice.message.content)
        return output, self.last_call["latency_ms"]

    def __call__(self, prompt, schema, *, images=()):
        output, latency = self.complete(
            f"{prompt}\nReturn one JSON object matching this schema:\n"
            f"{json.dumps(schema, ensure_ascii=False)}", images=images)
        return validate(output, schema), latency
