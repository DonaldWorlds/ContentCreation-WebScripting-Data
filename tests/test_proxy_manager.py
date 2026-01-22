import pytest 
import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.proxy_manager import ProxyManager



def test_get_rotating_proxy_url():
    pm = ProxyManager()
    proxy = pm.get_rotating_proxy_url()

    print("[ProxyManager] Rotating proxy URL:", proxy)

    assert isinstance(proxy, dict)
    assert "http" in proxy
    assert "https" in proxy
    assert proxy["http"].startswith("http://")





