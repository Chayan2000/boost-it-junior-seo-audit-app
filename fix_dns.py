with open('crawler.py', 'r', encoding='utf-8') as f:
    text = f.read()

bad_guard = """    # SSRF guard: block crawling of private/internal IPs (SEC-NET-01 / CWE-918)
    hostname = parsed.hostname or ""
    if hostname and not _is_safe_target_host(hostname):
        ui_queue.put({"type": "STATUS", "msg": f"s Blocked: '{hostname}' resolves to a private/internal IP address."})
        on_done(0, False)
        return"""

good_guard = """    # SSRF guard & DNS check
    hostname = parsed.hostname or ""
    if hostname:
        try:
            ip_str = socket.gethostbyname(hostname)
        except Exception:
            ui_queue.put({"type": "ERROR", "msg": f"Error: Could not resolve hostname '{hostname}'"})
            on_done(0, False, error=f"Could not resolve hostname '{hostname}'")
            return
            
        import ipaddress
        ip = ipaddress.ip_address(ip_str)
        if ip_str == "169.254.169.254" or (not ip.is_loopback and not hostname in ("localhost", "127.0.0.1") and (ip.is_link_local or ip.is_multicast or ip.is_reserved)):
            ui_queue.put({"type": "ERROR", "msg": f"Blocked: '{hostname}' resolves to a restricted IP address."})
            on_done(0, False, error="Restricted IP address")
            return"""

text = text.replace(bad_guard, good_guard)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(text)
