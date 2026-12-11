"""HTTPS provider transport with public-address validation and DNS pinning."""
import http.client
import ipaddress
import socket


class BlockedEndpoint(ValueError):
    pass


def public_ip(value):
    address = ipaddress.ip_address(value)
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    if isinstance(address, ipaddress.IPv6Address) and any(address in ipaddress.ip_network(block)
            for block in ("64:ff9b::/96", "64:ff9b:1::/48", "2001::/32", "2002::/16")):
        raise BlockedEndpoint("REMOTE_ENDPOINT_BLOCKED")
    if not address.is_global or address.is_multicast or address.is_reserved or getattr(address, "scope_id", None):
        raise BlockedEndpoint("REMOTE_ENDPOINT_BLOCKED")
    return str(address)


def validate_authority(host):
    name = host.lower().rstrip(".")
    if "::" in name or "." in name:
        try:
            ipaddress.ip_address(name)
        except ValueError:
            pass
        else:
            public_ip(name)
            return
    if ("." not in name or name.endswith((".localhost", ".local", ".internal", ".localdomain", ".home.arpa"))
            or not all(part and part.isascii() and part[0].isalnum() and part[-1].isalnum()
                       and all(c.isalnum() or c == "-" for c in part) for part in name.split("."))):
        raise BlockedEndpoint("REMOTE_ENDPOINT_BLOCKED")


def provider_connection(endpoint, timeout):
    scheme, host, port, _ = endpoint
    if scheme == "http" and host == "127.0.0.1":
        return http.client.HTTPConnection(host, port, timeout=timeout)
    if scheme != "https":
        raise BlockedEndpoint("REMOTE_ENDPOINT_BLOCKED")
    validate_authority(host)
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    pins = tuple(dict.fromkeys(public_ip(row[4][0]) for row in addresses))
    if not pins:
        raise OSError("No provider address")
    client = http.client.HTTPSConnection(host, port, timeout=timeout)

    def pinned_socket(_address, connection_timeout, source_address=None):
        family = socket.AF_INET6 if ":" in pins[0] else socket.AF_INET
        stream = socket.socket(family, socket.SOCK_STREAM)
        try:
            stream.settimeout(connection_timeout)
            if source_address:
                stream.bind(source_address)
            stream.connect((pins[0], port))
            return stream
        except BaseException:
            stream.close()
            raise

    # HTTPSConnection still supplies its original hostname to TLS certificate validation and SNI.
    client._create_connection = pinned_socket
    return client
