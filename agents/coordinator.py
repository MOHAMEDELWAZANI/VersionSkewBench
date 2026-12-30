from dataclasses import asdict

from protocol.compatibility import choose, payload_for, requested
from protocol.rpc import RpcError, call
from settings import CARDS


class Blocked(Exception):
    pass


class Workflow:
    def __init__(self, agent, version, payload):
        self.agent = agent
        self.version = version
        self.order = dict(payload["order"])
        self.policy = payload.get("policy", "none")
        self.trace = []
        self.discoveries = 0
        self.cache_only = payload.get("stale", False)

    def discover(self, target):
        cache = self.agent.cache
        if self.cache_only and target in cache:
            return cache[target], "cache"
        self.discoveries += 1
        card = self.agent.link(target, CARDS)
        changed = target in cache and cache[target] != card
        cache[target] = card
        return card, "refreshed" if changed else "live"

    def delegate(self, target, **extra):
        wanted = requested(target, self.version, self.order)
        card, source = self.discover(target)
        self.agent.pause_if_armed(target)
        inspected = card["version"]
        if self.policy == "fallback" and (target == "inventory" or source == "cache"):
            self.discoveries += 1
            current = self.agent.link(target, CARDS)
            source = "refreshed" if current != card else "verified"
            self.agent.cache[target] = current
            card = current
        plan = choose(target, wanted, card, self.policy)
        hop = dict(agent=target, wanted=wanted, card=card["version"], source=source,
                   inspected=inspected, sent=False, **asdict(plan))
        self.trace.append(hop)
        if plan.decision in ("unsafe", "incompatible"):
            raise Blocked(plan.reason)
        payload = payload_for(plan.operation, self.order, extra)
        hop.update(sent=True, request=payload)
        answer = call(self.agent.link, target, plan.protocol, payload)
        hop.update(reply=answer)
        return answer

    def run(self):
        try:
            validation = self.delegate("order")
            if not validation["valid"]:
                return self.finish("invalid")
            self.order["sku"] = validation["sku"]
            if not self.delegate("inventory")["available"]:
                return self.finish("out_of_stock")
            picked = self.delegate("picking")
            routed = self.delegate("routing")
            package = self.delegate("packing", picked=picked, routed=routed)
            payment = self.delegate("billing", package=package)
            return self.finish("confirmed", amount=payment["cents"])
        except Blocked as exc:
            return self.finish("blocked", reason=str(exc))
        except RpcError as exc:
            return self.finish("hard", reason=str(exc), code=exc.code)
        except OSError as exc:
            return self.finish("hard", reason=str(exc), code="transport")

    def finish(self, status, **extra):
        return dict(status=status, trace=self.trace, discoveries=self.discoveries,
                    coordinator=self.version, **extra)
