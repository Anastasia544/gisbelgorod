# В init_db.py
import hashlib
from .database import SessionLocal
from . import models

def hash_password(password: str):
    return hashlib.sha256(password.encode()).hexdigest()

db = SessionLocal()
admin = models.User(
    email="admin@gis.ru",
    password_hash=hash_password("admin123"),
    full_name="Главный Администратор",
    role="admin"
)
db.add(admin)
db.commit()
print("Админ успешно создан!")