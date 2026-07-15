"""
conftest.py — pytest configuration and fixtures.

Integration tests require --mac argument. Mark with @pytest.mark.integration.
"""

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--mac", default=None, help="BLE device MAC for integration tests")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "integration: requires live BLE device (--mac)")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    mac = config.getoption("--mac")
    skip_integration = pytest.mark.skip(reason="Pass --mac <addr> to run integration tests")
    for item in items:
        if "integration" in item.keywords and not mac:
            item.add_marker(skip_integration)


@pytest.fixture
def device_mac(request: pytest.FixtureRequest) -> str:
    mac = request.config.getoption("--mac")
    if not mac:
        pytest.skip("Requires --mac argument")
    return mac  # type: ignore[return-value]
