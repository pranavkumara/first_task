import sqlite3
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

DB_FILE = "library.db"


def get_db():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS books (
            book_id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            is_issued INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.commit()
    conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Library Management API",
    description="Enterprise-grade Library Management REST API with SQLite persistence, search, pagination, and built-in interactive dashboard.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Schemas ---

class BookBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200, description="Title of the book")
    author: str = Field(..., min_length=1, max_length=200, description="Author of the book")


class BookCreate(BookBase):
    book_id: int = Field(..., gt=0, description="Unique positive integer ID for the book")


class BookUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    author: Optional[str] = Field(None, min_length=1, max_length=200)


class BookResponse(BookBase):
    book_id: int
    is_issued: bool


class StatsResponse(BaseModel):
    total_books: int
    available_books: int
    issued_books: int


class MessageResponse(BaseModel):
    message: str


# --- Helper Database Functions ---

def row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "book_id": row["book_id"],
        "title": row["title"],
        "author": row["author"],
        "is_issued": bool(row["is_issued"]),
    }


# --- API Routes ---

@app.get("/health", tags=["System"])
def health_check():
    return {"status": "healthy", "version": "2.0.0", "database": "sqlite"}


@app.get("/books/stats", response_model=StatsResponse, tags=["Statistics"])
def get_library_stats():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as total FROM books")
    total = cursor.fetchone()["total"]

    cursor.execute("SELECT COUNT(*) as issued FROM books WHERE is_issued = 1")
    issued = cursor.fetchone()["issued"]

    conn.close()
    return StatsResponse(
        total_books=total,
        available_books=total - issued,
        issued_books=issued,
    )


@app.get("/books", response_model=List[BookResponse], tags=["Books"])
def get_books(
    search: Optional[str] = Query(None, description="Search term for title or author"),
    is_issued: Optional[bool] = Query(None, description="Filter by issued status"),
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(50, ge=1, le=100, description="Maximum items to return"),
):
    conn = get_db()
    cursor = conn.cursor()

    query = "SELECT * FROM books WHERE 1=1"
    params = []

    if search:
        query += " AND (LOWER(title) LIKE LOWER(?) OR LOWER(author) LIKE LOWER(?))"
        pattern = f"%{search.strip()}%"
        params.extend([pattern, pattern])

    if is_issued is not None:
        query += " AND is_issued = ?"
        params.append(1 if is_issued else 0)

    query += " ORDER BY book_id ASC LIMIT ? OFFSET ?"
    params.extend([limit, skip])

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    return [row_to_dict(row) for row in rows]


@app.post("/books", response_model=BookResponse, status_code=status.HTTP_201_CREATED, tags=["Books"])
def add_book(book: BookCreate):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT book_id FROM books WHERE book_id = ?", (book.book_id,))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Book ID {book.book_id} already exists",
        )

    title_clean = book.title.strip()
    author_clean = book.author.strip()

    cursor.execute(
        "INSERT INTO books (book_id, title, author, is_issued) VALUES (?, ?, ?, 0)",
        (book.book_id, title_clean, author_clean),
    )
    conn.commit()

    cursor.execute("SELECT * FROM books WHERE book_id = ?", (book.book_id,))
    row = cursor.fetchone()
    conn.close()

    return row_to_dict(row)


@app.get("/books/{book_id}", response_model=BookResponse, tags=["Books"])
def get_book(book_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM books WHERE book_id = ?", (book_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with ID {book_id} not found",
        )

    return row_to_dict(row)


@app.put("/books/{book_id}", response_model=BookResponse, tags=["Books"])
def update_book(book_id: int, book: BookBase):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM books WHERE book_id = ?", (book_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with ID {book_id} not found",
        )

    cursor.execute(
        "UPDATE books SET title = ?, author = ? WHERE book_id = ?",
        (book.title.strip(), book.author.strip(), book_id),
    )
    conn.commit()

    cursor.execute("SELECT * FROM books WHERE book_id = ?", (book_id,))
    updated_row = cursor.fetchone()
    conn.close()

    return row_to_dict(updated_row)


