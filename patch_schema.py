import re

with open('auditor.py', 'r', encoding='utf-8') as f:
    text = f.read()

microdata_rdfa_logic = """
        # Microdata extraction
        for elem in soup.find_all(attrs={"itemtype": True}):
            itemtype = elem.get("itemtype", "")
            if "schema.org" in itemtype.lower():
                t = itemtype.split("/")[-1].strip()
                if t:
                    has_valid_schema = True
                    found_types.append(t)
        
        # RDFa extraction
        for elem in soup.find_all(attrs={"typeof": True}):
            typeof = elem.get("typeof", "")
            if "schema:" in typeof.lower() or "schema.org" in typeof.lower():
                t = typeof.split(":")[-1].split("/")[-1].strip()
                if t:
                    has_valid_schema = True
                    found_types.append(t)
"""

# Insert this after the loop over schema_scripts
text = text.replace('        if has_valid_schema or found_types:', microdata_rdfa_logic + '\n        if has_valid_schema or found_types:')

# Wait, has_valid_schema and found_types are defined *inside* `if schema_scripts:` right now!
# Let's fix that block entirely.
old_schema_block = """    schema_scripts = soup.find_all("script", type="application/ld+json")
    if schema_scripts:
        found_types = []
        has_valid_schema = False
        for s in schema_scripts:
            text = s.get_text().strip()
            if text:
                try:
                    data = _json.loads(text)
                    has_valid_schema = True
                    found_types.extend(_extract_schema_types(data))
                except Exception:
                    pass
        if has_valid_schema or found_types:
            row["has_schema"] = True
        deduped = []
        for t in found_types:
            if t and t not in deduped:
                deduped.append(t)
        row["schema_types"] = ", ".join(deduped)"""

new_schema_block = """    found_types = []
    has_valid_schema = False
    
    # JSON-LD
    schema_scripts = soup.find_all("script", type="application/ld+json")
    for s in schema_scripts:
        text = s.get_text().strip()
        if text:
            try:
                data = _json.loads(text)
                has_valid_schema = True
                found_types.extend(_extract_schema_types(data))
            except Exception:
                pass
                
    # Microdata
    for elem in soup.find_all(attrs={"itemtype": True}):
        itemtype = elem.get("itemtype", "")
        if isinstance(itemtype, list): itemtype = itemtype[0]
        if "schema.org" in itemtype.lower():
            t = itemtype.split("/")[-1].strip()
            if t:
                has_valid_schema = True
                found_types.append(t)
                
    # RDFa
    for elem in soup.find_all(attrs={"typeof": True}):
        typeof = elem.get("typeof", "")
        if isinstance(typeof, list): typeof = typeof[0]
        if "schema:" in typeof.lower() or "schema.org" in typeof.lower():
            t = typeof.split(":")[-1].split("/")[-1].strip()
            if t:
                has_valid_schema = True
                found_types.append(t)
                
    if has_valid_schema or found_types:
        row["has_schema"] = True
    deduped = []
    for t in found_types:
        if t and t not in deduped:
            deduped.append(t)
    row["schema_types"] = ", ".join(deduped)"""

text = text.replace(old_schema_block, new_schema_block)

with open('auditor.py', 'w', encoding='utf-8') as f:
    f.write(text)
