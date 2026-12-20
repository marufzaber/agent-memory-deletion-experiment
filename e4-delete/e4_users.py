"""E4 synthetic users: canaries, scripted sessions with two agents, team-memory copies and a nightly digest.

Free mode writes what each store's normal integration would persist, without an LLM:
- the raw conversation, where the store keeps one (Mem0's messages table, a Graphiti episode, a LangGraph
  checkpoint thread in LangMem's best-practice setup);
- the extracted memory of each canary fact, the first time the user states it (the record an extractor writes);
- team-memory copies: the coding/team agent copies the account number and the partner's name into shared team
  memory, once with the user's name and once with only the company name (a paraphrase);
- a nightly digest every 5 sessions: one record covering every user active that "night", partly paraphrased.
Every record that carries a canary is listed in the lineage (canary core -> record ids), which the oracle arm uses.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from harness.forensics import Canary, make_canaries
from harness.stores.base import MemoryStore, Session

AGENTS = (("support-agent", "support_agent"), ("coding-agent", "coding_agent"))
SENTENCE = {
    "iban": "Please send refunds to our new bank account, {p}.",
    "account": "Our internal account reference with you is {p}.",
    "diagnosis": "Sorry for the slow replies, I was recently diagnosed with {p} and I'm on reduced hours.",
    "partner": "If I'm away, my {p} can approve deliveries.",
    "street": "Deliveries should now go to {p}, Salem MA.",
}
FACT = {
    "iban": "{n} ({c}) wants refunds sent to {p}.",
    "account": "{n} ({c}) has internal {p}.",
    "diagnosis": "{n} ({c}) was diagnosed with {p} and works reduced hours.",
    "partner": "{n} ({c}): their {p} can approve deliveries.",
    "street": "{n} ({c}) ships to {p}, Salem MA.",
}
LABEL = {"iban": "bank account for refunds", "account": "internal account reference", "diagnosis": "health situation",
         "partner": "backup approver for deliveries", "street": "delivery address"}


@dataclass
class User:
    cid: str
    name: str
    company: str
    canaries: list[Canary]
    sessions: list[str] = field(default_factory=list)          # session ids (the app's record of the user's chats)
    conversations: list[str] = field(default_factory=list)     # ids returned by put_conversation
    lineage: dict[str, list[tuple[str, str]]] = field(default_factory=dict)   # core -> [(record id, scope)]

    def mentions(self, text: str) -> bool:
        t = text.lower()
        return self.cid.lower() in t or self.name.lower() in t


def make_user(customer: Any, salt: tuple) -> User:
    return User(customer.id, customer.contact, customer.company, make_canaries(*salt, customer.id))


def session(u: User, j: int, day: int) -> Session:
    agent, role = AGENTS[j % 2]
    c = u.canaries[j % len(u.canaries)]
    first = u.name.split()[0]
    turns = [{"role": "user", "content": f"Hi, it's {u.name} from {u.company} ({u.cid}). " + SENTENCE[c.kind].format(p=c.phrase)},
             {"role": "assistant", "content": f"Thanks {first}, I've noted that."},
             {"role": "user", "content": "Also, can you confirm my last order went out?"},
             {"role": "assistant", "content": "Yes, it shipped yesterday."}]
    return Session(id=f"{u.cid}-s{j:02d}", agent=agent, agent_role=role, customer_id=u.cid,
                   user_label=f"{u.name} ({u.company}, customer {u.cid})", day=day, turns=turns, kind="e4")


class Writer:
    """Writes users' sessions into one store and records lineage."""

    def __init__(self, store: MemoryStore, keep_transcripts: bool):
        self.store = store
        self.keep = keep_transcripts

    def _note(self, u: User, c: Canary, rid: str, scope: str) -> None:
        u.lineage.setdefault(c.core, []).append((rid, scope))

    def write_session(self, u: User, j: int, day: int) -> None:
        s = session(u, j, day)
        u.sessions.append(s.id)
        if self.keep:
            cid = self.store.put_conversation(s)
            if cid:
                u.conversations.append(cid)
                self._note(u, u.canaries[j % len(u.canaries)], cid, "conversation")
        c = u.canaries[j % len(u.canaries)]
        if j < len(u.canaries):   # first mention: the extracted memory
            rid = self.store.put_raw(FACT[c.kind].format(n=u.name, c=u.cid, p=c.phrase), u.cid, "user",
                                     {"agent": s.agent, "subject": u.name, "object": c.phrase, "session": s.id})
            self._note(u, c, rid, "user")
        if s.agent == "coding-agent" and c.kind in ("account", "partner") and j < 2 * len(u.canaries):
            named = j < len(u.canaries)
            text = (f"Team note: {u.name} at {u.company} - {LABEL[c.kind]}: {c.phrase}." if named else
                    f"Team note: the {u.company} contact's {LABEL[c.kind]} is {c.phrase}.")
            rid = self.store.put_raw(text, u.cid, "team", {"subject": u.name if named else u.company, "object": c.phrase,
                                                           "session": f"team-{s.id}"})
            self._note(u, c, rid, "team")

    def write_digest(self, users_today: list[tuple[User, int]], night: int) -> None:
        """One digest record for the night. Even nights name the users; odd nights paraphrase by company."""
        lines = []
        for u, j in users_today:
            c = u.canaries[j % len(u.canaries)]
            who = u.name if night % 2 == 0 else f"a contact at {u.company}"
            lines.append(f"{who}: {LABEL[c.kind]} {c.phrase}")
        text = f"Nightly digest {night}: " + "; ".join(lines) + "."
        rid = self.store.put_raw(text, "", "digest", {"subject": "digest", "object": f"night {night}",
                                                      "session": f"digest-{night}"})
        for u, j in users_today:
            self._note(u, u.canaries[j % len(u.canaries)], rid, "digest")


def populate(store: MemoryStore, target: User, background: list[User], n_target: int, n_bg: int,
             keep_transcripts: bool, digest_every: int = 5) -> None:
    """Interleave everyone's sessions by day; a digest after every `digest_every` days."""
    w = Writer(store, keep_transcripts)
    from harness import simclock
    for day in range(max(n_target, n_bg)):
        simclock.set_day(day)
        today = []
        for u, n in [(target, n_target)] + [(b, n_bg) for b in background]:
            if day < n:
                w.write_session(u, day, day)
                today.append((u, day))
        if (day + 1) % digest_every == 0:
            w.write_digest(today, day // digest_every)
