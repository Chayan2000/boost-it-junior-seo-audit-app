import re

with open('crawler.py', 'r', encoding='utf-8') as f:
    content = f.read()

target = r'''                elif is_html:
                    enc = resp\.encoding or getattr\(resp, "apparent_encoding", None\) or "utf-8"
                    raw_bytes = b""\.join\(chunks\)
                    try:
                        html = raw_bytes\.decode\(enc, errors="replace"\)
                    except Exception:
                        html = raw_bytes\.decode\("utf-8", errors="replace"\)'''

replacement = r'''                elif is_html:
                    if settings.get("js_rendering", False):
                        try:
                            pw_ctx = get_pw_context(_CRAWL_UA)
                            if pw_ctx:
                                pw_page = pw_ctx.new_page()
                                pw_page.goto(final_url, wait_until="networkidle", timeout=15000)
                                html = pw_page.content()
                                pw_page.close()
                        except Exception as e:
                            logger.error(f"Playwright error for {url}: {e}")
                            
                    if not html:
                        enc = resp.encoding or getattr(resp, "apparent_encoding", None) or "utf-8"
                        raw_bytes = b"".join(chunks)
                        try:
                            html = raw_bytes.decode(enc, errors="replace")
                        except Exception:
                            html = raw_bytes.decode("utf-8", errors="replace")'''

content = re.sub(target, replacement, content)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("crawler.py patched for playwright")
