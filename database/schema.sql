-- 1. Категории событий
CREATE TABLE categories (
    id INT IDENTITY(1,1) PRIMARY KEY,
    name NVARCHAR(100) NOT NULL,
    icon_url NVARCHAR(MAX)
);

-- 2. Пользователи и роли [cite: 58]
CREATE TABLE users (
    id INT IDENTITY(1,1) PRIMARY KEY,
    email NVARCHAR(255) UNIQUE NOT NULL,
    password_hash NVARCHAR(MAX) NOT NULL,
    full_name NVARCHAR(255),
    role NVARCHAR(50) DEFAULT 'visitor', -- visitor, organizer, admin
    created_at DATETIME DEFAULT GETDATE()
);

-- 3. Локации (Места проведения) [cite: 35, 42]
CREATE TABLE locations (
    id INT IDENTITY(1,1) PRIMARY KEY,
    name NVARCHAR(255) NOT NULL,
    address NVARCHAR(MAX),
    -- Используем встроенный тип GEOGRAPHY для MS SQL Server
    coordinates GEOGRAPHY
);

-- 4. События [cite: 57]
CREATE TABLE events (
    id INT IDENTITY(1,1) PRIMARY KEY,
    title NVARCHAR(255) NOT NULL,
    description NVARCHAR(MAX),
    start_date DATETIME NOT NULL,
    end_date DATETIME,
    price DECIMAL(10, 2),
    category_id INT FOREIGN KEY REFERENCES categories(id),
    location_id INT FOREIGN KEY REFERENCES locations(id),
    organizer_id INT FOREIGN KEY REFERENCES users(id),
    status NVARCHAR(50) DEFAULT 'pending', -- pending, published, cancelled
    created_at DATETIME DEFAULT GETDATE()
);

-- 5. Медиа событий
CREATE TABLE event_media (
    id INT IDENTITY(1,1) PRIMARY KEY,
    event_id INT FOREIGN KEY REFERENCES events(id) ON DELETE CASCADE,
    file_url NVARCHAR(MAX) NOT NULL,
    is_main BIT DEFAULT 0 -- 0 для false, 1 для true
);

-- 6. Билеты [cite: 35, 60]
CREATE TABLE tickets (
    id INT IDENTITY(1,1) PRIMARY KEY,
    event_id INT FOREIGN KEY REFERENCES events(id),
    user_id INT FOREIGN KEY REFERENCES users(id),
    purchase_date DATETIME DEFAULT GETDATE(),
    payment_status NVARCHAR(50),
    payment_link NVARCHAR(MAX)
);

-- 7. Отзывы [cite: 35]
CREATE TABLE reviews (
    id INT IDENTITY(1,1) PRIMARY KEY,
    user_id INT FOREIGN KEY REFERENCES users(id),
    event_id INT FOREIGN KEY REFERENCES events(id) ON DELETE CASCADE,
    rating INT CHECK (rating >= 1 AND rating <= 5),
    comment NVARCHAR(MAX),
    created_at DATETIME DEFAULT GETDATE()
);

-- 8. Взаимодействия (для рекомендаций) [cite: 38, 61]
CREATE TABLE user_interactions (
    id INT IDENTITY(1,1) PRIMARY KEY,
    user_id INT FOREIGN KEY REFERENCES users(id),
    event_id INT FOREIGN KEY REFERENCES events(id),
    interaction_type NVARCHAR(50) NOT NULL, -- view, like, click
    weight FLOAT DEFAULT 1.0,
    created_at DATETIME DEFAULT GETDATE()
);