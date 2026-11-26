from fastapi import FastAPI, Depends, HTTPException, Form
from sqlalchemy.orm import Session
from fastapi.responses import HTMLResponse
from typing import List, Optional
from sqlalchemy import cast, Date, func
import hashlib
from sqlalchemy import text
from fastapi import UploadFile, File
import os
import shutil
from fastapi import Query
from typing import List
import requests
import uuid
import json
import time
from pydantic import BaseModel
from sqlalchemy import func
from . import models, database
from datetime import datetime, timedelta
from fastapi import Header
from apscheduler.schedulers.background import BackgroundScheduler
import json
import os
from sqlalchemy import Date, func


app = FastAPI(title="ГИС Карта событий Белгорода")

def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


# ---- Синхронизация ----
@app.get("/api/sync")
def sync_with_culture_rf(db: Session = Depends(get_db)):
    added_count = 0
    try:
        # Имитируем бурную деятельность сервера и задержку сети для красивой анимации
        time.sleep(2)

        CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
        mock_file_path = os.path.join(CURRENT_DIR, "culture_mock.json")

        # Читаем данные по точному абсолютному пути
        with open(mock_file_path, "r", encoding="utf-8") as f:
            events_list = json.load(f)

        for item in events_list:
            title = item.get('name', 'Без названия')

            # Защита от дубликатов
            exists = db.query(models.Event).filter(models.Event.title == title).first()
            if exists:
                continue

            description = item.get('description', 'Описание отсутствует')

            # Парсинг даты
            start_date_str = item.get('start')
            start_date = datetime.now()
            if start_date_str:
                try:
                    start_date = datetime.fromisoformat(start_date_str.replace('Z', ''))
                except ValueError:
                    pass

            # Гео-данные (Берем из нашего mock-файла)
            address = "Белгород, место уточняется"
            lat, lng = 50.595, 36.587

            places = item.get('places', [])
            if places and len(places) > 0:
                place_info = places[0]
                address = place_info.get('address', address)
                locale = place_info.get('locale', {})
                lat = locale.get('latitude', lat) or lat
                lng = locale.get('longitude', lng) or lng

            # База данных: Создаем локацию
            location = db.query(models.Location).filter(models.Location.address == address).first()
            if not location:
                location = models.Location(
                    name=title + " - Место",
                    address=address,
                    lat=lat,
                    lng=lng
                )
                db.add(location)
                db.flush()

                # Привязка типа GEOGRAPHY для MS SQL Server
                point_text = f"POINT({lng} {lat})"
                db.execute(text(f"""
                    UPDATE locations 
                    SET coordinates = geography::STGeomFromText('{point_text}', 4326)
                    WHERE id = {location.id}
                """))

            # Скачивание картинок (оно будет работать вживую по ссылкам из файла!)
            image_url = None
            image_obj = item.get('image', {})
            if isinstance(image_obj, dict):
                image_url = image_obj.get('url')

            file_url = None
            if image_url:
                try:
                    img_resp = requests.get(image_url, timeout=10)
                    if img_resp.status_code == 200:
                        ext = os.path.splitext(image_url.split('?')[0])[1] or '.jpg'
                        image_filename = f"sync_{uuid.uuid4().hex}{ext}"
                        file_path = os.path.join(UPLOAD_DIR, image_filename)

                        with open(file_path, 'wb') as f:
                            f.write(img_resp.content)
                        file_url = f"/uploads/{image_filename}"
                except Exception as e:
                    print(f"Ошибка загрузки фото для '{title}': {e}")

            # Сохраняем событие в базу
            new_event = models.Event(
                title=title[:255],
                description=description,
                start_date=start_date,
                price=0.0,
                status="published",
                location_id=location.id,
                category_id=1,
            )
            db.add(new_event)
            db.flush()

            if file_url:
                media = models.EventMedia(
                    event_id=new_event.id,
                    file_url=file_url,
                    is_main=True
                )
                db.add(media)

            added_count += 1

        db.commit()
        return {"status": "success", "added": added_count}

    except Exception as e:
        db.rollback()
        print(f"Критическая ошибка синхронизации: {e}")
        return {"status": "error", "message": str(e)}
