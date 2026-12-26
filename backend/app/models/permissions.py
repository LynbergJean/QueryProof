from pydantic import BaseModel, field_validator

from app.models.users import ObjectIdStr


class Permission(BaseModel):
    user_id: ObjectIdStr
    tables: list[str]

    @field_validator("tables")
    @classmethod
    def normalize_tables(cls, tables: list[str]) -> list[str]:
        cleaned = {table.strip().upper() for table in tables}
        if "" in cleaned:
            raise ValueError("A table name cannot be blank.")
        return sorted(cleaned)
