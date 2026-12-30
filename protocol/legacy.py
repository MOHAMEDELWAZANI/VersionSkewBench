from uuid import uuid4

try:
    from a2a.types import AgentCard, Message, SendMessageRequest
except ImportError:
    SendMessageRequest = None

ENGINE = "a2a-sdk 0.3.22" if SendMessageRequest else "local 0.3 codec"


def checked(kind, value):
    if SendMessageRequest is None:
        return value
    model = {"card": AgentCard, "message": Message, "request": SendMessageRequest}[kind]
    return model.model_validate(value).model_dump(mode="json", by_alias=True, exclude_none=True)


def message(role, data):
    return checked("message", {
        "kind": "message", "role": role, "messageId": str(uuid4()),
        "parts": [{"kind": "data", "data": data}],
    })


def request(number, data):
    return checked("request", {
        "jsonrpc": "2.0", "id": number, "method": "message/send",
        "params": {"message": message("user", data)},
    })
