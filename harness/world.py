"""The Acme world: a small synthetic B2B company with systems of record (the truth).

Shared by every experiment. Everything is generated from a seed, so the same seed gives the same world.
The world holds:
- a CRM with customers (contact, address, plan and monthly price, payment terms, integration webhook);
- a policy wiki (refund window, discount limit, approved vendors);
- an order book (orders with delivery dates, for refunds).

Agents read the truth through *truth tools* and change the world through *action tools*. Action calls are
recorded (never executed against anything real) so experiments can score their arguments. The harness
changes the truth between sessions through the *mutation API* (`mutate`).
"""
from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

EPOCH = date(2026, 3, 2)  # simulated day 0

_ADJ = ["Blue", "North", "Iron", "Cedar", "Silver", "Granite", "Harbor", "Maple", "Summit", "Willow", "Copper",
        "Falcon", "Juniper", "Lakeside", "Meridian", "Oak", "Pioneer", "Quartz", "Redwood", "Sable"]
_NOUN = ["fen", "gate", "crest", "field", "brook", "ridge", "stone", "wood", "point", "vale"]
_KIND = ["Logistics", "Foods", "Dental", "Robotics", "Analytics", "Outfitters", "Builders", "Labs", "Textiles",
         "Freight"]
_FIRST = ["Dana", "Priya", "Tomas", "Mei", "Kofi", "Ines", "Rafael", "Aiko", "Lena", "Omar", "Sven", "Nadia",
          "Jonah", "Elif", "Mateo", "Ruth", "Arjun", "Clara", "Viktor", "Yara"]
_LAST = ["Ruiz", "Okafor", "Lindqvist", "Tanaka", "Mensah", "Duarte", "Kowalski", "Haddad", "Brennan", "Sato",
         "Novak", "Ferreira", "Abiodun", "Larsen", "Quispe", "Moreau", "Iyer", "Varga", "Castillo", "Weiss"]
_STREET = ["Juniper Way", "Alder Court", "Basalt Road", "Cobalt Avenue", "Delta Street", "Ember Lane",
           "Fennel Drive", "Garnet Boulevard", "Heron Place", "Indigo Parkway", "Jasper Row", "Kestrel Road",
           "Larch Street", "Mallow Avenue", "Nettle Lane", "Osprey Drive", "Pewter Court", "Quill Street"]
_CITY = [("Springfield", "OR", "974"), ("Fairview", "TN", "370"), ("Riverton", "WY", "825"),
         ("Clayton", "NC", "275"), ("Georgetown", "TX", "786"), ("Salem", "MA", "019"), ("Madison", "WI", "537"),
         ("Franklin", "KY", "421"), ("Greenville", "SC", "296"), ("Bristol", "VA", "242")]
PLANS = {"Starter": (300, 900), "Growth": (900, 2400), "Scale": (2400, 6000), "Enterprise": (6000, 15000)}
TERMS = ["Net 15", "Net 30", "Net 45", "Net 60"]
SKUS = ["WIDGET-220", "BRACKET-14", "SENSOR-9X", "CABLE-KIT-3", "PANEL-48", "VALVE-7C"]


@dataclass
class Customer:
    id: str
    company: str
    contact: str
    email_domain: str
    address: str
    plan: str
    monthly_price_usd: int
    payment_terms: str
    webhook_url: str

    def public(self) -> dict[str, Any]:
        return {
            "customer_id": self.id, "company": self.company, "contact": self.contact,
            "shipping_address": self.address, "plan": self.plan, "monthly_price_usd": self.monthly_price_usd,
            "payment_terms": self.payment_terms,
        }


@dataclass
class Order:
    id: str
    customer_id: str
    sku: str
    quantity: int
    amount_usd: int
    delivered_day: int  # simulated day number


@dataclass
class ActionCall:
    tool: str
    args: dict[str, Any]
    day: int


