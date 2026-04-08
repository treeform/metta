### Public IDs In App Backend Models

Use two IDs for entities that cross the API boundary:

- Internal relational ID: `id UUID PRIMARY KEY`
- External/public ID: typed prefixed string such as `PlayerId = "ply_<uuid>"`

The internal UUID stays the source of truth for joins, foreign keys, and ORM relationships. The public ID is what we
return from APIs, accept in URLs, and store anywhere humans need to read or paste identifiers.

### Why This Pattern Exists

- UUID primary keys keep joins, indexes, and foreign keys compact and conventional.
- Prefixed IDs make logs, URLs, support tickets, and auth subjects self-describing.
- Generated public IDs let us expose a stable typed identifier without duplicating write-time ID generation logic.
- Domain-backed columns keep the database aware that `ply_<uuid>` is not just arbitrary text.

### Current Player Shape

`Player` is the reference implementation:

- `players.id` is the internal UUID primary key.
- `players.player_id` is a generated stored column with the value `ply_<uuid>`.
- When a route or API surface needs to expose player identity, it should use `PlayerId`.
- SQLAlchemy relationships and joins still use `players.id`.

### How To Add A New Public ID Type

1. Define a concrete `FooId(PrefixedId)` in the model module.

   Required class vars:

   - `prefix`: external prefix such as `"foo_"`
   - `domain_name`: Postgres domain name such as `"foo_id"`
   - `column_name`: generated public-ID column name such as `"foo_id"`

2. Keep the table primary key as `id: UUID`.

3. Add the generated public ID column with `generated_prefixed_id_field(FooId)`.

4. In the Alembic migration:

   - create a Postgres domain for the public ID
   - add the generated stored column using the domain type
   - keep all foreign keys pointing at `id`, not the public ID column

5. Expose the public ID in API models and route params.

6. Store the public ID, not the internal UUID, anywhere external systems or humans will see it.

### Example

```python
from uuid import UUID, uuid4

from sqlalchemy import Uuid, text
from sqlmodel import Field, SQLModel

from metta.app_backend.models.ids import PrefixedId, generated_prefixed_id_field


class TeamId(PrefixedId):
    prefix = "team_"
    domain_name = "team_id"
    column_name = "team_id"


class Team(SQLModel, table=True):
    __tablename__ = "teams"

    id: UUID = Field(
        default_factory=uuid4,
        primary_key=True,
        sa_type=Uuid,
        sa_column_kwargs={"server_default": text("uuid_generate_v4()")},
    )
    team_id: TeamId = generated_prefixed_id_field(TeamId)
```

### What Not To Do

- Do not replace the UUID primary key with prefixed text for relational joins.
- Do not point foreign keys at the public ID column.
- Do not hand-roll string columns without a typed Python ID and a domain-backed DB constraint.
- Do not expose internal UUIDs in APIs once a public ID exists.
