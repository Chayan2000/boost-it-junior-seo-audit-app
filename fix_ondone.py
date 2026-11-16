with open('crawler.py', 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace('on_done(0, False, error=f"Could not resolve hostname \'{hostname}\'")', 'on_done(0, False)')
text = text.replace('on_done(0, False, error="Restricted IP address")', 'on_done(0, False)')

with open('crawler.py', 'w', encoding='utf-8') as f:
    f.write(text)
