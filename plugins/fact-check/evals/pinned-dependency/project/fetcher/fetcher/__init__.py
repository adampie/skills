import httpx

_client = httpx.Client(headers={"User-Agent": "fetcher"})


def fetch(url):
    response = _client.get(url)
    if response.status_code >= 500:
        response.raise_for_status()
    return response.content
