import asyncio
import json
import os
from contextlib import asynccontextmanager
from random import uniform

from google.genai.errors import ServerError
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from diagnostic.evidence import HISTORICAL
from diagnostic.grounding import describe_finding, validate_stock, verified_stock
from diagnostic.model import Gemini, Limits

ACTIONS = {fn.__name__: fn.__doc__ for fn in HISTORICAL}
MAX_RETRIES = 2


async def model_turn(model, context, actions, remaining, limits, usage, deadline):
    while True:
        usage["calls"] += 1
        try:
            return await model.turn(context, actions, remaining)
        except ServerError as exc:
            if exc.code != 503 or usage["calls"] >= limits.steps or usage["retries"] >= MAX_RETRIES:
                raise
            delay = 2 ** usage["retries"] + uniform(0, 0.5)
            if asyncio.get_running_loop().time() + delay >= deadline:
                raise
            await asyncio.sleep(delay)
            usage["retries"] += 1


@asynccontextmanager
async def connection():
    url = os.getenv("MCP_URL", "http://mcp:8420/mcp")
    async with streamable_http_client(url) as (reader, writer, _):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            yield session


def fallback(evidence, french):
    status = evidence["get_order_status"]
    skew = evidence.get("inspect_version_skew", {}).get("cards", {})
    stale = [k for k, v in skew.items() if v["stale_at_use"]]
    if stale:
        fr, en = "Carte utilisée différente de la version de l’étape", "Card differs from the recorded stage"
        suffix = " · " + ", ".join(stale)
    elif status["code"] in (-32009, -32601):
        fr, en = "Protocole ou méthode RPC incompatible", "Incompatible protocol or RPC method"
        suffix = " · " + str(status["code"])
    elif status["bad_stock"] and status["status"] == "confirmed":
        fr, en = "Confirmation incohérente avec le registre du stock", "Confirmation conflicts with inventory"
        suffix = ""
    elif status["bad_stock"]:
        fr, en = "Stock modifié malgré une commande non confirmée", "Stock changed on an unconfirmed order"
        suffix = ""
    elif status["verdict"] == "correct":
        fr, en = "Décision conforme à la référence", "Outcome matches the reference"
        suffix = ""
    else:
        fr, en = "Écart métier ou délégation interrompue", "Business discrepancy or interrupted delegation"
        suffix = " · " + ", ".join(status["issues"])
    plans = evidence.get("recommend_fallback", {}).get("plans", {})
    options = [f"{name} → {p['operation']} (A2A {p['protocol']})"
               for name, p in plans.items() if p["decision"] == "fallback"]
    action = ("Relire les cartes et vérifier le registre avant toute nouvelle tentative."
              if french else "Refresh cards and verify the ledger before retrying.")
    limit = ("Lot observé uniquement. Les cartes peuvent changer après lecture."
             if french else "Observed batch only. Cards can change after discovery.")
    contract = evidence.get("recommend_fallback", {}).get("stock_contract")
    if contract:
        checked = verified_stock(contract, french)
        fr = en = checked["diagnosis"]
        action = checked["recommendation"]
        limit = checked["limitations"]
        options = [option for option in options if not option.startswith("inventory →")]
    summary = evidence.get("compare_compatibility_strategies")
    if summary:
        scores = [f"{policy} {m['mixed_correct']}/{m['mixed']}" for policy, m in summary.items()]
        suffix += (" · Décisions correctes en versions mixtes · " if french else " · Correct mixed outcomes · ")
        suffix += ", ".join(scores)
    return dict(diagnosis=(fr if french else en) + suffix,
                recommendation=" ".join([action, *options]),
                limitations=limit)


async def investigate(request, session, model=None, limits=None):
    limits = limits or Limits()
    scope = {key: request[key] for key in ("run_id", "order_id")}
    evidence = {}
    usage = dict(calls=0, retries=0, tokens=0, steps=0)
    french = request["language"] == "fr"

    async def observe(name):
        if name not in ACTIONS:
            raise ValueError("Unknown action")
        if name not in evidence:
            result = await session.call_tool(name, arguments=scope)
            if result.isError:
                raise ValueError("Evidence unavailable")
            data = result.structuredContent
            evidence[name] = data if data is not None else json.loads(result.content[0].text)
            usage["steps"] += 1
        return evidence[name]

    status = await observe("get_order_status")
    contract = None
    if status["verdict"] == "silent" and limits.steps >= 2:
        contract = (await observe("recommend_fallback")).get("stock_contract")
    reason = "rules_selected"
    report = None
    validation = None
    if request["mode"] == "gemini":
        reason = "missing_key"
        try:
            if model is None and os.getenv("GEMINI_API_KEY"):
                model = Gemini(os.environ["GEMINI_API_KEY"], limits)
            if model:
                context = {"question": request["question"], "language": request["language"],
                           "skill": request["skill"], "audit": status}
                if "recommend_fallback" in evidence:
                    context["recorded_fallback"] = evidence["recommend_fallback"]
                reason = "limit"
                async with asyncio.timeout(limits.timeout * 0.8) as window:
                    while usage["calls"] < limits.steps:
                        remaining = limits.tokens - usage["tokens"]
                        if remaining < 512:
                            break
                        actions = {k: v for k, v in ACTIONS.items()
                                   if k not in evidence and usage["steps"] < limits.steps}
                        if usage["calls"] + 1 == limits.steps and len(evidence) >= 2:
                            actions = {}
                        calls, tokens = await model_turn(
                            model, context, actions, remaining, limits, usage, window.when())
                        usage["tokens"] += tokens
                        if tokens > remaining:
                            break
                        if len(calls) != 1:
                            raise ValueError("One action required")
                        call = calls[0]
                        if call.name == "finish":
                            if len(evidence) < 2:
                                raise ValueError("Insufficient evidence")
                            if contract:
                                validation = validate_stock(call.args, evidence)
                                if not validation["accepted"]:
                                    reason = "unsupported_claim"
                                    break
                                report = fallback(evidence, french)
                                report["verified"] = report["diagnosis"]
                                report["diagnosis"] = describe_finding(validation["claims"], french)
                            else:
                                required = ("diagnosis", "recommendation", "limitations")
                                if not all(isinstance(call.args.get(k), str) and call.args[k].strip() for k in required):
                                    raise ValueError("Incomplete report")
                                report = {k: call.args[k][:1400] for k in required}
                            reason = None
                            break
                        if call.name not in actions or call.args:
                            raise ValueError("Invalid action")
                        model.observe(call, await observe(call.name))
        except TimeoutError:
            reason = "timeout"
        except Exception as exc:
            reason = {429: "rate_limit", 404: "model_unavailable", 403: "access_denied",
                      503: "service_unavailable"}.get(getattr(exc, "code", 0), "model_error")
        finally:
            if model:
                await model.close()
    if report is None:
        tools = ["get_order_trace", "inspect_version_skew", "get_inventory_reservation", "recommend_fallback"]
        if request["skill"] in ("compare_compatibility_strategies", "explain_experiment", "generate_diagnostic_report"):
            tools.insert(0, "compare_compatibility_strategies")
        for name in tools:
            if usage["steps"] >= limits.steps:
                break
            await observe(name)
        report = fallback(evidence, french)
    if validation is not None:
        report["validation"] = validation
    return dict(**scope, **report, source="gemini" if reason is None else "deterministic",
                model=limits.model if usage["calls"] else None, reason=reason,
                verdict=status["verdict"], evidence=evidence, usage=usage)


async def run(request):
    limits = Limits()
    async with asyncio.timeout(limits.timeout):
        async with connection() as session:
            return await investigate(request, session, limits=limits)
