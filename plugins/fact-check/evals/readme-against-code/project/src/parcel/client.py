import contextlib
import http.client
import json
import os
from urllib.parse import urlsplit

from .retry import with_retry

DEFAULT_TIMEOUT = 10


class Client:
    def __init__(self, base_url, token=None, timeout=DEFAULT_TIMEOUT):
        self.base_url = base_url.rstrip("/")
        self.token = os.environ["PARCEL_TOKEN"] if token is None else token
        self.timeout = timeout

    def get(self, path):
        return with_retry(lambda: self._send(path))

    def _send(self, path):
        url = urlsplit(self.base_url + path)
        headers = {"Authorization": f"Bearer {self.token}"}
        connection = http.client.HTTPSConnection(url.netloc, timeout=self.timeout)
        with contextlib.closing(connection):
            connection.request("GET", url.path, headers=headers)
            return json.load(connection.getresponse())
