-- Cloud Chatbot schema.
-- MySQL runs this file automatically the FIRST time the container starts with
-- an empty data volume (it is mounted into /docker-entrypoint-initdb.d/).
-- The database itself is created from MYSQL_DATABASE in .env.

CREATE TABLE IF NOT EXISTS conversations (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    -- Anonymous browser id from the signed session cookie. Every query
    -- filters on it so browsers only ever see their own conversations.
    session_id  CHAR(36)     NOT NULL,
    title       VARCHAR(255) NOT NULL DEFAULT 'New chat',
    created_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_conversations_session (session_id, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS messages (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    conversation_id BIGINT UNSIGNED NOT NULL,
    role            ENUM('user', 'assistant') NOT NULL,
    content         MEDIUMTEXT NOT NULL,
    created_at      DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_messages_conversation (conversation_id, id),
    CONSTRAINT fk_messages_conversation
        FOREIGN KEY (conversation_id) REFERENCES conversations (id)
        ON DELETE CASCADE  -- deleting a conversation deletes its messages
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