@app.patch("/books/{book_id}", response_model=BookResponse, tags=["Books"])
def patch_book(book_id: int, book: BookUpdate):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM books WHERE book_id = ?", (book_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with ID {book_id} not found",
        )

    new_title = book.title.strip() if book.title is not None else existing["title"]
    new_author = book.author.strip() if book.author is not None else existing["author"]

    cursor.execute(
        "UPDATE books SET title = ?, author = ? WHERE book_id = ?",
        (new_title, new_author, book_id),
    )
    conn.commit()

    cursor.execute("SELECT * FROM books WHERE book_id = ?", (book_id,))
    updated_row = cursor.fetchone()
    conn.close()

    return row_to_dict(updated_row)


@app.delete("/books/{book_id}", response_model=MessageResponse, tags=["Books"])
def delete_book(book_id: int):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT book_id FROM books WHERE book_id = ?", (book_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with ID {book_id} not found",
        )

    cursor.execute("DELETE FROM books WHERE book_id = ?", (book_id,))
    conn.commit()
    conn.close()

    return {"message": "Book deleted successfully"}


@app.put("/books/issue/{book_id}", response_model=MessageResponse, tags=["Issue & Return"])
@app.put("/books/{book_id}/issue", response_model=MessageResponse, tags=["Issue & Return"])
def issue_book(book_id: int):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM books WHERE book_id = ?", (book_id,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with ID {book_id} not found",
        )

    if row["is_issued"] == 1:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Book is already issued",
        )

    cursor.execute("UPDATE books SET is_issued = 1 WHERE book_id = ?", (book_id,))
    conn.commit()
    conn.close()

    return {"message": "Book issued successfully"}


@app.put("/books/return/{book_id}", response_model=MessageResponse, tags=["Issue & Return"])
@app.put("/books/{book_id}/return", response_model=MessageResponse, tags=["Issue & Return"])
def return_book(book_id: int):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM books WHERE book_id = ?", (book_id,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with ID {book_id} not found",
        )

    if row["is_issued"] == 0:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Book was not issued",
        )

    cursor.execute("UPDATE books SET is_issued = 0 WHERE book_id = ?", (book_id,))
    conn.commit()
    conn.close()

    return {"message": "Book returned successfully"}


