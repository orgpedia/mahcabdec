"""One HTTP client a service: cookies kept (the site keeps the language in its session), a random pause before
every request (IMPORT_SPEC.md §I7.1), and a failure returned, never raised."""

from __future__ import annotations

import http.cookiejar
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Response:
    status: int | None
    body: bytes | None
    url: str
    headers: dict = field(default_factory=dict)
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.status == 200 and self.body is not None

    def text(self) -> str:
        return (self.body or b"").decode("utf-8", errors="replace")


class Client:
    def __init__(self, user_agent: str, pause_seconds=(1.0, 4.0), timeout_seconds: float = 60,
                 sleep: Callable[[float], None] = time.sleep):
        self.user_agent = user_agent
        self.pause_seconds = tuple(pause_seconds)
        self.timeout = timeout_seconds
        self.sleep = sleep
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, url: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None,
                accept: str = "text/html,application/xhtml+xml,*/*") -> Response:
        self.sleep(random.uniform(*self.pause_seconds))
        all_headers = {"User-Agent": self.user_agent, "Accept": accept, **(headers or {})}
        request = urllib.request.Request(url, data=data, headers=all_headers, method=method)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                return Response(int(getattr(response, "status", 200)), response.read(), response.geturl(),
                                {k.lower(): v for k, v in response.headers.items()})
        except urllib.error.HTTPError as exc:
            body = None
            try:
                body = exc.read()
            except Exception:
                pass
            return Response(int(exc.code), body, url, {k.lower(): v for k, v in (exc.headers or {}).items()},
                            f"http {exc.code}")
        except urllib.error.URLError as exc:
            return Response(None, None, url, {}, f"url error: {exc.reason}")
        except TimeoutError:
            return Response(None, None, url, {}, "timeout")
        except Exception as exc:  # one request never stops the run
            return Response(None, None, url, {}, f"{type(exc).__name__}: {exc}")

    def get(self, url: str, **kwargs) -> Response:
        return self.request(url, **kwargs)


def publisher_client(settings: dict) -> Client:
    return Client(settings["publisher"]["user_agent"], settings["pause_seconds"], settings["timeout_seconds"])
