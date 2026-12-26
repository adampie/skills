from ledger.jobs import reconcile as _r

JOBS = {"nightly-ledger": _r.reconcile}


def run(name):
    return JOBS[name]()
