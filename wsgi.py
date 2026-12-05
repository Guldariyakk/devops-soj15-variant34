"""Gunicorn үшін кіру нүктесі: gunicorn -c gunicorn.conf.py wsgi:app"""
from app import create_app

app = create_app()

if __name__ == "__main__":  # локалды әзірлеу: python wsgi.py
    from app import init_database

    init_database(app, retries=1)
    app.run(host="127.0.0.1", port=5000, debug=False)
