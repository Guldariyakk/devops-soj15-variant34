"""Flask кеңейтімдері (бір рет құрылып, create_app ішінде инициализацияланады)."""
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
csrf = CSRFProtect()
