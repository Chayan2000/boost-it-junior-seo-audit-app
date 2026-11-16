with open('boost_it/ui/views/main_window.py', 'r', encoding='utf-8') as f:
    text = f.read()

bad_drain = """            if event.get("type") == "CALLBACK":
                try:
                    event["func"](*event.get("args", ()), **event.get("kwargs", {}))
                except Exception as e:
                    print("Error executing queued UI callback:", e)
                count += 1
                continue

            if event["type"] == "PAGE_AUDITED":"""

good_drain = """            if event.get("type") == "CALLBACK":
                try:
                    event["func"](*event.get("args", ()), **event.get("kwargs", {}))
                except Exception as e:
                    print("Error executing queued UI callback:", e)
                count += 1
                continue
                
            if event.get("type") == "ERROR":
                from tkinter import messagebox
                messagebox.showerror("Crawl Error", event.get("msg", "Unknown Error"))
                self.status_var.set(event.get("msg", "Error"))
                count += 1
                continue
                
            if event.get("type") == "STATUS":
                self.status_var.set(event.get("msg", ""))
                count += 1
                continue

            if event.get("type") == "PAGE_AUDITED":"""

text = text.replace(bad_drain, good_drain)

with open('boost_it/ui/views/main_window.py', 'w', encoding='utf-8') as f:
    f.write(text)
