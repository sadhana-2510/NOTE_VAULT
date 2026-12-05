
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import Note, User
from app.schemas import NoteCreate, NoteUpdate


def _active_notes_for_user(user: User) -> Select[tuple[Note]]:
    """Build a query for the current user's active notes."""
    return select(Note).where(
        Note.user_id == user.id,
        Note.deleted_at.is_(None),
    )


def _trashed_notes_for_user(user: User) -> Select[tuple[Note]]:
    """Build a query for the current user's trashed notes."""
    return select(Note).where(
        Note.user_id == user.id,
        Note.deleted_at.is_not(None),
    )


def get_owned_note(db: Session, user: User, note_id: int) -> Note:
    """Return an active note owned by the current user."""
    stmt = _active_notes_for_user(user).where(Note.id == note_id)
    note = db.scalar(stmt)

    if note is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note not found",
        )

    return note


def get_owned_note_including_deleted(
    db: Session, user: User, note_id: int
) -> Note:
    """Return a note owned by the current user, including trashed notes."""
    stmt = select(Note).where(
        Note.id == note_id,
        Note.user_id == user.id,
    )
    note = db.scalar(stmt)

    if note is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note not found",
        )

    return note


def list_notes(db: Session, user: User) -> list[Note]:
    """List active notes, keeping the existing ordering."""
    stmt = _active_notes_for_user(user).order_by(
        Note.is_pinned.desc(),
        Note.updated_at.desc(),
    )
    return list(db.scalars(stmt))


def create_note(db: Session, user: User, payload: NoteCreate) -> Note:
    """Create a note for the current user."""
    note = Note(**payload.model_dump(), user_id=user.id)
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def update_note(
    db: Session, user: User, note_id: int, payload: NoteUpdate
) -> Note:
    """Update an active note owned by the current user."""
    note = get_owned_note(db, user, note_id)

    changes = payload.model_dump(exclude_unset=True, exclude_none=True)

    for field, value in changes.items():
        setattr(note, field, value)

    db.commit()
    db.refresh(note)
    return note


def delete_note(db: Session, user: User, note_id: int) -> None:
    """Move an active note into the trash."""
    note = get_owned_note(db, user, note_id)
    note.deleted_at = datetime.now(timezone.utc)
    db.commit()


def list_trash(db: Session, user: User) -> list[Note]:
    """List the current user's trashed notes, newest deletion first."""
    stmt = _trashed_notes_for_user(user).order_by(Note.deleted_at.desc())
    return list(db.scalars(stmt))


def restore_note(db: Session, user: User, note_id: int) -> Note:
    """Restore a trashed note."""
    note = get_owned_note_including_deleted(db, user, note_id)

    if note.deleted_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Note is not in trash",
        )

    note.deleted_at = None
    db.commit()
    db.refresh(note)
    return note


def permanently_delete_note(
    db: Session, user: User, note_id: int
) -> None:
    """Permanently delete a note only when it is in the trash."""
    note = get_owned_note_including_deleted(db, user, note_id)

    if note.deleted_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Active notes cannot be permanently deleted",
        )

    db.delete(note)
    db.commit()


def empty_trash(db: Session, user: User) -> None:
    """Permanently delete only the current user's trashed notes."""
    trashed_notes = db.scalars(_trashed_notes_for_user(user)).all()

    for note in trashed_notes:
        db.delete(note)

    db.commit()
