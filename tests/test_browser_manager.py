import pytest
import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.proxy_manager import ProxyManager

@pytest.mark.parametrize("url", ["https://httpbin.org/ip"])
def test_new_page_loads(page, url):
    # Initialize ProxyManager
    pm = ProxyManager()
    proxy_url = pm.get_rotating_proxy_url()["http"]  # get the HTTP proxy string

    # Launch a browser context with proxy
    browser_context = page.context
    browser_context = page.context.browser.new_context(proxy={"server": proxy_url})

    # Open new page
    new_page = browser_context.new_page()
    new_page.goto(url)

    # Verify page loaded content
    content = new_page.content()
    assert "origin" in content
    print("[Playwright] Page loaded content:", content)

    # Close context
    browser_context.close()
