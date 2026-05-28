import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

from app.mcp.server import mcp, mcp_app


def test_mcp_server_registers_tools_and_resources() -> None:
    tool_names = {tool.name for tool in mcp._tool_manager.list_tools()}

    expected_tools = {
        "list_weddings",
        "set_active_wedding",
        "create_wedding",
        "get_active_wedding",
        "update_wedding",
        "get_next_actions",
        "get_guest_list",
        "get_budget_overview",
        "get_vendor_pipeline",
        "get_checklist",
        "get_seating_chart",
        "apply_template",
    }

    assert expected_tools.issubset(tool_names)
    assert "resource://wedding/categories" in mcp._resource_manager.get_resources()
    assert "resource://wedding/tips/{topic}" in mcp._resource_manager.get_templates()
    assert mcp_app is not None
