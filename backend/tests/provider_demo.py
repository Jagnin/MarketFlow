"""Optional disposable demo. Start with uvicorn provider_demo:create_workspace --factory."""

import json
from contextlib import ExitStack, asynccontextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from app.config import Settings
from app.main import create_app
from app.providers.configuration import load_profiles
from app.review.schemas import MAX_IMAGES

MODEL = "offline-demo-no-ai"


def simulated_content(data: dict) -> str:
    # Do not reflect the prompt, source material or other user-controlled text.
    if "总张数" not in data:
        return (
            "【本机模拟 · 未调用 AI】断网时先记下课堂要点，下课后再整理笔记。这是固定的演示文案。"
        )
    count = data["总张数"]
    if type(count) is not int or not 1 <= count <= MAX_IMAGES:
        raise ValueError
    pages = [
        {
            "heading": "模拟封面 · 课堂笔记" if i == 0 else f"模拟内容 · 步骤 {i}",
            "caption": "本机演示，未调用 AI",
            "prompt": "窗边的木桌上放着一本素色笔记本和铅笔，柔和的晨光，上下留白，画面无文字。",
        }
        for i in range(count)
    ]
    return json.dumps({"pages": pages}, ensure_ascii=False)


class DemoHandler(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *args):
        pass

    def reply(self, payload: dict, status: int = 200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/v1/models" or "Authorization" in self.headers:
            return self.reply({}, 404)
        self.reply({"data": [{"id": MODEL}]})

    def do_POST(self):
        if self.path != "/v1/chat/completions" or "Authorization" in self.headers:
            return self.reply({}, 404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 512 * 1024:
                return self.reply({}, 413)
            request = json.loads(self.rfile.read(size))
            if request["model"] != MODEL:
                return self.reply({}, 400)
            data = json.loads(request["messages"][1]["content"])
            if not isinstance(data, dict):
                return self.reply({}, 400)
            content = simulated_content(data)
        except ValueError, KeyError, TypeError, IndexError, RecursionError:
            return self.reply({}, 400)
        self.reply(
            {
                "model": MODEL,
                "choices": [
                    {"finish_reason": "stop", "message": {"role": "assistant", "content": content}}
                ],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0},
            }
        )


def create_workspace():
    # Bind first so no other process can claim the selected port before startup.
    with ExitStack() as resources:
        directory = resources.enter_context(TemporaryDirectory(prefix="marketflow-provider-demo-"))
        server = resources.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), DemoHandler))
        _, _, profiles = load_profiles(
            {
                "MARKETFLOW_PROVIDERS": "local",
                "LOCAL_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
                "LOCAL_MODEL": MODEL,
            }
        )
        app = create_app(Settings(Path(directory), generator="mock", profiles=profiles))
        original = app.router.lifespan_context
        lifetime = resources.pop_all()

    @asynccontextmanager
    async def lifespan(application):
        with lifetime:
            thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            thread.start()
            lifetime.callback(thread.join)
            lifetime.callback(server.shutdown)
            async with original(application):
                yield

    app.router.lifespan_context = lifespan
    return app
