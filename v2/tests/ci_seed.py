"""Seed a little data into a running dev server so the UI render check has something to show."""
import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def post(p, d):
    op.open(urllib.request.Request("http://127.0.0.1:8765" + p, data=json.dumps(d).encode(),
                                   headers={"Content-Type": "application/json"})).read()
post("/api/inventory/name", {"upc": "820650593215", "name": "SV 151 ETB", "set_name": "SV 151", "product_type": "ETB", "qty": 3, "cost": 39.99, "price": 59.99})
post("/api/inventory/create", {"name": "Obsidian Flames Booster Box", "qty": 2, "cost": 99, "price": 139})
post("/api/orders/ingest", {"sender": "Target <orders@oe1.target.com>", "subject": "order #902003976659447", "body": "Thanks for your order! Order #902003976659447 Order total $118.79"})
post("/api/orders/ingest", {"sender": "Amazon.com <auto-confirm@amazon.com>", "subject": "Shipped", "body": "Your order 112-1234567-1234567 has shipped. Tracking 1Z999AA10123456784"})
print("seeded")
