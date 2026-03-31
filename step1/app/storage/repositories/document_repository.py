from __future__ import annotations

from sqlalchemy.orm import Session

from app.storage import schemas


class DocumentRepository:
    def __init__(self, db: Session):
        self.db = db

    def add_document(self, data: dict) -> schemas.Document:
        item = schemas.Document(**data)
        self.db.add(item)
        self.db.flush()
        return item

    def add_body(self, data: dict) -> schemas.DocumentBody:
        item = schemas.DocumentBody(**data)
        self.db.add(item)
        self.db.flush()
        return item

    def list_documents(self) -> list[schemas.Document]:
        return self.db.query(schemas.Document).all()
