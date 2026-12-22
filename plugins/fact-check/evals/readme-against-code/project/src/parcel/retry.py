import time

MAX_ATTEMPTS = 3
BASE_DELAY = 0.5


def with_retry(call, sleep=time.sleep):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return call()
        except ConnectionError:
            if attempt == MAX_ATTEMPTS:
                raise
            sleep(BASE_DELAY * attempt)
