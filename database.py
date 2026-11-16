# database.py — Root backward-compatibility shim
# Moved to boost_it/repositories/database.py during MVC refactor.
# This shim preserves imports for all existing test suites.
from boost_it.repositories.database import *  # noqa: F401, F403
from boost_it.repositories.database import DuckDBStorageEngine, SqliteStorageEngine  # noqa: F401
