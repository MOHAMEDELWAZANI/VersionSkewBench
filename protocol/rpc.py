from uuid import uuid4

from protocol import legacy


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def message(role, data):
    return {
        "role": role, "messageId": str(uuid4()),
        "parts": [{"data": data, "mediaType": "application/json"}],
    }


def request(protocol, data):
    number = str(uuid4())
    if protocol == "0.3":
        return legacy.request(number, data)
    return {
        "jsonrpc": "2.0", "id": number, "method": "SendMessage",
        "params": {"message": message("ROLE_USER", data)},
    }


def read_request(body, protocol, header):
    if not isinstance(body, dict) or body.get("jsonrpc") != "2.0" or "id" not in body:
        raise RpcError(-32600, "Invalid JSON-RPC request")
    if header != protocol:
        raise RpcError(-32009, "Unsupported A2A version")
    method = "message/send" if protocol == "0.3" else "SendMessage"
    if body.get("method") != method:
        raise RpcError(-32601, "Unknown method")
    try:
        if protocol == "0.3":
            body = legacy.checked("request", body)
        msg = body["params"]["message"]
        role = "user" if protocol == "0.3" else "ROLE_USER"
        data = msg["parts"][0]["data"]
        if not msg["messageId"] or msg["role"] != role or not isinstance(data, dict):
            raise ValueError
        if not isinstance(data["order"]["id"], str) or not isinstance(data["skill"], str):
            raise ValueError
        return data
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        raise RpcError(-32602, "Expected one warehouse order in a data part") from exc


def response(number, protocol, data):
    result = {"message": message("ROLE_AGENT", data)}
    if protocol == "0.3":
        result = legacy.message("agent", data)
    return {"jsonrpc": "2.0", "id": number, "result": result}


def call(link, target, protocol, data):
    body = request(protocol, data)
    reply = link(target, "/rpc", body, protocol)
    if reply.get("id") != body["id"] or reply.get("jsonrpc") != "2.0":
        raise RpcError(-32006, "Mismatched RPC response")
    if "error" in reply:
        raise RpcError(reply["error"]["code"], reply["error"]["message"])
    try:
        result = reply["result"]
        msg = result if protocol == "0.3" else result["message"]
        if msg["role"] != ("agent" if protocol == "0.3" else "ROLE_AGENT"):
            raise ValueError
        return msg["parts"][0]["data"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise RpcError(-32006, "Invalid agent response") from exc
