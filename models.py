from sqlalchemy import  Float, Table
from sqlalchemy.sql import func
from .database import Base
from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime

# Вспомогательная таблица для связи "Многие-ко-Многим" (Избранное)
favorites = Table(
    "favorites",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("event_id", Integer, ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
)

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    full_name = Column(String)
    role = Column(String, default="visitor") # visitor, organizer, admin
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Связи
    events_organized = relationship("Event", back_populates="organizer")
    tickets = relationship("Ticket", back_populates="user")
    reviews = relationship("Review", back_populates="user")
    # Список избранных событий
    favorite_events = relationship("Event", secondary=favorites, back_populates="favorited_by")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete")

class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    icon_url = Column(Text)

    events = relationship("Event", back_populates="category")


class Location(Base):
    __tablename__ = "locations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    address = Column(Text)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)

    events = relationship("Event", back_populates="location")


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime)
    price = Column(Float, default=0.0)
    status = Column(String, default="pending")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    ticket_url = Column(Text, nullable=True)

    # Внешние ключи
    category_id = Column(Integer, ForeignKey("categories.id"))
    location_id = Column(Integer, ForeignKey("locations.id"))
    organizer_id = Column(Integer, ForeignKey("users.id"))

    # Связи
    category = relationship("Category", back_populates="events")

    # back_populates="events" означает, что в классе Location есть переменная "events"
    location = relationship("Location", back_populates="events")

    organizer = relationship("User", back_populates="events_organized")

    # Остальные связи оставляем как есть
    media = relationship("EventMedia", back_populates="event", cascade="all, delete-orphan")
    tickets = relationship("Ticket", back_populates="event")
    reviews = relationship("Review", back_populates="event")
    favorited_by = relationship("User", secondary=favorites, back_populates="favorite_events")

class EventMedia(Base):
    __tablename__ = "event_media"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("events.id", ondelete="CASCADE"))
    file_url = Column(Text, nullable=False)
    is_main = Column(Boolean, default=False)

    event = relationship("Event", back_populates="media")

class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("events.id"))
    user_id = Column(Integer, ForeignKey("users.id"))
    purchase_date = Column(DateTime(timezone=True), server_default=func.now())
    payment_status = Column(String)
    payment_link = Column(Text)

    event = relationship("Event", back_populates="tickets")
    user = relationship("User", back_populates="tickets")

class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    event_id = Column(Integer, ForeignKey("events.id", ondelete="CASCADE"))
    rating = Column(Integer)
    comment = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="reviews")
    event = relationship("Event", back_populates="reviews")

class UserInteraction(Base):
    """Таблица для сбора данных для рекомендательной системы"""
    __tablename__ = "user_interactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    event_id = Column(Integer, ForeignKey("events.id", ondelete="CASCADE"))
    interaction_type = Column(String) # view, like, click
    weight = Column(Float, default=1.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True) # Это твой NotifID
    user_id = Column(Integer, ForeignKey("users.id"))  # Кому отправлено
    title = Column(String(255), nullable=False)        # Наименование
    message = Column(Text, nullable=False)             # Текст уведомления
    type = Column(String(50))                          # Тип (system, reminder, promo)
    is_read = Column(Boolean, default=False)           # Прочитано ли? (очень полезно для фронта)
    created_at = Column(DateTime, default=datetime.utcnow) # Дата создания

    # Связь с пользователем
    user = relationship("User", back_populates="notifications")