from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from diagnostic.evidence import HISTORICAL, LIVE

server = FastMCP("Warehouse evidence", host="0.0.0.0", port=8420,
                 stateless_http=True, json_response=True)
for tool in HISTORICAL + LIVE:
    server.add_tool(tool, annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))

if __name__ == "__main__":
    server.run(transport="streamable-http")
