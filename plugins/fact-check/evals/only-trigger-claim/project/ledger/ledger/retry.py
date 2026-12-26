ATTEMPTS = 3


def with_retries(fn, attempts=ATTEMPTS):
    """Call fn, retrying up to 3 times."""
    for n in range(attempts):
        try:
            return fn()
        except IOError:
            if n == attempts - 1:
                raise
