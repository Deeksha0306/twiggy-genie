# Architecture and invariants

```mermaid
flowchart TD
  Browser -->|chat NDJSON| Genie
  Browser -->|JSON| REST
  Genie -->|SDK over loopback| MCP
  Assistant -->|Bearer over HTTP| MCP
  MCP --> Commerce
  REST --> Commerce
  Commerce --> Catalog
  Commerce --> SQLite
```

One FastAPI process serves the page, REST and a stateless FastMCP server at /mcp. Genie opens a real ClientSession per turn. This costs a handshake and exercises the same authorization boundary as an external client. A single static HTML page avoids a JS build and cross-origin credentials. The deterministic planner keeps the execution path reviewable and offline after seeding, at the cost of language coverage.

## Data model

| Entity | Key and relationships |
|---|---|
| users | id primary key, unique nullable email, scrypt salt and digest, JSON state |
| sessions | SHA-256 digest of random bearer primary key, uid references user logically, expiry |
| state | profile, per-cart limit, dish ID to quantity map, one active preview, order ID to immutable line snapshots plus status |
| restaurants | JSON indexed by R ID, city, coordinates, cuisine, open flag and rating |
| dishes | JSON indexed by D ID and grouped by restaurant_id, price in INR, preparation, diet and allergen fields |

A request-scoped context variable carries the bearer. Protected handlers resolve the owner from the session table. Tools cannot take a user ID. Signup salts each password independently. Eval users have no credentials. Access to every order goes through that user's state. File-backed SQLite avoids a separate service. BEGIN IMMEDIATE serializes writes, including racing checkouts. Read operations also take this lock and state is rewritten, so this design targets one low-volume instance. At higher load use normalized PostgreSQL tables and row locks.

## Decision path

Genie recognizes approval, preview and cart commands first. It uses view_cart for edit context, asks for a missing target, or searches open restaurants and checks menus. It ranks feasible dishes within the first matching kitchen by rating and ETA. It updates through add_to_cart and previews server totals. Tool outcomes supply the trace. Descriptions are stripped on ingest. Names are treated as strings, rendered through textContent and never executed. Expected tool failures become an error event. After a transport interruption, check state before retrying.

The server enforces veg, Jain (vegetarian plus jain_friendly), eggetarian (veg or egg), and unrestricted nonveg. Allergen intersection, closed status, city and price are checked independently of the planner. is_open is authoritative. ETA is preparation plus ceiling of approximate local distance in km times two minutes per km. Total is catalog price times quantity with no fees. The effective budget can tighten until the cart empties.

preview_order stores a random ID, expiry, address, line snapshot and total. Cart or profile changes clear it. A later preview supersedes it. At placement the transaction checks ownership, expiry and a freshly computed snapshot. Above ₹2,000 it records a pending second approval before any order can be created. A successful commit saves one order and clears the quote and cart atomically. External assistants must faithfully obtain human assent. The protocol can verify possession and sequence, not a person's mental intent.
