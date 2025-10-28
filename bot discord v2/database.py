"""Module de base de données SQLite pour le bot Discord"""
import sqlite3
import aiosqlite
import json
from typing import Optional, Dict, List
import logging

logger = logging.getLogger('Database')

class Database:
    def __init__(self, db_path: str = "database.db"):
        self.db_path = db_path
    
    async def init_db(self):
        """Initialise la base de données avec toutes les tables"""
        async with aiosqlite.connect(self.db_path) as db:
            # Table des serveurs
            await db.execute("""
                CREATE TABLE IF NOT EXISTS guilds (
                    guild_id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    settings TEXT DEFAULT '{}'
                )
            """)
            
            # Table des logs
            await db.execute("""
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER,
                    action TEXT NOT NULL,
                    details TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Table des sanctions (bans, kicks, warns, etc.)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS moderation (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    moderator_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    reason TEXT,
                    duration INTEGER,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    active BOOLEAN DEFAULT 1
                )
            """)
            
            # Table des backups automatiques (1 par serveur, remplacée toutes les heures)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS autobackups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL UNIQUE,
                    guild_name TEXT NOT NULL,
                    backup_data TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            await db.commit()
            logger.info("Base de donnees initialisee avec toutes les tables")
    
    async def add_log(self, guild_id: int, action: str, user_id: Optional[int] = None, details: Optional[str] = None):
        """Ajoute une entrée dans les logs"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO logs (guild_id, user_id, action, details) VALUES (?, ?, ?, ?)",
                (guild_id, user_id, action, details)
            )
            await db.commit()

# Instance globale
db = Database()