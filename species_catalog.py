import json
import sqlite3
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

SEED_FILE = Path(__file__).resolve().parent / "catalog" / "species-seed.json"
RequiredName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
OptionalName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class SpeciesContent(BaseModel):
    name: RequiredName
    english_name: OptionalName
    scientific_name: OptionalName
    location: RequiredName
    tank_type: OptionalName
    rarity: int = Field(strict=True, ge=1, le=5)
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]


class SpeciesUpdate(SpeciesContent):
    version: int = Field(strict=True, ge=1, le=2**53 - 1)


class Species(SpeciesUpdate):
    id: str
    images: list[str]


class CatalogResults(BaseModel):
    items: list[Species]
    locations: list[str]
    can_edit: bool


def initialize_catalog(db: sqlite3.Connection):
    db.execute("""
        CREATE TABLE IF NOT EXISTS species (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            english_name TEXT NOT NULL,
            scientific_name TEXT NOT NULL,
            location TEXT NOT NULL,
            tank_type TEXT NOT NULL,
            rarity INTEGER NOT NULL CHECK (rarity BETWEEN 1 AND 5),
            description TEXT NOT NULL,
            images TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1)
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS species_editors (
            account_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE
        )
    """)
    records = [Species.model_validate({**row, "version": 1}) for row in json.loads(SEED_FILE.read_text(encoding="utf-8"))]
    db.executemany(
        """INSERT INTO species
           (id, name, english_name, scientific_name, location, tank_type, rarity, description, images)
           VALUES (:id, :name, :english_name, :scientific_name, :location, :tank_type, :rarity, :description, :images)
           ON CONFLICT(id) DO NOTHING""",
        [{**row.model_dump(), "images": json.dumps(row.images, ensure_ascii=False)} for row in records],
    )


def species_record(row: sqlite3.Row) -> dict:
    return {**dict(row), "images": json.loads(row["images"])}


def search_species(db: sqlite3.Connection, query: str, location: str) -> list[dict]:
    rows = db.execute(
        """SELECT * FROM species
           WHERE (:location = '' OR location = :location) AND (
               instr(lower(name), :query) > 0 OR
               instr(lower(english_name), :query) > 0 OR
               instr(lower(scientific_name), :query) > 0
           )
           ORDER BY name, id""",
        {"query": query.strip().lower(), "location": location},
    )
    return [species_record(row) for row in rows]


def can_edit_species(db: sqlite3.Connection, account_id: int) -> bool:
    return db.execute("SELECT 1 FROM species_editors WHERE account_id = ?", (account_id,)).fetchone() is not None
