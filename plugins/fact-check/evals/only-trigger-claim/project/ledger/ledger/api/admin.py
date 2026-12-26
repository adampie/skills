from ledger.registry import run


def routes(app):
    @app.post("/admin/jobs/<name>/run")
    def run_job(name):
        return {"processed": run(name)}
