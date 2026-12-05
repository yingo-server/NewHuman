from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class GroupRow(Base):
    __tablename__ = "groups"
    group_id: Mapped[str] = mapped_column(primary_key=True)
    persona_json: Mapped[str] = mapped_column(default="{}")
    created_at: Mapped[int] = mapped_column(default=0)


class RawMessageRow(Base):
    __tablename__ = "messages_raw"
    id: Mapped[str] = mapped_column(primary_key=True)
    group_id: Mapped[str] = mapped_column(index=True)
    sender_id: Mapped[str] = mapped_column()
    text: Mapped[str] = mapped_column()
    timestamp: Mapped[int] = mapped_column()
    metadata_json: Mapped[str] = mapped_column(default="{}")


class PublishedMessageRow(Base):
    __tablename__ = "messages_published"
    id: Mapped[str] = mapped_column(primary_key=True)
    group_id: Mapped[str] = mapped_column(index=True)
    text: Mapped[str] = mapped_column()
    candidate_id: Mapped[str | None] = mapped_column(default=None)
    timestamp: Mapped[int] = mapped_column()


class PersonaVersionRow(Base):
    __tablename__ = "persona_versions"
    id: Mapped[str] = mapped_column(primary_key=True)
    group_id: Mapped[str] = mapped_column(index=True)
    version: Mapped[int] = mapped_column()
    persona_json: Mapped[str] = mapped_column()
    created_at: Mapped[int] = mapped_column()


class AuthLogRow(Base):
    __tablename__ = "auth_log"
    id: Mapped[str] = mapped_column(primary_key=True)
    group_id: Mapped[str] = mapped_column(index=True)
    version: Mapped[int] = mapped_column()
    operator: Mapped[str] = mapped_column()
    command: Mapped[str] = mapped_column()
    created_at: Mapped[int] = mapped_column()


class CorrectionRow(Base):
    __tablename__ = "corrections"
    id: Mapped[str] = mapped_column(primary_key=True)
    group_id: Mapped[str] = mapped_column(index=True)
    text: Mapped[str] = mapped_column()
    timestamp: Mapped[int] = mapped_column()
    active: Mapped[int] = mapped_column(default=1)


class PostDecisionRow(Base):
    __tablename__ = "post_decisions"
    id: Mapped[str] = mapped_column(primary_key=True)
    group_id: Mapped[str] = mapped_column(index=True)
    candidate_id: Mapped[str | None] = mapped_column(default=None)
    decision: Mapped[str] = mapped_column()
    final_text: Mapped[str | None] = mapped_column(default=None)
    reason: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[int] = mapped_column()


def make_engine(db_path: str):
    engine = create_engine(f"sqlite:///{db_path}", future=True)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, expire_on_commit=False)
