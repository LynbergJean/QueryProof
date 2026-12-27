from pydantic import BaseModel, field_validator

from app.models.users import ObjectIdStr


class TableAccess(BaseModel):
    tables: list[str]

    @field_validator("tables")
    @classmethod
    def normalize_tables(cls, tables: list[str]) -> list[str]:
        cleaned = []
    
        for table in tables:
            name = table.strip().upper()
    
            if name == "":
                raise ValueError("A table name cannot be blank.")
    
            if name not in cleaned:
                cleaned.append(name)
    
        cleaned.sort()
        return cleaned


class Permission(TableAccess):
    user_id: ObjectIdStr
