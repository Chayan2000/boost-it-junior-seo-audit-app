with open('Boost It Junior.spec', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace("tmp_ret = collect_all('curl_cffi', 'playwright', 'playwright.sync_api')", "tmp_ret = collect_all('curl_cffi')\ndatas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]\ntmp_ret = collect_all('playwright')")

with open('Boost It Junior.spec', 'w', encoding='utf-8') as f:
    f.write(content)
print("Spec file fixed")
