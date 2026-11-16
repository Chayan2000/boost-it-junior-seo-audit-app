import traceback
import crawler
from boost_it.repositories.database import DuckDBStorageEngine
import queue

db = DuckDBStorageEngine(':memory:', reset=True)
q = queue.Queue()
def on_done(count, stopped):
    print(f'Done: {count}, stopped={stopped}')

# Disable catchall in crawl worker so we see the exception
import logging
logging.basicConfig(level=logging.DEBUG)

try:
    crawler._crawl_worker('https://dozoo.com.au/', 5, 2, False, 1, db, q, on_done, {})
except Exception as e:
    traceback.print_exc()
