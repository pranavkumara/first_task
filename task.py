class Book:
    def __init__(self, book_id, title, author):
        self.book_id = book_id
        self.title = title
        self.author = author
        self.is_issued = False

    def display_book(self):
        status = "Issued" if self.is_issued else "Available"

        print("\nBook Details")
        print(f"Book ID : {self.book_id}")
        print(f"Title   : {self.title}")
        print(f"Author  : {self.author}")
        print(f"Status  : {status}")


class Library:
    def __init__(self):
        self.books = []

    def add_book(self):
        try:
            book_id = int(input("Enter Book ID: "))
            title = input("Enter Title: ")
            author = input("Enter Author: ")

            for book in self.books:
                if book.book_id == book_id:
                    print("Book ID already exists!")
                    return

            new_book = Book(book_id, title, author)
            self.books.append(new_book)

            print("Book Added Successfully")

        except ValueError:
            print("Invalid input! Book ID must be a number.")

    def remove_book(self):
        try:
            book_id = int(input("Enter Book ID to remove: "))

            for book in self.books:
                if book.book_id == book_id:
                    self.books.remove(book)
                    print("Book Removed Successfully")
                    return

            print("Book not found!")

        except ValueError:
            print("Invalid Book ID!")

    def search_book(self):
        try:
            book_id = int(input("Enter Book ID to search: "))

            for book in self.books:
                if book.book_id == book_id:
                    book.display_book()
                    return

            print("Book not found!")

        except ValueError:
            print("Invalid Book ID!")

    def issue_book(self):
        try:
            book_id = int(input("Enter Book ID to issue: "))

            for book in self.books:
                if book.book_id == book_id:

                    if book.is_issued:
                        print("Book is already issued!")
                    else:
                        book.is_issued = True
                        print("Book Issued Successfully")

                    return

            print("Book not found!")

        except ValueError:
            print("Invalid Book ID!")

    def return_book(self):
        try:
            book_id = int(input("Enter Book ID to return: "))

            for book in self.books:
                if book.book_id == book_id:

                    if not book.is_issued:
                        print("Book was not issued!")
                    else:
                        book.is_issued = False
                        print("Book Returned Successfully")

                    return

            print("Book not found!")

        except ValueError:
            print("Invalid Book ID!")

    def display_all_books(self):

        if len(self.books) == 0:
            print("No books available!")
            return

        print("\n----- Library Books -----")

        for book in self.books:
            book.display_book()

library = Library()

while True:

    print("1.Add Book")
    print("2.Remove Book")
    print("3.Search Book")
    print("4.Issue Book")
    print("5.Return Book")
    print("6.Display All Books")
    print("7.Exit")

    choice = input("Enter your choice: ")

    if choice == "1":
        library.add_book()

    elif choice == "2":
        library.remove_book()

    elif choice == "3":
        library.search_book()

    elif choice == "4":
        library.issue_book()

    elif choice == "5":
        library.return_book()

    elif choice == "6":
        library.display_all_books()

    elif choice == "7":
        print("Exiting Library Management System...")
        break

    else:
        print("Invalid choice! Please try again.")