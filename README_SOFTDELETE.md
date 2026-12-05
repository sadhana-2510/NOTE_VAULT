# Soft Delete Implementation – NoteVault

## 1. Overview

This assignment adds a soft-delete feature to NoteVault. When a user deletes a note, it is moved to the trash instead of being removed from the database.

Users can restore notes from the trash or permanently delete them when they are no longer needed.

## 2. Database Changes

A nullable `deleted_at` column was added to the `notes` table.

- `NULL` means the note is active.
- A timestamp means the note has been moved to the trash.

The column is indexed to make filtering by deletion status more efficient.

An Alembic migration was created to add and remove this column.

**Migration commands:**

```bash
uv run alembic upgrade head
uv run alembic downgrade -1
```

Both migration operations were tested using the separate test database.

## 3. Soft Delete and Trash

When a user deletes a note, the application records the current UTC time in `deleted_at`. The note remains in the database but is no longer included in the active notes list or normal note retrieval.

The trash endpoint returns only deleted notes belonging to the logged-in user. Notes are ordered by deletion time, with the most recently deleted note appearing first.

## 4. Restore and Permanent Delete

### Restore

Restoring a note sets `deleted_at` back to `NULL`, making the note active again.

If the note is already active, the API returns `409 Conflict`.

### Permanent Delete

A note can be permanently deleted only after it has been moved to the trash. Trying to permanently delete an active note returns `409 Conflict`.

The empty-trash endpoint removes only the logged-in user's trashed notes. Active notes are not affected.

## 5. Ownership and Relationship Filtering

Each note operation checks the authenticated user's ID before accessing or modifying a note. This prevents users from viewing or changing notes that belong to someone else.

The `User.notes` and `Tag.notes` relationships return active notes only. Separate internal relationships are used when the application needs access to all notes, including deleted ones.

This prevents trashed notes from appearing through the normal user and tag relationships.

## 6. API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/notes` | List active notes |
| POST | `/notes` | Create a note |
| GET | `/notes/{note_id}` | Get an active note |
| PATCH | `/notes/{note_id}` | Update an active note |
| DELETE | `/notes/{note_id}` | Move a note to trash |
| GET | `/notes/trash` | View trashed notes |
| DELETE | `/notes/trash` | Empty the current user's trash |
| POST | `/notes/{note_id}/restore` | Restore a note |
| DELETE | `/notes/{note_id}/permanent` | Permanently delete a trashed note |

## 7. Automated Testing

The feature was tested using `pytest` and FastAPI's `TestClient`.

A separate MySQL database named `notes_test` is used for testing so that test operations do not affect the development database.

The tests cover:

- Moving a note to the trash and checking that it is no longer available in active notes.
- Checking that deleted notes appear in the trash.
- Restoring a deleted note.
- Checking the response when trying to restore an active note.
- Preventing permanent deletion of active notes.
- Permanently deleting a note from the trash.
- Checking that users cannot access another user's trashed notes.
- Handling attempts to delete an already trashed note.
- Emptying the trash without affecting active notes.
- Checking that deleted notes are excluded from User and Tag relationships.

**Run the tests:**

```bash
uv run python -m pytest -v
```

**Latest test result:** 9 tests passed.

## 8. Project Structure

The changes were made within the existing NoteVault project:

- `app/models/` – Updated Note, User, and Tag models.
- `app/schemas/` – Added the trash response schema.
- `app/services/note_service.py` – Handles soft delete, restore, trash, and permanent deletion.
- `app/routers/notes.py` – Defines the note API endpoints.
- `alembic/versions/` – Contains the database migration.
- `tests/` – Contains the automated tests and test configuration.

The service layer handles the main operations, while the router functions handle API requests and responses.

## Conclusion

The soft-delete feature allows users to recover deleted notes without losing them immediately. Notes remain in the database until they are permanently deleted. Ownership checks, relationship filtering, migration support, and automated tests are included to make sure the feature behaves as expected.