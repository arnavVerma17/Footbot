"""Run the artifact-independent pytest subset with Python networking restricted.

This restricts Python sockets and Requests before importing test dependencies.
It is defense in depth, not an operating-system-level network sandbox. The
source-only subset excludes tests that create Git commits or call providers.
"""

import ipaddress
import socket
import sys


def loopback_host(host):
    if host in (None, "localhost", b"localhost"):
        return True
    try:
        if isinstance(host, bytes):
            host = host.decode("ascii")
        return ipaddress.ip_address(host).is_loopback
    except (ValueError, TypeError, UnicodeError):
        return False


def restrict_network():
    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo
    real_sendto = socket.socket.sendto

    def check_address(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6) and not (
                isinstance(address, tuple) and loopback_host(address[0]) and address[0] is not None):
            raise OSError("Non-loopback networking is disabled in source-only tests")

    def connect(sock, address):
        check_address(sock, address)
        return real_connect(sock, address)

    def connect_ex(sock, address):
        check_address(sock, address)
        return real_connect_ex(sock, address)

    def sendto(sock, data, *args):
        check_address(sock, args[-1])
        return real_sendto(sock, data, *args)

    def getaddrinfo(host, *args, **kwargs):
        if not loopback_host(host):
            raise OSError("External name resolution is disabled in source-only tests")
        return real_getaddrinfo(host, *args, **kwargs)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.socket.sendto = sendto
    socket.getaddrinfo = getaddrinfo


if __name__ == "__main__":
    restrict_network()
    import requests

    def reject_http(*args, **kwargs):
        raise AssertionError("HTTP requests are disabled in source-only tests")

    requests.sessions.Session.request = reject_http
    import pytest
    raise SystemExit(pytest.main(sys.argv[1:]))
