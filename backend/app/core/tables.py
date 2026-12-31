from queryproof.semantic import Guide

KNOWN_TABLES = frozenset(table.upper() for table in Guide("all").tables)
