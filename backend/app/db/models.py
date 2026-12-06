"""SQLAlchemy models. Deliberately small: no migrations, `create_all` on startup."""

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Document(Base):
    """One uploaded licence image plus its OCR output. Scoped to a browser session."""

    __tablename__ = "documents"
    # One licence number per browser session. NULLs never collide, so documents without a number
    # (blank forms, multi-licence images) are unrestricted. Not global: there are no accounts, and
    # a global rule would stop a second person uploading the same specimen licence and would leak
    # what other people have uploaded.
    __table_args__ = (
        Index("uq_documents_session_licence", "session_id", "licence_key", unique=True),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    image_key: Mapped[str] = mapped_column(String(64))  # ImageStore key, never a user path
    sha256: Mapped[str] = mapped_column(String(64))
    mime: Mapped[str] = mapped_column(String(32))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    ocr_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Set when the upload contained several licences: one normalised box per card, shown in the
    # picker. Such a document has no extraction of its own; the chosen crop becomes a child
    # document (parent_id points back, so the user can return and pick the other licence).
    candidates_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    parent_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    # Normalised licence number (see validation.licence_key). Set from the AI reading when a
    # licence is read, and from the user's value when they save.
    licence_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # None once the user saves: unsaved documents expire, saved ones are kept until deleted.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    extractions: Mapped[list["Extraction"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    record: Mapped["Record | None"] = relationship(
        back_populates="document", cascade="all, delete-orphan", uselist=False
    )
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="ChatMessage.id"
    )


class Extraction(Base):
    """One run of the extraction pipeline, kept so results are traceable to model + prompt."""

    __tablename__ = "extractions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    model: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(32))
    raw_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # what the model returned
    validated_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # after grounding
    issues_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    meta_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # ocr_available, escalated
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Document] = relationship(back_populates="extractions")


class Record(Base):
    """The saved form: AI values, user-corrected values, and what the human changed."""

    __tablename__ = "records"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    extracted_json: Mapped[dict] = mapped_column(JSON)
    corrected_json: Mapped[dict] = mapped_column(JSON)
    diff_json: Mapped[dict] = mapped_column(JSON)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Document] = relationship(back_populates="record")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(16))  # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text)
    citations_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    found: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Document] = relationship(back_populates="messages")


class LibraryEntry(Base):
    """Search index for "Ask your licences": one entry per saved licence.

    Derived data. `text` is the saved record rendered as plain text, and `embedding` its vector.
    The entry is rebuilt whenever the saved values change (see services/library/index.py) and
    removed by the database when its document is deleted, so it can never outlive the licence.
    """

    __tablename__ = "library_entries"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    text: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))  # sha256 of `text`
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)  # None: keyword-only
    embedding_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
