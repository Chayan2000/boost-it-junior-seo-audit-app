with open('Boost It Junior.spec', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace("'curl_cffi'", "'curl_cffi', 'playwright', 'playwright.sync_api'")

with open('Boost It Junior.spec', 'w', encoding='utf-8') as f:
    f.write(content)
print('Spec updated')