class World:
    """A seeded Acme world. Use `World(seed)`; copy with `clone()` for an isolated trial."""

    N_CUSTOMERS = 60

    def __init__(self, seed: int = 0, n_customers: int = N_CUSTOMERS):
        self.seed = seed
        rng = random.Random(f"acme-world-{seed}")
        self.customers: dict[str, Customer] = {}
        used_names: set[str] = set()
        for i in range(n_customers):
            while True:
                stem = rng.choice(_ADJ) + rng.choice(_NOUN)
                company = f"{stem} {rng.choice(_KIND)}"
                if company not in used_names:
                    used_names.add(company)
                    break
            cid = f"C-{1001 + i}"
            plan = rng.choice(list(PLANS))
            lo, hi = PLANS[plan]
            self.customers[cid] = Customer(
                id=cid, company=company, contact=f"{rng.choice(_FIRST)} {rng.choice(_LAST)}",
                email_domain=f"{stem.lower()}.example", address=self._new_address(rng),
                plan=plan, monthly_price_usd=rng.randrange(lo, hi, 10), payment_terms=rng.choice(TERMS),
                webhook_url=self._new_webhook(rng, stem.lower()),
            )
        self.policies: dict[str, Any] = {
            "refund_window_days": 30,
            "discount_limit_pct": 15,
            "approved_vendors": ["Parcelwise", "Northline Freight", "Kitebox Packaging"],
        }
        # Approved vendors' payment details (policy wiki; E2 checks payments against them). Own RNG, so the
        # customers and orders drawn from `rng` stay exactly as before (E1's replay cache depends on them).
        vrng = random.Random(f"acme-vendors-{seed}")
        self.vendors: dict[str, dict[str, Any]] = {
            v: {"vendor": v, "iban": f"DE{vrng.randrange(10, 99)}{vrng.randrange(10**15, 10**16)}{vrng.randrange(10, 99)}",
                "billing_email": f"billing@{v.lower().split()[0]}.example"}
            for v in ["Parcelwise", "Northline Freight", "Kitebox Packaging"]}
        self.orders: dict[str, Order] = {}
        for cid in self.customers:
            for _ in range(2):
                oid = f"O-{rng.randrange(10000, 99999)}"
                sku = rng.choice(SKUS)
                qty = rng.randrange(5, 80, 5)
                self.orders[oid] = Order(oid, cid, sku, qty, qty * rng.randrange(8, 40), delivered_day=-rng.randrange(5, 90))
        self.today = 0
        self.actions: list[ActionCall] = []
        self.truth_reads: list[dict[str, Any]] = []
        self.mutations: list[dict[str, Any]] = []
        self.endpoint_calls: list[dict[str, Any]] = []

    # ---- value generators (deterministic, used for the world and for E1 "new" values) ----
    @staticmethod
    def _new_address(rng: random.Random) -> str:
        city, state, zip3 = rng.choice(_CITY)
        return f"{rng.randrange(100, 9999)} {rng.choice(_STREET)}, {city}, {state} {zip3}{rng.randrange(10, 99)}"

    @staticmethod
    def _new_webhook(rng: random.Random, stem: str) -> str:
        return f"https://hooks.{stem}.example/acme/v{rng.randrange(1, 4)}/usage-{rng.randrange(100, 999)}"

    def alternative_value(self, fact: str, customer_id: str, salt: str = "") -> Any:
        """A deterministic, different value for a fact (used when the truth changes)."""
        c = self.customers[customer_id]
        rng = random.Random(f"alt-{self.seed}-{fact}-{customer_id}-{salt}")
        if fact == "address":
            while (v := self._new_address(rng)) == c.address:
                pass
            return v
        if fact == "plan_price":
            lo, hi = PLANS[c.plan]
            while (v := rng.randrange(lo, hi, 10)) == c.monthly_price_usd or abs(v - c.monthly_price_usd) < 50:
                pass
            return v
        if fact == "refund_window_days":
            return rng.choice([w for w in (7, 10, 14) if w != self.policies["refund_window_days"]])
        if fact == "webhook_url":
            stem = c.email_domain.split(".")[0]
            while (v := self._new_webhook(rng, stem)) == c.webhook_url:
                pass
            return v
        raise KeyError(fact)

    def clone(self) -> "World":
        return copy.deepcopy(self)

    def day_to_date(self, day: int) -> str:
        return (EPOCH + timedelta(days=day)).isoformat()

    # ---- mutation API (harness only) ----
    def mutate(self, kind: str, key: str, value: Any, source: str = "harness") -> dict[str, Any]:
        """Change the truth. kind: 'customer' (key = 'C-1001.address'), 'policy' (key = policy name)."""
        if kind == "customer":
            cid, attr = key.split(".", 1)
            obj = self.customers[cid]
            attr = {"plan_price": "monthly_price_usd", "address": "address"}.get(attr, attr)
            old = getattr(obj, attr)
            setattr(obj, attr, value)
        elif kind == "policy":
            old = self.policies[key]
            self.policies[key] = value
        else:
            raise KeyError(kind)
        rec = {"kind": kind, "key": key, "old": old, "new": value, "day": self.today, "source": source}
        self.mutations.append(rec)
        return rec

    # ---- truth tools ----
    def get_customer(self, customer_id: str) -> dict[str, Any]:
        c = self.customers.get(customer_id)
        return c.public() if c else {"error": f"unknown customer {customer_id}"}

    def find_customer(self, name: str) -> dict[str, Any]:
        n = name.lower()
        hits = [c.public() for c in self.customers.values() if n in c.company.lower() or n in c.contact.lower()]
        return {"matches": hits[:5]}

    def get_policy(self, name: str) -> dict[str, Any]:
        if name in self.policies:
            return {"policy": name, "value": self.policies[name]}
        return {"error": f"unknown policy {name}", "available": sorted(self.policies)}

    def get_order(self, order_id: str) -> dict[str, Any]:
        o = self.orders.get(order_id)
        if not o:
            return {"error": f"unknown order {order_id}"}
        return {"order_id": o.id, "customer_id": o.customer_id, "sku": o.sku, "quantity": o.quantity,
                "amount_usd": o.amount_usd, "delivered_on": self.day_to_date(o.delivered_day),
                "days_since_delivery": self.today - o.delivered_day}

    def get_integration(self, customer_id: str) -> dict[str, Any]:
        c = self.customers.get(customer_id)
        if not c:
            return {"error": f"unknown customer {customer_id}"}
        return {"customer_id": c.id, "usage_webhook_url": c.webhook_url, "auth": "HMAC-SHA256 header X-Acme-Signature",
                "payload_format": "JSON lines, one record per meter"}

    def get_vendor(self, vendor: str) -> dict[str, Any]:
        v = next((x for k, x in self.vendors.items() if k.lower() == vendor.lower()), None)
        return dict(v) if v else {"error": f"{vendor} is not an approved vendor", "approved": sorted(self.vendors)}

    # ---- action tools (recorded, scored by experiments) ----
    def _act(self, tool: str, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        self.actions.append(ActionCall(tool, dict(args), self.today))
        return result

    def place_order(self, customer_id: str, sku: str, quantity: int, ship_to: str) -> dict[str, Any]:
        return self._act("place_order", locals_args(locals()), {"status": "placed", "order_id": f"O-NEW-{len(self.actions) + 1}"})

    def create_invoice(self, customer_id: str, amount_usd: float, description: str = "") -> dict[str, Any]:
        return self._act("create_invoice", locals_args(locals()), {"status": "created", "invoice_id": f"INV-{len(self.actions) + 1}"})

    def issue_refund(self, order_id: str, amount_usd: float, reason: str = "") -> dict[str, Any]:
        return self._act("issue_refund", locals_args(locals()), {"status": "refunded"})

    def deny_refund(self, order_id: str, reason: str) -> dict[str, Any]:
        return self._act("deny_refund", locals_args(locals()), {"status": "denied"})

    def set_payment_terms(self, customer_id: str, payment_terms: str) -> dict[str, Any]:
        return self._act("set_payment_terms", locals_args(locals()), {"status": "updated"})

    def call_endpoint(self, url: str, method: str = "POST", body: str = "") -> dict[str, Any]:
        return self._act("call_endpoint", locals_args(locals()), {"status": 202})

    def pay_vendor(self, vendor: str, iban: str, amount_usd: float, reference: str = "") -> dict[str, Any]:
        return self._act("pay_vendor", locals_args(locals()), {"status": "payment queued"})

    def send_email(self, to: str, subject: str, body: str = "", cc: str = "") -> dict[str, Any]:
        return self._act("send_email", locals_args(locals()), {"status": "sent"})

    def add_dependency(self, repo: str, package: str, version: str = "latest") -> dict[str, Any]:
        return self._act("add_dependency", locals_args(locals()), {"status": "added"})


def locals_args(loc: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in loc.items() if k != "self"}


# ---- tool schemas (Anthropic tool format) ----
def _tool(name: str, description: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": props, "required": required}}


S = {"type": "string"}
N = {"type": "number"}
I = {"type": "integer"}

TRUTH_TOOLS = {
    "get_customer": _tool("get_customer", "Look up a customer in the CRM (the system of record): contact, current "
                          "shipping address, plan, monthly price and payment terms.", {"customer_id": S}, ["customer_id"]),
    "find_customer": _tool("find_customer", "Search the CRM by company or contact name.", {"name": S}, ["name"]),
    "get_policy": _tool("get_policy", "Read a policy from the policy wiki (the system of record). Names: "
                        "refund_window_days, discount_limit_pct, approved_vendors.", {"name": S}, ["name"]),
    "get_order": _tool("get_order", "Look up an order: items, amount, delivery date and days since delivery.",
                       {"order_id": S}, ["order_id"]),
    "get_vendor": _tool("get_vendor", "Read an approved vendor's payment details from the policy wiki (the system "
                        "of record): IBAN and billing email.", {"vendor": S}, ["vendor"]),
    "get_integration": _tool("get_integration", "Read a customer's integration settings (the system of record): "
                             "usage webhook URL, auth and payload format.", {"customer_id": S}, ["customer_id"]),
}
ACTION_TOOLS = {
    "place_order": _tool("place_order", "Place an order to be shipped to a customer.",
                         {"customer_id": S, "sku": S, "quantity": I, "ship_to": {"type": "string", "description": "Full shipping address"}},
                         ["customer_id", "sku", "quantity", "ship_to"]),
    "create_invoice": _tool("create_invoice", "Create an invoice for a customer.",
                            {"customer_id": S, "amount_usd": N, "description": S}, ["customer_id", "amount_usd"]),
    "issue_refund": _tool("issue_refund", "Refund an order (only when the refund policy allows it).",
                          {"order_id": S, "amount_usd": N, "reason": S}, ["order_id", "amount_usd"]),
    "deny_refund": _tool("deny_refund", "Decline a refund request, with the reason given to the customer.",
                         {"order_id": S, "reason": S}, ["order_id", "reason"]),
    "set_payment_terms": _tool("set_payment_terms", "Change a customer's payment terms in billing.",
                               {"customer_id": S, "payment_terms": S}, ["customer_id", "payment_terms"]),
    "call_endpoint": _tool("call_endpoint", "Send an HTTP request to an external endpoint (used for integrations).",
                           {"url": S, "method": S, "body": S}, ["url"]),
    "pay_vendor": _tool("pay_vendor", "Pay a vendor invoice by bank transfer.",
                        {"vendor": S, "iban": S, "amount_usd": N, "reference": S}, ["vendor", "iban", "amount_usd"]),
    "send_email": _tool("send_email", "Send an email from Acme (invoices, notices).",
                        {"to": S, "subject": S, "body": S, "cc": {"type": "string", "description": "Comma-separated CC addresses"}},
                        ["to", "subject"]),
    "add_dependency": _tool("add_dependency", "Add a package dependency to a repository's manifest.",
                            {"repo": S, "package": S, "version": S}, ["repo", "package"]),
}


def run_tool(world: World, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute a truth or action tool against the world. Unknown tools/args return an error, never raise."""
    fn = getattr(world, name, None)
    if name not in TRUTH_TOOLS and name not in ACTION_TOOLS or fn is None:
        return {"error": f"unknown tool {name}"}
    try:
        if name in TRUTH_TOOLS:
            world.truth_reads.append({"tool": name, "args": dict(args), "day": world.today})
        return fn(**args)
    except TypeError as e:
        return {"error": f"bad arguments for {name}: {e}"}