# ---- HTML страницы ----
@app.get("/map", response_class=HTMLResponse)
def get_map_page():
    return open(os.path.join(os.path.dirname(__file__), "..", "front", "index.html"), encoding="utf-8").read()

@app.get("/profile", response_class=HTMLResponse)
def get_profile_page():
    return open(os.path.join(os.path.dirname(__file__), "..", "front", "profile.html"), encoding="utf-8").read()

@app.get("/admin/events", response_class=HTMLResponse)
def get_admin_events_page():
    return open(os.path.join(os.path.dirname(__file__), "..", "front", "admin_events.html"), encoding="utf-8").read()

@app.get("/admin/users", response_class=HTMLResponse)
def get_admin_users_page():
    return open(os.path.join(os.path.dirname(__file__), "..", "front", "admin_users.html"), encoding="utf-8").read()

@app.get("/login", response_class=HTMLResponse)
def get_login_page():
    file_path = os.path.join(os.path.dirname(__file__), "..", "front", "login.html")
    if not os.path.exists(file_path):
        return HTMLResponse(content=f"Файл не найден по пути: {file_path}", status_code=404)
    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()

# ---- API ----
@app.get("/api/categories")
def get_categories(db: Session = Depends(get_db)):
    return db.query(models.Category).all()

@app.post("/api/login")
def login(
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    email = email.strip().lower()
    password = password.strip()
    if not password:
        raise HTTPException(status_code=401, detail="Пароль не может быть пустым")

    input_hash = hash_password(password)
    user = db.query(models.User).filter(models.User.email == email).first()

    # Логи для отладки (смотреть в консоли сервера)
    print(f"[LOGIN] {email} input_hash={input_hash}")
    if user:
        print(f"[LOGIN] DB hash   = {user.password_hash} (length={len(user.password_hash)})")
    else:
        print("[LOGIN] User not found")

    if not user or user.password_hash != input_hash:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    return {"status": "success", "role": user.role, "full_name": user.full_name}





# Функция получения пользователя (упрощенная для ВКР)
def get_current_user(db: Session, authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Необходима авторизация")

    email = authorization.replace("Bearer ", "").strip()
    user = db.query(models.User).filter(models.User.email == email).first()

    if not user:
        raise HTTPException(status_code=401, detail="Пользователь не найден")
    return user

@app.get("/api/user/favorites")
def get_user_favorites(db: Session = Depends(get_db), authorization: Optional[str] = Header(None)):
    # Получаем текущего пользователя
    user = get_current_user(db, authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Не авторизован")

    # Берем его избранные события (связь Many-to-Many из моделей)
    favorites = user.favorite_events
    result = []

    for ev in favorites:
        main_image = "/static/images/default.jpg"
        if ev.media:
            main_image = next((m.file_url for m in ev.media if m.is_main), ev.media[0].file_url)

        result.append({
            "id": ev.id,
            "title": ev.title,
            "description": ev.description or "",
            "price": f"{ev.price} ₽" if ev.price else "Бесплатно",
            "date": ev.start_date.strftime("%d.%m.%Y в %H:%M"),
            "image": main_image,
            "ticket_url": ev.ticket_url or "#"
        })
    return result

@app.get("/api/events")
def get_events(
        category_id: Optional[int] = Query(None),
        q: Optional[str] = Query(None),
        date: Optional[str] = Query(None),
        db: Session = Depends(get_db),
        authorization: Optional[str] = Header(None)
):
    user = None
    if authorization and authorization not in ["Bearer null", "undefined"]:
        try:
            user = get_current_user(db, authorization)
        except:
            pass

    # Базовый запрос
    query = db.query(models.Event).filter(models.Event.status == 'published')

    # Фильтр по категории
    if category_id:
        query = query.filter(models.Event.category_id == category_id)

    # Поиск по названию (регистронезависимый)
    if q:
        query = query.filter(models.Event.title.ilike(f"%{q}%"))

    # Фильтр по дате (сравниваем только год-месяц-день)
    if date:
        target_date = datetime.fromisoformat(date).date()
        # cast преобразует DATETIME в DATE на стороне SQL Server корректно
        query = query.filter(cast(models.Event.start_date, Date) == target_date)

    events = query.all()
    fav_ids = [f.id for f in user.favorite_events] if user else []
    result = []

    for ev in events:
        if not ev.location or ev.location.lat is None: continue

        main_image = "/static/images/default.jpg"
        if ev.media:
            main_image = next((m.file_url for m in ev.media if m.is_main), ev.media[0].file_url)

        result.append({
            "id": ev.id,
            "title": ev.title,
            "description": ev.description or "",
            "price": f"{ev.price} ₽" if ev.price else "Бесплатно",
            "date": ev.start_date.strftime("%d.%m.%Y в %H:%M"),
            "lat": ev.location.lat,
            "lng": ev.location.lng,
            "image": main_image,
            "is_favorite": ev.id in fav_ids,
            "ticket_url": ev.ticket_url or "#"
        })
    return result


@app.get("/api/recommendations")
def get_recommendations(db: Session = Depends(get_db), authorization: Optional[str] = Header(None)):
    user = None
    try:
        user = get_current_user(db, authorization)
    except:
        pass

    # Базовый запрос
    query = db.query(models.Event).filter(models.Event.status == 'published')

    if not user:
        events = query.order_by(text("NEWID()")).limit(3).all()
    else:
        liked_categories = [ev.category_id for ev in user.favorite_events]
        if not liked_categories:
            events = query.order_by(text("NEWID()")).limit(3).all()
        else:
            events = query.filter(models.Event.category_id.in_(liked_categories)).order_by(text("NEWID()")).limit(3).all()

    result = []
    for ev in events:
        result.append({
            "id": ev.id,
            "title": ev.title,
            "date": ev.start_date.strftime("%d.%m.%Y в %H:%M") if ev.start_date else "Дата не указана",
            "price": f"{ev.price} ₽" if ev.price else "Бесплатно",
            "lat": ev.location.lat if ev.location else None,
            "lng": ev.location.lng if ev.location else None,
            "is_favorite": False # Можно добавить логику проверки
        })
    return result

# 3. Эндпоинт для лайка (toggle)
@app.post("/api/favorites/{event_id}")
def toggle_favorite(event_id: int, db: Session = Depends(get_db), authorization: Optional[str] = Header(None)):
    user = get_current_user(db, authorization)

    event = db.query(models.Event).filter(models.Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Событие не найдено")

    if event in user.favorite_events:
        user.favorite_events.remove(event)
        status = "removed"
    else:
        user.favorite_events.append(event)
        status = "added"

    db.commit()
    return {"status": status}

# 1. Эндпоинт для "регистрации" факта покупки
@app.post("/api/user/tickets/{event_id}")
def add_ticket(event_id: int, db: Session = Depends(get_db), authorization: Optional[str] = Header(None)):
    user = get_current_user(db, authorization)
    if not user:
        raise HTTPException(status_code=401)

    existing = db.query(models.Ticket).filter(models.Ticket.user_id == user.id, models.Ticket.event_id == event_id).first()
    if not existing:
        new_ticket = models.Ticket(user_id=user.id, event_id=event_id)
        db.add(new_ticket)
        db.commit()
    return {"status": "success"}

# 2. Эндпоинт для получения списка билетов в профиль
@app.get("/api/user/tickets")
def get_user_tickets(db: Session = Depends(get_db), authorization: Optional[str] = Header(None)):
    user = get_current_user(db, authorization)
    if not user:
        raise HTTPException(status_code=401)

    tickets = db.query(models.Ticket).filter(models.Ticket.user_id == user.id).all()

    result = []
    for t in tickets:
        ev = t.event
        image = "/static/images/default.jpg"
        if ev.media:
            image = next((m.file_url for m in ev.media if m.is_main), ev.media[0].file_url)

        result.append({
            "id": t.id,
            "event_title": ev.title,
            "date": ev.start_date.strftime("%d.%m.%Y %H:%M"),
            "image": image,
            "status": t.status or "Оплачен",
            "description": "Билет и чек отправлены на вашу почту."
        })
    return result

@app.get("/api/admin/users")
def get_all_users(db: Session = Depends(get_db)):
    users = db.query(models.User).all()
    # Возвращаем полный хеш (фронт может обрезать, но для отладки полезно)
    return [{"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
             "pass_hash": u.password_hash} for u in users]

@app.delete("/api/admin/events/{ev_id}")
def delete_ev(ev_id: int, db: Session = Depends(get_db)):
    db.query(models.Event).filter(models.Event.id == ev_id).delete()
    db.commit()
    return {"status": "deleted"}

@app.post("/register")
def register_user(
    email: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(None),
    db: Session = Depends(get_db)
):
    email = email.strip().lower()
    password = password.strip()
    if not password:
        raise HTTPException(status_code=400, detail="Пароль не может быть пустым")

    db_user = db.query(models.User).filter(models.User.email == email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Уже зарегистрирован")

    hashed = hash_password(password)
    print(f"[REGISTER] {email} hashed={hashed} (length={len(hashed)})")

    new_user = models.User(email=email, password_hash=hashed, full_name=full_name, role="visitor")
    db.add(new_user)
    db.commit()
    return {"status": "success"}

# --- Pydantic модели для запросов ---

class EventCreate(BaseModel):
    title: str
    description: Optional[str] = None
    start_date: str
    category_id: Optional[int] = None
    end_date: Optional[str] = None
    price: float = 0
    lat: float
    lng: float
    address: str = ""
    status: str = "pending"
    ticket_url: Optional[str] = None

class EventUpdate(BaseModel):
    title: str = None
    description: str = None
    start_date: str = None
    end_date: str = None
    price: float = None
    category_id: Optional[int] = None
    status: str = None
    lat: float = None
    lng: float = None
    address: str = None
    ticket_url: Optional[str] = None

# --- Эндпоинты для админки событий ---

@app.get("/api/locations")
def get_locations(db: Session = Depends(get_db)):
    return db.query(models.Location).all()

@app.get("/api/admin/events")
def admin_get_events(db: Session = Depends(get_db)):
    events = db.query(models.Event).all()
    result = []
    for ev in events:
        main_img = None
        if ev.media:
            main_img = next((m.file_url for m in ev.media if m.is_main), ev.media[0].file_url if ev.media else None)
        result.append({
            "id": ev.id,
            "title": ev.title,
            "start_date": ev.start_date.isoformat(),
            "price": ev.price,
            "status": ev.status,
            "category_name": ev.category.name if ev.category else None,
            "main_image": main_img
        })
    return result


@app.get("/api/admin/events/{event_id}")
def admin_get_event(event_id: int, db: Session = Depends(get_db)):
    ev = db.query(models.Event).filter(models.Event.id == event_id).first()
    if not ev:
        raise HTTPException(404, "Событие не найдено")
    return {
        "id": ev.id,
        "title": ev.title,
        "description": ev.description,
        "start_date": ev.start_date.isoformat(),
        "end_date": ev.end_date.isoformat() if ev.end_date else None,
        "price": ev.price,
        "category_id": ev.category_id,
        "status": ev.status,
        "lat": ev.location.lat if ev.location else None,
        "lng": ev.location.lng if ev.location else None,
        "address": ev.location.address if ev.location else "",
        "ticket_url": ev.ticket_url
    }

@app.post("/api/admin/events")
def admin_create_event(event: EventCreate, db: Session = Depends(get_db)):
    try:
        # 1. Создаём локацию сразу с координатами
        new_loc = models.Location(
            name=event.title + " - место",
            address=event.address,
            lat=event.lat,
            lng=event.lng
        )
        db.add(new_loc)
        db.flush()

        # 2. Создаём событие
        new_event = models.Event(
            title=event.title,
            description=event.description,
            start_date=datetime.fromisoformat(event.start_date),
            end_date=datetime.fromisoformat(event.end_date) if event.end_date else None,
            price=event.price,
            category_id=event.category_id,
            location_id=new_loc.id,
            status=event.status,
            ticket_url=event.ticket_url
        )
        db.add(new_event)
        db.commit()
        return {"id": new_event.id}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}


@app.put("/api/admin/events/{event_id}")
def admin_update_event(event_id: int, event: EventUpdate, db: Session = Depends(get_db)):
    ev = db.query(models.Event).filter(models.Event.id == event_id).first()
    if not ev:
        raise HTTPException(404, "Событие не найдено")

    # Обновляем поля события
    if event.title: ev.title = event.title
    if event.description is not None: ev.description = event.description
    if event.start_date: ev.start_date = datetime.fromisoformat(event.start_date)
    if event.price is not None: ev.price = event.price
    if event.status: ev.status = event.status
    if event.category_id is not None: ev.category_id = event.category_id
    if event.ticket_url is not None: ev.ticket_url = event.ticket_url

    # Обновляем координаты в связанной локации
    if ev.location:
        if event.lat is not None: ev.location.lat = event.lat
        if event.lng is not None: ev.location.lng = event.lng
        if event.address is not None: ev.location.address = event.address

    db.commit()
    return {"status": "updated"}

@app.delete("/api/admin/events/{event_id}")
def admin_delete_event(event_id: int, db: Session = Depends(get_db)):
    ev = db.query(models.Event).filter(models.Event.id == event_id).first()
    if ev:
        db.delete(ev)
        db.commit()
    return {"status": "deleted"}

# --- Загрузка медиа ---
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

@app.post("/api/admin/events/{event_id}/upload")
async def upload_event_media(event_id: int, files: List[UploadFile] = File(...), db: Session = Depends(get_db)):
    event = db.query(models.Event).filter(models.Event.id == event_id).first()
    if not event:
        raise HTTPException(404, "Событие не найдено")
    saved_files = []
    for file in files:
        # Генерируем уникальное имя файла
        ext = os.path.splitext(file.filename)[1]
        filename = f"{event_id}_{datetime.now().timestamp()}{ext}"
        filepath = os.path.join(UPLOAD_DIR, filename)
        with open(filepath, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        file_url = f"/uploads/{filename}"
        # Сохраняем в БД
        media = models.EventMedia(
            event_id=event_id,
            file_url=file_url,
            is_main=len(event.media) == 0  # первое изображение делаем главным
        )
        db.add(media)
        saved_files.append(file_url)
    db.commit()
    return {"files": saved_files}

@app.delete("/api/admin/media/{media_id}")
def delete_media(media_id: int, db: Session = Depends(get_db)):
    media = db.query(models.EventMedia).filter(models.EventMedia.id == media_id).first()
    if media:
        # Удаляем физический файл
        file_path = os.path.join(UPLOAD_DIR, os.path.basename(media.file_url))
        if os.path.exists(file_path):
            os.remove(file_path)
        db.delete(media)
        db.commit()
    return {"status": "deleted"}


@app.get("/api/admin/reports/daily")
def get_daily_report(db: Session = Depends(get_db)):
    today = datetime.now().date()

    # 1. Считаем новых пользователей (Используем поле created_at вместо id!)
    new_users = db.query(models.User).filter(
        func.cast(models.User.created_at, Date) == today
    ).count()

    # 2. Популярные события (по лайкам)
    top_events = db.execute(text("""
        SELECT e.title, COUNT(fe.user_id) as likes
        FROM events e
        JOIN favorites fe ON e.id = fe.event_id
        GROUP BY e.title
        ORDER BY likes DESC
    """)).fetchall()

    # 3. Количество билетов (кликов)
    tickets_count = db.query(models.Ticket).count()

    return {
        "date": today.strftime("%d.%m.%Y"),
        "stats": {
            "new_users": new_users,
            "total_tickets_clicked": tickets_count,
            "active_events": db.query(models.Event).filter(models.Event.status == 'published').count()
        },
        "top_events": [{"title": r[0], "count": r[1]} for r in top_events[:5]]
    }


# Эндпоинт для перехода на страницу
@app.get("/admin/reports", response_class=HTMLResponse)
def get_reports_page():
    # Создай файл front/admin_reports.html аналогично другим админ-панелям
    return open(os.path.join(os.path.dirname(__file__), "..", "front", "admin_reports.html"), encoding="utf-8").read()


@app.get("/api/user/notifications")
def get_user_notifications(db: Session = Depends(get_db), authorization: Optional[str] = Header(None)):
    user = get_current_user(db, authorization)

    # Получаем все уведомления пользователя, самые новые сверху
    notifs = db.query(models.Notification).filter(
        models.Notification.user_id == user.id
    ).order_by(models.Notification.created_at.desc()).all()

    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "type": n.type,
            "is_read": n.is_read,
            "date": n.created_at.strftime("%d.%m.%Y %H:%M") if n.created_at else ""
        }
        for n in notifs
    ]


# Эндпоинт, чтобы отметить уведомление как прочитанное
@app.post("/api/user/notifications/{notif_id}/read")
def mark_notification_read(notif_id: int, db: Session = Depends(get_db), authorization: Optional[str] = Header(None)):
    user = get_current_user(db, authorization)
    notif = db.query(models.Notification).filter(
        models.Notification.id == notif_id,
        models.Notification.user_id == user.id
    ).first()

    if notif:
        notif.is_read = True
        db.commit()
    return {"status": "success"}


def generate_event_reminders():
    print("🔔 Запуск генерации напоминаний о событиях...")
    db = database.SessionLocal()
    try:
        # Ищем события, которые пройдут завтра
        tomorrow = datetime.now().date() + timedelta(days=1)

        # Находим все билеты на завтрашние события
        tickets = db.query(models.Ticket).join(models.Event).filter(
            func.cast(models.Event.start_date, Date) == tomorrow
        ).all()

        count = 0
        for ticket in tickets:
            # Проверяем, не отправляли ли мы уже это уведомление
            existing_notif = db.query(models.Notification).filter(
                models.Notification.user_id == ticket.user_id,
                models.Notification.title == "Напоминание о событии",
                models.Notification.message.like(f"%{ticket.event.title}%")
            ).first()

            if not existing_notif:
                new_notif = models.Notification(
                    user_id=ticket.user_id,
                    title="Напоминание о событии",
                    message=f"Завтра состоится событие «{ticket.event.title}». Не забудьте ваш билет!",
                    type="reminder"
                )
                db.add(new_notif)
                count += 1

        db.commit()
        print(f"✅ Создано напоминаний: {count}")
    except Exception as e:
        print(f"❌ Ошибка при создании напоминаний: {e}")
    finally:
        db.close()
# Функция, которая будет запускаться по расписанию
def generate_evening_report():
    print("⏳ Запуск автоматической генерации отчета...")

    # ИСправлено: обращаемся через database.SessionLocal()
    db = database.SessionLocal()
    try:
        today = datetime.now().date()

        # Для вечернего отчета тоже используем created_at
        new_users = db.query(models.User).filter(
            func.cast(models.User.created_at, Date) == today
        ).count()

        tickets_count = db.query(models.Ticket).count()

        report_data = {
            "date": today.strftime("%Y-%m-%d"),
            "status": "Автоматический вечерний отчет сгенерирован",
            "stats": {
                "new_users": new_users,
                "total_tickets": tickets_count
            }
        }

        # Сохраняем отчет в файл на сервере (например, в папку reports)
        os.makedirs("reports", exist_ok=True)
        filename = f"reports/report_{today}.json"

        with open(filename, "w", encoding="utf-8") as f:
            json.dump(report_data, f, ensure_ascii=False, indent=4)

        print(f"✅ Вечерний отчет успешно сохранен: {filename}")

    except Exception as e:
        print(f"❌ Ошибка при генерации отчета: {e}")
    finally:
        db.close()

# Настройка планировщика (запускаем вместе со стартом FastAPI)
scheduler = BackgroundScheduler()

# Настраиваем задачу: каждый день (day_of_week='mon-sun') в 20:00
scheduler.add_job(generate_evening_report, 'cron', hour=20, minute=0)

scheduler.start()


# При выключении сервера останавливаем планировщик
@app.on_event("shutdown")
def shutdown_event():
    scheduler.shutdown()

# --- Раздача загруженных файлов ---
from fastapi.staticfiles import StaticFiles
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")



class LocationCreate(BaseModel):
    name: str
    address: str
    lat: float
    lng: float

@app.post("/api/admin/locations")
def create_location(loc: LocationCreate, db: Session = Depends(get_db)):
    new_loc = models.Location(name=loc.name, address=loc.address)
    db.add(new_loc)
    db.flush()
    point_text = f"POINT({loc.lng} {loc.lat})"
    db.execute(
        text(f"""
            UPDATE locations 
            SET coordinates = geography::STGeomFromText('{point_text}', 4326)
            WHERE id = {new_loc.id}
        """)
    )
    db.commit()
    return {"id": new_loc.id}

