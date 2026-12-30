# BorrowBuddy

A college/community item-sharing web app built with Flask.

## Features
- User registration, login and logout
- Add items with category, daily price, description and optional photo
- Explore and search available listings
- Send borrowing requests with dates and automatic total-price calculation
- Owners can accept/reject requests and mark accepted items as returned
- Dashboard for listings and borrowing requests
- Team section for Pushkar Nawale, Prasad Ghopane and Shivansh Raina

## Run on Windows (PowerShell)
1. Open this folder in VS Code.
2. Create a virtual environment:
   `py -m venv venv`
3. Install packages:
   `.env\Scripts\python.exe -m pip install -r requirements.txt`
4. Start:
   `.env\Scripts\python.exe app.py`
5. Visit http://127.0.0.1:5000

## Important
This is a student-project prototype. Before real public use, configure a strong SECRET_KEY, PostgreSQL or another persistent database, persistent/cloud image storage, HTTPS, backups, CSRF protection, rate limiting, moderation/reporting and clear borrowing terms. Local SQLite and uploaded files on an ephemeral host are not a production storage plan. The app does not process payments or verify identities.
