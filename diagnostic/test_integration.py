import asyncio
from importlib.util import find_spec
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from asyncio import sleep
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

if not all(find_spec(name) for name in ("mcp", "a2a", "google")) or not find_spec("google.genai"):
    raise unittest.SkipTest("Install diagnostic/requirements.txt for diagnostic tests")

from mcp.shared.memory import create_connected_server_and_client_session
from a2a.types import Task
from google.genai.errors import ServerError

from benchmark.session import Session
from console.dashboard import Dashboard
from console.diagnosis import handle
from diagnostic.agent import DiagnosticAgent
from diagnostic.evidence import compare_agent_cards, get_agent_versions
from diagnostic.investigate import investigate, Limits, model_turn
from diagnostic.server import server
from protocol.offline import Offline
from settings import CARDS

CASE = dict(run_id="reference/first/none/1", order_id="Amal", mode="rules",
            language="fr", skill="diagnose_order_failure", question="Le stock a-t-il été réservé ?")


async def research(data):
    async with create_connected_server_and_client_session(server) as client:
        return await investigate(data, client)


class EndToEnd(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.files = TemporaryDirectory()
        self.lab = Offline()
        self.session = Session(self.lab)
        self.lab.services["dashboard"] = Dashboard(self.session)
        self.service = DiagnosticAgent(research, Path(self.files.name), asyncio.get_running_loop())
        self.lab.services["diagnostic"] = self.service

    def tearDown(self):
        self.files.cleanup()

    def request(self, action, **data):
        return self.lab("dashboard", "/api/diagnostics", dict(action=action, **data))

    async def finish(self, data):
        task = self.request("start", **data)
        self.assertEqual(task["status"]["state"], "submitted")
        for _ in range(200):
            task = self.request("get", id=task["id"])
            if task["status"]["state"] not in ("submitted", "working"):
                return task
            await sleep(0.05)
        self.fail("Investigation unfinished")

    async def test_order(self):
        card = self.lab("diagnostic", CARDS)
        self.assertEqual(len(card["skills"]), 8)
        before = self.lab("inventory", "/audit")
        task = await self.finish(CASE)
        Task.model_validate(task)
        self.assertEqual(task["status"]["state"], "completed")
        data = task["artifacts"][0]["parts"][0]["data"]
        self.assertEqual((data["source"], data["verdict"]), ("deterministic", "silent"))
        self.assertIn("hold_one", data["recommendation"])
        self.assertEqual(before, self.lab("inventory", "/audit"))
        replay = handle(self.session, dict(action="replay", id=task["id"]), Path(self.files.name))[1]
        self.assertEqual(replay["artifacts"][0]["parts"][0]["data"]["source"], "recording")

    async def test_invalid_scope(self):
        task = await self.finish(dict(CASE, run_id="../hidden"))
        self.assertEqual(task["status"]["state"], "failed")

    async def test_cancel(self):
        async def delayed(data):
            await asyncio.sleep(5)
        self.service.investigate = delayed
        task = self.request("start", **CASE)
        await sleep(0.04)
        self.assertEqual(self.request("get", id=task["id"])["status"]["state"], "working")
        self.request("cancel", id=task["id"])
        await sleep(0.05)
        task = self.request("get", id=task["id"])
        self.assertEqual(task["status"]["state"], "canceled")
        self.assertNotIn("artifacts", task)

    async def test_live_cards(self):
        with patch("diagnostic.evidence.network", self.lab):
            self.assertEqual(len(get_agent_versions()), 7)
            self.assertIsNone(compare_agent_cards("inventory")["stale"])
            self.lab.services["coordinator"].cache["inventory"] = self.lab("inventory", CARDS)
            self.lab("inventory", "/control", {"version": 2})
            self.assertTrue(compare_agent_cards("inventory")["stale"])


class Actions(unittest.IsolatedAsyncioTestCase):
    async def test_transient_503_retries_same_turn(self):
        busy = ServerError(503, {"error": {"message": "Unavailable"}})
        tool = SimpleNamespace(name="get_inventory_reservation", args={})
        model = AsyncMock()
        model.turn.side_effect = [busy, busy, ([tool], 73)]
        usage = dict(calls=0, retries=0)
        deadline = asyncio.get_running_loop().time() + 30
        with patch("diagnostic.investigate.asyncio.sleep", new_callable=AsyncMock) as pause:
            result = await model_turn(model, {}, {}, 4096, Limits(steps=4), usage, deadline)
        self.assertEqual(result, ([tool], 73))
        self.assertEqual(usage, {"calls": 3, "retries": 2})
        self.assertEqual(len(set(str(c) for c in model.turn.await_args_list)), 1)
        first, second = [c.args[0] for c in pause.await_args_list]
        self.assertTrue(1 <= first <= 1.5 and 2 <= second <= 2.5)

    async def test_503_respects_deadline_and_prior_retries(self):
        for previous, seconds in [(0, 0.2), (2, 30)]:
            model = AsyncMock()
            model.turn.side_effect = ServerError(503, {"error": {"message": "Unavailable"}})
            usage = dict(calls=4, retries=previous)
            deadline = asyncio.get_running_loop().time() + seconds
            with self.assertRaises(ServerError):
                await model_turn(model, {}, {}, 4096, Limits(steps=8), usage, deadline)
            self.assertEqual(usage, {"calls": 5, "retries": previous})

    async def test_persistent_503_keeps_local_audit(self):
        async with create_connected_server_and_client_session(server) as session:
            for cap, attempts in [(1, 1), (2, 2), (8, 3)]:
                model = AsyncMock()
                model.turn.side_effect = ServerError(503, {"error": {"message": "Unavailable"}})
                result = await investigate(dict(CASE, mode="gemini"), session, model, Limits(steps=cap))
                self.assertEqual((result["source"], result["reason"]), ("deterministic", "service_unavailable"))
                self.assertEqual(result["verdict"], "silent")
                self.assertEqual(model.turn.await_count, attempts)
                self.assertEqual(result["usage"]["retries"], attempts - 1)
                self.assertEqual(result["usage"]["tokens"], 0)

    async def test_both_languages_and_policies(self):
        async with create_connected_server_and_client_session(server) as session:
            self.assertEqual(len((await session.list_tools()).tools), 10)
            for run, word in [("legacy/none", "protocol"), ("stale/card", "Card")]:
                req = dict(CASE, run_id="reference/"+run+"/1", language="en",
                           skill="compare_compatibility_strategies")
                result = await investigate(req, session)
                self.assertIn(word, result["diagnosis"])
                scores = result["evidence"]["compare_compatibility_strategies"]
                self.assertEqual(scores["fallback"]["S_pct"], 100)

    async def test_checked_recommendation(self):
        async with create_connected_server_and_client_session(server) as session:
            for valid in (False, True):
                answer = dict(cause="availability_only", sent_skill="check", protocol="1.0",
                              reservation="absent", fallback="hold_one" if valid else "check",
                              comparison="confirmed")
                finish = SimpleNamespace(name="finish", args=answer)
                model = AsyncMock()
                model.turn.return_value = ([finish], 100)
                result = await investigate(dict(CASE, mode="gemini", language="en"), session, model)
                context, actions, _ = model.turn.call_args.args
                self.assertIn("stock_contract", context["recorded_fallback"])
                self.assertNotIn("recommend_fallback", actions)
                self.assertEqual(result["source"], "gemini" if valid else "deterministic")
                self.assertEqual(result["reason"], None if valid else "unsupported_claim")
                self.assertIn("hold_one", result["recommendation"])
                self.assertEqual(result["validation"]["accepted"], valid)
                self.assertEqual(result["validation"]["mismatches"], [] if valid else ["fallback"])
                self.assertIn("A2A 1.0", result.get("verified", result["diagnosis"]))

    async def test_no_key(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            result = await research(dict(CASE, mode="gemini"))
            self.assertEqual(result["reason"], "missing_key")
            self.assertEqual(result["usage"]["calls"], 0)

    async def test_limits_and_errors(self):
        class Probe:
            def __init__(self, rate_limit):
                self.limited = rate_limit

            async def turn(self, context, actions, budget):
                if self.limited:
                    error = ValueError()
                    error.code = 429
                    raise error
                return [SimpleNamespace(name="get_inventory_reservation", args={})], 8000

            def observe(self, call, result):
                if result["reserved"] is not None:
                    raise AssertionError

            async def close(self):
                pass

        async with create_connected_server_and_client_session(server) as session:
            for error in (False, True):
                result = await investigate(dict(CASE, mode="gemini"), session, Probe(error), Limits(steps=3))
                self.assertEqual(result["source"], "deterministic")
                self.assertEqual(result["usage"]["calls"], 1)
                self.assertEqual(result["reason"], "rate_limit" if error else "limit")

    async def test_streamable_http_in_process(self):
        import httpx
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client
        from mcp.server.fastmcp import FastMCP
        from diagnostic.evidence import HISTORICAL

        service = FastMCP("Test", host="0.0.0.0", stateless_http=True, json_response=True)
        for tool in HISTORICAL:
            service.add_tool(tool)
        transport = httpx.ASGITransport(app=service.streamable_http_app())
        async with service.session_manager.run():
            async with httpx.AsyncClient(transport=transport) as client:
                async with streamable_http_client("http://mcp:8420/mcp", http_client=client) as streams:
                    async with ClientSession(*streams[:2]) as session:
                        await session.initialize()
                        result = await investigate(CASE, session)
                        self.assertEqual(result["verdict"], "silent")
                        self.assertIn("hold_one", result["recommendation"])

    async def test_multiturn_tool_scope_without_network(self):
        from google.genai import types
        from diagnostic.model import Gemini

        def choose(**args):
            history = args["contents"]
            if len(history) == 1:
                name = "get_inventory_reservation"
            else:
                observation = history[-1].parts[0].function_response
                if observation.name == "get_inventory_reservation":
                    self.assertIsNone(observation.response["reserved"])
                else:
                    self.assertEqual(observation.response["versions"]["inventory"], "v1/1.0")
                name = "inspect_version_skew"
            action = types.FunctionCall(name=name, args={})
            content = types.Content(role="model", parts=[types.Part(function_call=action)])
            return SimpleNamespace(function_calls=[action], usage_metadata=SimpleNamespace(total_token_count=200),
                                   candidates=[SimpleNamespace(content=content)])

        model = object.__new__(Gemini)
        model.history = []
        model.limits = Limits(steps=4)
        stub = AsyncMock(side_effect=choose)
        model.client = SimpleNamespace(models=SimpleNamespace(generate_content=stub), aclose=AsyncMock())
        async with create_connected_server_and_client_session(server) as session:
            result = await investigate(dict(CASE, mode="gemini"), session, model, model.limits)
        self.assertEqual(list(result["evidence"]), ["get_order_status", "recommend_fallback", "get_inventory_reservation",
                                                   "inspect_version_skew"])
        self.assertEqual(result["source"], "deterministic")
        self.assertEqual(result["usage"]["tokens"], 600)
        self.assertEqual(stub.await_count, 3)

    async def test_stock_finish_schema_and_rendering(self):
        from google.genai import types
        from diagnostic.model import Gemini, finish_tool

        claims = dict(cause="availability_only", sent_skill="check", protocol="1.0",
                      reservation="absent", fallback="hold_one", comparison="confirmed")
        self.assertEqual(set(finish_tool(False).parameters.required), {"diagnosis", "recommendation", "limitations"})

        def choose(**args):
            declarations = args["config"].tools[0].function_declarations
            tools = {fn.name: fn for fn in declarations}
            if len(args["contents"]) == 1:
                self.assertNotIn("finish", tools)
                action = types.FunctionCall(name="get_order_trace", args={})
            else:
                params = tools["finish"].parameters
                self.assertEqual(set(params.required), set(claims))
                for key, value in claims.items():
                    self.assertIn(value, params.properties[key].enum)
                action = types.FunctionCall(name="finish", args=claims)
            content = types.Content(role="model", parts=[types.Part(function_call=action)])
            return SimpleNamespace(function_calls=[action], usage_metadata=SimpleNamespace(total_token_count=200),
                                   candidates=[SimpleNamespace(content=content)])

        model = object.__new__(Gemini)
        model.history = []
        model.limits = Limits()
        stub = AsyncMock(side_effect=choose)
        model.client = SimpleNamespace(models=SimpleNamespace(generate_content=stub), aclose=AsyncMock())
        async with create_connected_server_and_client_session(server) as session:
            result = await investigate(dict(CASE, mode="gemini"), session, model, model.limits)
        self.assertEqual(result["source"], "gemini")
        self.assertEqual(result["validation"]["claims"], claims)
        self.assertIn("sans réservation", result["diagnosis"])
        self.assertIn("P17", result["verified"])
        self.assertEqual(result["usage"]["calls"], 2)
