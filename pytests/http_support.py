# Description: Shared, structurally typed HTTP test-client types for the endpoint tests.
# File: http_support.py
#
# Copyright 2026 Kevin Burke
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://apache.org
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Structurally typed views of the test client and its responses.

``fastapi.testclient.TestClient`` is built on an HTTP library (``httpx`` or ``httpx2``) and returns that library's ``Response``
class.  A test that annotates a response with one library's ``Response`` fails type checking when the other one is installed, and
a ``TestClient`` whose types do not resolve in an editor makes every call on it "unknown".  These protocols describe only what the
endpoint tests read, so they are satisfied by either library and keep the tests fully typed.  Imported by the timeshift and
TimescaleDB endpoint tests.
"""

# pyright: strict

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol, cast

from fastapi import FastAPI
from fastapi.testclient import TestClient


class HttpResponse(Protocol):
    """The parts of an HTTP test response the endpoint tests read (properties, so any compatible attribute type satisfies them)."""

    @property
    def status_code(self) -> int: ...

    @property
    def headers(self) -> Mapping[str, str]: ...

    @property
    def text(self) -> str: ...

    def json(self) -> Any: ...


class HttpClient(Protocol):
    """The parts of a test client the endpoint tests call."""

    def get(self, url: str, *, params: Mapping[str, str] | None = None) -> HttpResponse: ...

    def post(self, url: str, *, json: object = None) -> HttpResponse: ...


def make_http_client(app: FastAPI) -> HttpClient:
    """A ``TestClient`` for ``app``, typed through ``HttpClient`` instead of the installed HTTP library's own types."""
    return cast("HttpClient", TestClient(app))
