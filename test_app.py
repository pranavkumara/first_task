import os
import pytest
from fastapi.testclient import TestClient

# Ensure test DB is isolated
os.environ["TESTING"] = "1"

from app import app, init_db, get_db, DB_FILE

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_test_db():
    init_db()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM books")
    conn.commit()
    conn.close()
    yield


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_add_and_get_book():
    # Add Book
    payload = {"book_id": 1, "title": "The Pragmatic Programmer", "author": "Andy Hunt"}
    res_add = client.post("/books", json=payload)
    assert res_add.status_code == 201
    data = res_add.json()
    assert data["book_id"] == 1
    assert data["title"] == "The Pragmatic Programmer"
    assert data["author"] == "Andy Hunt"
    assert data["is_issued"] is False

    # Get Book by ID
    res_get = client.get("/books/1")
    assert res_get.status_code == 200
    assert res_get.json() == data


def test_duplicate_book_id():
    payload = {"book_id": 1, "title": "Clean Code", "author": "Robert Martin"}
    client.post("/books", json=payload)

    res_dup = client.post("/books", json=payload)
    assert res_dup.status_code == 400
    assert "already exists" in res_dup.json()["detail"]


def test_get_books_search_filter():
    client.post("/books", json={"book_id": 1, "title": "Python 101", "author": "Guido van Rossum"})
    client.post("/books", json={"book_id": 2, "title": "FastAPI Guide", "author": "Tiangolo"})

    # Issue book 1
    client.put("/books/1/issue")

    # Search title
    res_search = client.get("/books?search=FastAPI")
    assert res_search.status_code == 200
    assert len(res_search.json()) == 1
    assert res_search.json()[0]["book_id"] == 2

    # Filter issued status
    res_issued = client.get("/books?is_issued=true")
    assert res_issued.status_code == 200
    assert len(res_issued.json()) == 1
    assert res_issued.json()[0]["book_id"] == 1


def test_issue_and_return_book():
    client.post("/books", json={"book_id": 10, "title": "Design Patterns", "author": "Gang of Four"})

    # Issue book
    res_issue = client.put("/books/10/issue")
    assert res_issue.status_code == 200
    assert res_issue.json()["message"] == "Book issued successfully"

    # Issue already issued book -> error
    res_issue_again = client.put("/books/10/issue")
    assert res_issue_again.status_code == 400

    # Return book
    res_return = client.put("/books/10/return")
    assert res_return.status_code == 200
    assert res_return.json()["message"] == "Book returned successfully"

    # Return not issued book -> error
    res_return_again = client.put("/books/10/return")
    assert res_return_again.status_code == 400


def test_update_and_patch_book():
    client.post("/books", json={"book_id": 5, "title": "Old Title", "author": "Old Author"})

    # Full update
    res_put = client.put("/books/5", json={"title": "New Title", "author": "New Author"})
    assert res_put.status_code == 200
    assert res_put.json()["title"] == "New Title"

    # Partial update
    res_patch = client.patch("/books/5", json={"title": "Patched Title"})
    assert res_patch.status_code == 200
    assert res_patch.json()["title"] == "Patched Title"
    assert res_patch.json()["author"] == "New Author"


def test_delete_book():
    client.post("/books", json={"book_id": 99, "title": "Temporary Book", "author": "Unknown"})

    res_del = client.delete("/books/99")
    assert res_del.status_code == 200

    res_get = client.get("/books/99")
    assert res_get.status_code == 404


def test_stats():
    client.post("/books", json={"book_id": 1, "title": "Book A", "author": "Author A"})
    client.post("/books", json={"book_id": 2, "title": "Book B", "author": "Author B"})
    client.put("/books/1/issue")

    res_stats = client.get("/books/stats")
    assert res_stats.status_code == 200
    stats = res_stats.json()
    assert stats["total_books"] == 2
    assert stats["available_books"] == 1
    assert stats["issued_books"] == 1