# --- Interactive Dashboard Dashboard UI ---

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard():
    html_content = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Library Management System</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg: #0f172a;
            --surface: #1e293b;
            --surface-hover: #334155;
            --primary: #6366f1;
            --primary-hover: #4f46e5;
            --success: #10b981;
            --warning: #f59e0b;
            --danger: #ef4444;
            --text: #f8fafc;
            --text-muted: #94a3b8;
            --border: #334155;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
            font-family: 'Inter', sans-serif;
        }

        body {
            background-color: var(--bg);
            color: var(--text);
            padding: 2rem;
            min-height: 100vh;
        }

        .container {
            max-width: 1200px;
            margin: 0 auto;
        }

        header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 2rem;
            padding-bottom: 1rem;
            border-bottom: 1px solid var(--border);
        }

        h1 {
            font-size: 1.875rem;
            font-weight: 700;
            background: linear-gradient(to right, #818cf8, #c084fc);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .header-links a {
            color: var(--primary);
            text-decoration: none;
            font-weight: 500;
            margin-left: 1rem;
            padding: 0.5rem 1rem;
            border: 1px solid var(--primary);
            border-radius: 0.5rem;
            transition: all 0.2s;
        }

        .header-links a:hover {
            background-color: var(--primary);
            color: white;
        }

        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 1.5rem;
            margin-bottom: 2rem;
        }

        .stat-card {
            background: var(--surface);
            padding: 1.5rem;
            border-radius: 0.75rem;
            border: 1px solid var(--border);
        }

        .stat-card .label {
            color: var(--text-muted);
            font-size: 0.875rem;
            margin-bottom: 0.5rem;
        }

        .stat-card .value {
            font-size: 2rem;
            font-weight: 700;
        }

        .main-layout {
            display: grid;
            grid-template-columns: 320px 1fr;
            gap: 2rem;
        }

        @media (max-width: 900px) {
            .main-layout {
                grid-template-columns: 1fr;
            }
        }

        .card {
            background: var(--surface);
            padding: 1.5rem;
            border-radius: 0.75rem;
            border: 1px solid var(--border);
        }

        .card-title {
            font-size: 1.25rem;
            font-weight: 600;
            margin-bottom: 1.25rem;
        }

        .form-group {
            margin-bottom: 1rem;
        }

        label {
            display: block;
            font-size: 0.875rem;
            color: var(--text-muted);
            margin-bottom: 0.375rem;
        }

        input, select {
            width: 100%;
            padding: 0.625rem;
            background: #0f172a;
            border: 1px solid var(--border);
            border-radius: 0.5rem;
            color: var(--text);
            font-size: 0.95rem;
        }

        input:focus {
            outline: none;
            border-color: var(--primary);
        }

        button {
            width: 100%;
            padding: 0.75rem;
            background: var(--primary);
            color: white;
            border: none;
            border-radius: 0.5rem;
            font-weight: 600;
            cursor: pointer;
            transition: background 0.2s;
        }

        button:hover {
            background: var(--primary-hover);
        }

        .toolbar {
            display: flex;
            gap: 1rem;
            margin-bottom: 1rem;
        }

        .table-container {
            overflow-x: auto;
        }

        table {
            width: 100%;
            border-collapse: collapse;
            text-align: left;
        }

        th, td {
            padding: 1rem;
            border-bottom: 1px solid var(--border);
        }

        th {
            color: var(--text-muted);
            font-weight: 500;
            font-size: 0.875rem;
        }

        tbody tr:hover {
            background-color: var(--surface-hover);
        }

        .badge {
            display: inline-block;
            padding: 0.25rem 0.625rem;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 600;
        }

        .badge-success { background: rgba(16, 185, 129, 0.15); color: #34d399; }
        .badge-warning { background: rgba(245, 158, 11, 0.15); color: #fbbf24; }

        .action-btns {
            display: flex;
            gap: 0.5rem;
        }

        .btn-sm {
            padding: 0.35rem 0.65rem;
            font-size: 0.8rem;
            width: auto;
        }

        .btn-issue { background: var(--warning); }
        .btn-return { background: var(--success); }
        .btn-delete { background: var(--danger); }

        .toast {
            position: fixed;
            bottom: 2rem;
            right: 2rem;
            padding: 1rem 1.5rem;
            border-radius: 0.5rem;
            background: var(--surface);
            border: 1px solid var(--border);
            color: var(--text);
            box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.5);
            display: none;
            z-index: 100;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>📚 Library Management Dashboard</h1>
            <div class="header-links">
                <a href="/docs" target="_blank">Swagger API Docs</a>
            </div>
        </header>

        <div class="stats-grid">
            <div class="stat-card">
                <div class="label">Total Books</div>
                <div class="value" id="stat-total">0</div>
            </div>
            <div class="stat-card">
                <div class="label">Available Books</div>
                <div class="value" style="color: var(--success);" id="stat-available">0</div>
            </div>
            <div class="stat-card">
                <div class="label">Issued Books</div>
                <div class="value" style="color: var(--warning);" id="stat-issued">0</div>
            </div>
        </div>

        <div class="main-layout">
            <div class="card">
                <div class="card-title">Add New Book</div>
                <form id="addBookForm">
                    <div class="form-group">
                        <label>Book ID</label>
                        <input type="number" id="book_id" required min="1" placeholder="e.g. 101">
                    </div>
                    <div class="form-group">
                        <label>Title</label>
                        <input type="text" id="title" required placeholder="e.g. Clean Code">
                    </div>
                    <div class="form-group">
                        <label>Author</label>
                        <input type="text" id="author" required placeholder="e.g. Robert C. Martin">
                    </div>
                    <button type="submit">Add Book</button>
                </form>
            </div>

            <div class="card">
                <div class="toolbar">
                    <input type="text" id="searchInput" placeholder="Search by title or author..." style="flex: 1;">
                    <select id="statusFilter" style="width: 160px;">
                        <option value="">All Statuses</option>
                        <option value="false">Available</option>
                        <option value="true">Issued</option>
                    </select>
                </div>

                <div class="table-container">
                    <table>
                        <thead>
                            <tr>
                                <th>ID</th>
                                <th>Title</th>
                                <th>Author</th>
                                <th>Status</th>
                                <th>Actions</th>
                            </tr>
                        </thead>
                        <tbody id="booksTableBody">
                            <!-- Populated dynamically -->
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>

    <div class="toast" id="toast"></div>

    <script>
        const API_URL = "";

        function showToast(msg, isError = false) {
            const toast = document.getElementById("toast");
            toast.innerText = msg;
            toast.style.borderColor = isError ? "var(--danger)" : "var(--success)";
            toast.style.display = "block";
            setTimeout(() => { toast.style.display = "none"; }, 3000);
        }

        async function fetchStats() {
            try {
                const res = await fetch(`${API_URL}/books/stats`);
                const data = await res.json();
                document.getElementById("stat-total").innerText = data.total_books;
                document.getElementById("stat-available").innerText = data.available_books;
                document.getElementById("stat-issued").innerText = data.issued_books;
            } catch (err) {
                console.error(err);
            }
        }

        async function fetchBooks() {
            const search = document.getElementById("searchInput").value.trim();
            const filter = document.getElementById("statusFilter").value;

            let url = `${API_URL}/books?`;
            if (search) url += `search=${encodeURIComponent(search)}&`;
            if (filter !== "") url += `is_issued=${filter}&`;

            try {
                const res = await fetch(url);
                const books = await res.json();
                const tbody = document.getElementById("booksTableBody");
                tbody.innerHTML = "";

                if (books.length === 0) {
                    tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-muted);">No books found.</td></tr>`;
                    return;
                }

                books.forEach(b => {
                    const row = document.createElement("tr");
                    row.innerHTML = `
                        <td>${b.book_id}</td>
                        <td><strong>${escapeHtml(b.title)}</strong></td>
                        <td>${escapeHtml(b.author)}</td>
                        <td>
                            <span class="badge ${b.is_issued ? 'badge-warning' : 'badge-success'}">
                                ${b.is_issued ? 'Issued' : 'Available'}
                            </span>
                        </td>
                        <td>
                            <div class="action-btns">
                                ${b.is_issued
                                    ? `<button class="btn-sm btn-return" onclick="returnBook(${b.book_id})">Return</button>`
                                    : `<button class="btn-sm btn-issue" onclick="issueBook(${b.book_id})">Issue</button>`
                                }
                                <button class="btn-sm btn-delete" onclick="deleteBook(${b.book_id})">Delete</button>
                            </div>
                        </td>
                    `;
                    tbody.appendChild(row);
                });
            } catch (err) {
                showToast("Failed to fetch books", true);
            }
        }

        function escapeHtml(str) {
            return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
        }

        document.getElementById("addBookForm").addEventListener("submit", async (e) => {
            e.preventDefault();
            const book_id = parseInt(document.getElementById("book_id").value);
            const title = document.getElementById("title").value;
            const author = document.getElementById("author").value;

            try {
                const res = await fetch(`${API_URL}/books`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ book_id, title, author })
                });

                if (res.ok) {
                    showToast("Book added successfully!");
                    document.getElementById("addBookForm").reset();
                    fetchBooks();
                    fetchStats();
                } else {
                    const err = await res.json();
                    showToast(err.detail || "Error adding book", true);
                }
            } catch (err) {
                showToast("Server communication error", true);
            }
        });

        async function issueBook(id) {
            try {
                const res = await fetch(`${API_URL}/books/${id}/issue`, { method: "PUT" });
                if (res.ok) {
                    showToast("Book issued!");
                    fetchBooks();
                    fetchStats();
                } else {
                    const err = await res.json();
                    showToast(err.detail, true);
                }
            } catch (err) {
                showToast("Error issuing book", true);
            }
        }

        async function returnBook(id) {
            try {
                const res = await fetch(`${API_URL}/books/${id}/return`, { method: "PUT" });
                if (res.ok) {
                    showToast("Book returned!");
                    fetchBooks();
                    fetchStats();
                } else {
                    const err = await res.json();
                    showToast(err.detail, true);
                }
            } catch (err) {
                showToast("Error returning book", true);
            }
        }

        async function deleteBook(id) {
            if (!confirm(`Are you sure you want to delete book ID ${id}?`)) return;
            try {
                const res = await fetch(`${API_URL}/books/${id}`, { method: "DELETE" });
                if (res.ok) {
                    showToast("Book deleted!");
                    fetchBooks();
                    fetchStats();
                } else {
                    const err = await res.json();
                    showToast(err.detail, true);
                }
            } catch (err) {
                showToast("Error deleting book", true);
            }
        }

        document.getElementById("searchInput").addEventListener("input", fetchBooks);
        document.getElementById("statusFilter").addEventListener("change", fetchBooks);

        fetchStats();
        fetchBooks();
    </script>
</body>
</html>
    """
    return HTMLResponse(content=html_content)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)