def open_invoices(limit):
    return query("select * from invoices where status = 'open' order by id limit %s", limit)


def mark(inv, status):
    execute("update invoices set status = %s where id = %s", status, inv["id"])
