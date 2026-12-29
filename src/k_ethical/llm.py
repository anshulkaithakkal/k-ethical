"""The only module that talks to an AI model, which runs on this machine.

The address is fixed to 127.0.0.1. `http.client` is used on purpose: unlike most HTTP libraries it
ignores proxy settings, so a question cannot be routed through another computer.
"""

import atexit
import http.client
import json
import os
import secrets
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Protocol

HOST = "127.0.0.1"
CONTEXT_TOKENS = 4096


class ModelError(Exception):
    """The model is not running, took too long or gave an answer that cannot be used."""


class Model(Protocol):
    def complete(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]: ...


class LocalModel:
    """A llama.cpp server on this machine."""

    def __init__(self, port: int, key: str = "", timeout: float = 180) -> None:
        self.port, self.key, self.timeout = port, key, timeout

    def complete(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        """Ask for an answer in the form of a JSON schema. Raises ModelError if there is none."""
        body = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
            "chat_template_kwargs": {"enable_thinking": False},
            "temperature": 0,
            "seed": 0,
            "max_tokens": 300,
        }
        status, raw = self._request("POST", "/v1/chat/completions", json.dumps(body))
        if status != 200:
            raise ModelError(f"the local model answered with error {status}")
        try:
            answer = json.loads(json.loads(raw)["choices"][0]["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise ModelError("the local model gave an unreadable answer") from error
        if not isinstance(answer, dict):
            raise ModelError("the local model gave an unreadable answer")
        return answer

    def ready(self) -> bool:
        try:
            return self._request("GET", "/health")[0] == 200
        except ModelError:
            return False

    def _request(self, method: str, path: str, body: str | None = None) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection(HOST, self.port, timeout=self.timeout)
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"}
        try:
            connection.request(method, path, body.encode() if body else None, headers)
            response = connection.getresponse()
            return response.status, response.read()
        except (OSError, http.client.HTTPException) as error:
            raise ModelError("the local model is not running or took too long") from error
        finally:
            connection.close()


def find_server(folder: Path) -> str | None:
    """The llama.cpp server program: in the app's own folder, or installed on this machine."""
    name = "llama-server.exe" if os.name == "nt" else "llama-server"
    own = next(iter(sorted((folder / "llama.cpp").rglob(name))), None)
    return str(own) if own else shutil.which("llama-server")


def start(program: str, model_file: Path, wait: float = 120) -> LocalModel:
    """Start the server for as long as this program runs."""
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        port = probe.getsockname()[1]
    key = secrets.token_hex(16)  # so that other programs on this machine cannot use it
    process = subprocess.Popen(
        [
            program,
            *("--model", str(model_file)),
            *("--host", HOST, "--port", str(port)),
            *("--ctx-size", str(CONTEXT_TOKENS), "--parallel", "1"),
            # An office PC has 8 GB of memory. By default the server keeps a second copy of the model,
            # which costs 1.8 GB and was not faster, and up to 8 GB of earlier prompts.
            *("--no-repack", "--cache-ram", "512"),
            "--offline",
        ],
        env={**os.environ, "LLAMA_API_KEY": key},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    atexit.register(process.terminate)
    model, deadline = LocalModel(port, key), time.monotonic() + wait
    while not model.ready():
        if process.poll() is not None:
            raise ModelError(
                f"the local model could not start (exit code {process.returncode})."
                " If you installed llama.cpp yourself, update it"
            )
        if time.monotonic() > deadline:
            process.terminate()
            raise ModelError("the local model took too long to start")
        time.sleep(0.3)
    return model
