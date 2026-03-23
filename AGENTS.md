# AGENTS.md

## Project Overview

This is a METAR data fetcher that retrieves weather observations for airports from NOAA and stores them in a SQLite database.

## Data Sources

- **METAR observations**: NOAA — `https://tgftp.nws.noaa.gov/data/observations/metar/stations/{ICAO}.TXT`
- **Airport database**: open-aviation-data — `https://raw.githubusercontent.com/open-aviation-data/airports/main/data/airports.csv`
  - Fields used: `icao`, `iata`, `name`, `municipality`, `country`, `region`, `timezone`, `airport_type`, `latitude`, `longitude`, `elevation`
  - License: see https://github.com/open-aviation-data/airports

## Dependencies

- `requests` - HTTP client for fetching METAR data
- `sqlite-utils` - SQLite database wrapper

Install with: `pip install requests sqlite-utils`

## Commands

### Running the Application
```bash
python metardb.py
```

### Testing
```bash
# Run all tests (if pytest is installed)
pytest

# Run a single test file
pytest tests/test_metardb.py

# Run a specific test
pytest tests/test_metardb.py::test_get_metar_data
```

### Linting
```bash
# ruff linter
ruff check .

# Format code
ruff format .
```

### Type Checking
```bash
# mypy type checker
mypy metardb.py
```

---

## Code Style Guidelines

### General Principles
- Write clear, maintainable code with minimal complexity
- Prefer explicit over implicit
- Keep functions small and focused on a single responsibility
- Document "why" not "what" (code should be self-documenting)

### Imports
- Group imports in order: stdlib, third-party, local
- Use absolute imports over relative imports
- Never use wildcard imports (`from module import *`)

### Formatting
- Line length: 88 characters (Black default)
- Indentation: 4 spaces
- Use trailing commas in multi-line structures
- One import per line

### Type Annotations
- Use type hints for all function parameters and return values
- Use `Optional[X]` over `X | None`
- Prefer generics over bare `List`, `Dict` imports
- Use `@dataclass` for simple data containers

### Naming Conventions
- Functions/variables: `snake_case`
- Classes: `PascalCase`
- Constants: `UPPER_SNAKE_CASE`
- Private members: `_leading_underscore`
- Type variables: `PascalCase`
- Boolean variables: `is_`, `has_`, `can_`, or `_bool` suffix

### Error Handling
- Always use explicit try/except blocks
- Catch specific exceptions, never bare `except:`
- Never suppress errors silently (at minimum, log them)
- Let exceptions propagate when the caller should handle them
- Use custom exceptions for domain-specific errors

### Code Patterns
- Use context managers (`with`) for resource management
- Prefer early returns over deeply nested conditionals
- Use dataclasses or attrs instead of dictionaries for structured data
- Avoid global state; prefer dependency injection

### Database Operations
- Always validate/sanitize data before inserting
- Use parameterized queries to prevent SQL injection
- Close database connections explicitly or use context managers

### Network Requests
- Always set a timeout on HTTP requests
- Handle HTTP errors explicitly (non-200 status codes)
- Use sessions for connection pooling in repeated requests
- Return parsed data, not raw responses

### File Structure
```
metar/
├── metardb.py      # Main application logic
├── metar.db        # SQLite database (gitignored)
└── tests/
    └── test_metardb.py  # Unit tests
```
