with open('crawler.py', 'r', encoding='utf-8') as f:
    text = f.read()

bad_init = """        is_redirect = False
        is_redirect_loop = False
        is_waf_challenge = False

        start_time = time.perf_counter()"""

good_init = """        is_redirect = False
        is_redirect_loop = False
        is_waf_challenge = False
        row_issues = []

        start_time = time.perf_counter()"""

text = text.replace(bad_init, good_init)

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(text)
