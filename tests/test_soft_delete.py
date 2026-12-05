
from sqlalchemy import select

from app.models import Note, Tag, User

TEST_PASSWORD = "TestPassword123"


def create_user(client, email):
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "name": "Test User",
            "password": TEST_PASSWORD,
        },
    )
    assert response.status_code == 201

    login_response = client.post(
        "/auth/login",
        data={
            "username": email,
            "password": TEST_PASSWORD,
        },
    )
    assert login_response.status_code == 200

    token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def create_note(client, headers, title="Test Note"):
    response = client.post(
        "/notes",
        json={
            "title": title,
            "content": "Test note content",
            "is_pinned": False,
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()


def test_delete_note_moves_it_to_trash(client, db_session):
    headers = create_user(client, "user1@example.com")
    note = create_note(client, headers)

    delete_response = client.delete(
        f"/notes/{note['id']}", headers=headers
    )
    assert delete_response.status_code == 204

    # Deleted notes must disappear from the active notes list.
    notes_response = client.get("/notes", headers=headers)
    assert all(n["id"] != note["id"] for n in notes_response.json())

    # A deleted note must not be accessible through its normal endpoint.
    get_response = client.get(
        f"/notes/{note['id']}", headers=headers
    )
    assert get_response.status_code == 404

    # The note must appear in the trash.
    trash_response = client.get("/notes/trash", headers=headers)
    assert any(n["id"] == note["id"] for n in trash_response.json())

    # The database row must still exist with deleted_at set.
    db_note = db_session.get(Note, note["id"])
    assert db_note is not None
    assert db_note.deleted_at is not None


def test_restore_trashed_note(client):
    headers = create_user(client, "user2@example.com")
    note = create_note(client, headers)

    client.delete(f"/notes/{note['id']}", headers=headers)

    response = client.post(
        f"/notes/{note['id']}/restore", headers=headers
    )
    assert response.status_code == 200
    assert response.json()["id"] == note["id"]

    notes_response = client.get("/notes", headers=headers)
    assert any(n["id"] == note["id"] for n in notes_response.json())


def test_restore_active_note_returns_409(client):
    headers = create_user(client, "user3@example.com")
    note = create_note(client, headers)

    response = client.post(
        f"/notes/{note['id']}/restore", headers=headers
    )
    assert response.status_code == 409


def test_permanently_delete_active_note_returns_409(client):
    headers = create_user(client, "user4@example.com")
    note = create_note(client, headers)

    response = client.delete(
        f"/notes/{note['id']}/permanent", headers=headers
    )
    assert response.status_code == 409


def test_permanently_delete_trashed_note(client, db_session):
    headers = create_user(client, "user5@example.com")
    note = create_note(client, headers)

    client.delete(f"/notes/{note['id']}", headers=headers)

    response = client.delete(
        f"/notes/{note['id']}/permanent", headers=headers
    )
    assert response.status_code == 204

    db_note = db_session.get(Note, note["id"])
    assert db_note is None


def test_user_cannot_access_another_users_trash(client):
    user_a_headers = create_user(client, "usera@example.com")
    user_b_headers = create_user(client, "userb@example.com")

    note = create_note(client, user_a_headers)
    client.delete(f"/notes/{note['id']}", headers=user_a_headers)

    # User B must not see User A's trashed note.
    trash_response = client.get(
        "/notes/trash", headers=user_b_headers
    )
    assert all(n["id"] != note["id"] for n in trash_response.json())

    # User B cannot restore User A's note.
    restore_response = client.post(
        f"/notes/{note['id']}/restore",
        headers=user_b_headers,
    )
    assert restore_response.status_code == 404

    # User B cannot permanently delete User A's note.
    delete_response = client.delete(
        f"/notes/{note['id']}/permanent",
        headers=user_b_headers,
    )
    assert delete_response.status_code == 404


def test_deleting_already_trashed_note_returns_404(client):
    headers = create_user(client, "user6@example.com")
    note = create_note(client, headers)

    first_delete = client.delete(
        f"/notes/{note['id']}", headers=headers
    )
    assert first_delete.status_code == 204

    second_delete = client.delete(
        f"/notes/{note['id']}", headers=headers
    )
    assert second_delete.status_code == 404


def test_empty_trash_only_deletes_trashed_notes(client, db_session):
    headers = create_user(client, "user7@example.com")

    trashed_note = create_note(client, headers, "Trashed Note")
    active_note = create_note(client, headers, "Active Note")

    client.delete(
        f"/notes/{trashed_note['id']}", headers=headers
    )

    response = client.delete("/notes/trash", headers=headers)
    assert response.status_code == 204

    assert db_session.get(Note, trashed_note["id"]) is None
    assert db_session.get(Note, active_note["id"]) is not None


def test_trashed_notes_are_hidden_from_user_and_tag_relationships(
    client, db_session
):
    headers = create_user(client, "relationship@example.com")

    # Create one note and one tag.
    note = create_note(client, headers, "Relationship Test Note")

    tag = Tag(
        name="Testing",
        user_id=note["user_id"],
    )
    db_session.add(tag)
    db_session.flush()

    # Associate the tag with the note.
    db_note = db_session.get(Note, note["id"])
    db_note.tags.append(tag)
    db_session.commit()

    # Move the note to trash.
    response = client.delete(
        f"/notes/{note['id']}", headers=headers
    )
    assert response.status_code == 204

    # Reload relationships from the database.
    db_session.expire_all()

    user = db_session.get(User, note["user_id"])
    tag = db_session.get(Tag, tag.id)

    # Trashed notes must not appear in either public relationship.
    assert all(item.id != note["id"] for item in user.notes)
    assert all(item.id != note["id"] for item in tag.notes)
