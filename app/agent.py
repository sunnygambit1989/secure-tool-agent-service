import re
from dataclasses import dataclass

from fastapi import HTTPException
from langchain_core.tools import tool

from app.tools import Tools


@dataclass(frozen=True)
class PlannedCall:
    name: str
    arguments: dict[str, str]


class StubModel:
    """Deterministic demo model; it plans from user input only, never tool output."""

    _read_pattern = re.compile(r"^\s*read\s+file\s*:\s*(.+?)\s*$", re.IGNORECASE)
    _search_pattern = re.compile(r"^\s*search\s+notes\s*:\s*(.*?)\s*$", re.IGNORECASE)

    def plan(self, message: str) -> PlannedCall | None:
        if match := self._read_pattern.fullmatch(message):
            return PlannedCall("read_file", {"filename": match.group(1)})
        if match := self._search_pattern.fullmatch(message):
            return PlannedCall("search_notes", {"query": match.group(1)})
        return None

    def reply(self, message: str, tool_result: str | None) -> str:
        if tool_result is not None:
            return f"Tool result (untrusted data): {tool_result}"
        return f"Echo: {message}"


class Agent:
    def __init__(self, tools: Tools, model: StubModel | None = None) -> None:
        self.tools = tools
        self.model = model or StubModel()

        @tool
        def search_notes(query: str) -> str:
            """Search the local notes for a query."""
            return self.tools.search_notes(query)

        @tool
        def read_file(filename: str) -> str:
            """Read a UTF-8 file from the sandbox."""
            return self.tools.read_file(filename)

        self.registered_tools = {item.name: item for item in (search_notes, read_file)}

    def run(self, message: str, role: str) -> tuple[str, list[dict[str, object]]]:
        call = self.model.plan(message)
        if call is None:
            return self.model.reply(message, None), []

        if call.name == "read_file" and role != "admin":
            raise HTTPException(status_code=403, detail="Admin role required for read_file")

        selected_tool = self.registered_tools.get(call.name)
        if selected_tool is None:
            raise HTTPException(status_code=400, detail="Unknown tool")
        result = selected_tool.invoke(call.arguments)

        tool_calls: list[dict[str, object]] = [
            {"name": call.name, "arguments": call.arguments, "result": result}
        ]
        return self.model.reply(message, result), tool_calls
