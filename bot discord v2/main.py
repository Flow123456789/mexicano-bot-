import discord
from discord.ext import commands
import os
import asyncio
from cryptography.fernet import Fernet
from dotenv import load_dotenv
import logging

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('DiscordBot')

# Chargement des variables d'environnement
load_dotenv()

def create_missing_files():
    """Crée les fichiers nécessaires s'ils n'existent pas"""
    
    # Créer le dossier commands s'il n'existe pas
    if not os.path.exists("commands"):
        os.makedirs("commands")
        logger.info("📁 Dossier 'commands/' créé")
    
    # Créer database.py s'il n'existe pas
    if not os.path.exists("database.py"):
        logger.info("📄 Création de database.py...")
        with open("database.py", "w", encoding="utf-8") as f:
            f.write('''"""Module de base de données SQLite pour le bot Discord"""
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
        """Initialise la base de données"""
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
            
            await db.commit()
            logger.info("✅ Base de données initialisée")
    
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
''')
        logger.info("✅ database.py créé")
    
    # Créer events.py s'il n'existe pas
    if not os.path.exists("events.py"):
        logger.info("📄 Création de events.py...")
        with open("events.py", "w", encoding="utf-8") as f:
            f.write('''"""Gestionnaire d\'événements du bot Discord"""
import discord
from discord.ext import commands
import logging

logger = logging.getLogger('Events')

class EventsHandler(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        """Quand le bot rejoint un serveur"""
        logger.info(f"✅ Bot ajouté au serveur: {guild.name} (ID: {guild.id})")
    
    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild):
        """Quand le bot est retiré d\'un serveur"""
        logger.info(f"❌ Bot retiré du serveur: {guild.name} (ID: {guild.id})")

async def setup(bot):
    await bot.add_cog(EventsHandler(bot))
''')
        logger.info("✅ events.py créé")

class DiscordBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.guilds = True
        
        super().__init__(
            command_prefix="!",
            intents=intents,
            help_command=None
        )
        
    async def setup_hook(self):
        """Chargement automatique des commandes au démarrage"""
        # Initialisation de la base de données
        try:
            from database import db
            await db.init_db()
            logger.info("✅ Base de données initialisée")
        except Exception as e:
            logger.warning(f"⚠️ Base de données non disponible : {e}")
        
        # Chargement du système d'événements
        try:
            await self.load_extension("events")
            logger.info("✅ Système d'événements chargé")
        except Exception as e:
            logger.warning(f"⚠️ Events.py non chargé : {e}")
        
        # Chargement des commandes
        await self.load_commands()
        
    async def load_commands(self):
        """Charge récursivement toutes les commandes depuis le dossier commands/"""
        commands_loaded = 0
        commands_failed = 0
        
        logger.info("🔍 Recherche des commandes...")
        
        if not os.path.exists("commands"):
            logger.warning("⚠️ Aucun dossier 'commands/' trouvé")
            return
        
        for root, _, files in os.walk("commands"):
            for filename in files:
                if filename.endswith(".py") and not filename.startswith("_"):
                    # Création du chemin du module
                    rel_path = os.path.join(root, filename)
                    module_path = rel_path.replace(os.sep, ".")[:-3]
                    
                    try:
                        # Chargement de l'extension
                        await self.load_extension(module_path)
                        
                        # Vérification des restrictions
                        await self.apply_restrictions(module_path, rel_path)
                        
                        commands_loaded += 1
                        logger.info(f"✅ {module_path}")
                        
                    except Exception as e:
                        commands_failed += 1
                        logger.error(f"❌ {module_path} : {e}")
        
        logger.info(f"📊 {commands_loaded} chargée(s), {commands_failed} échec(s)")
    
    async def apply_restrictions(self, module_path: str, file_path: str):
        """Applique les restrictions administrateur aux commandes marquées"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
                
            # Vérification de la restriction admin
            if "__restricted__ = True" in content or "__admin_only__ = True" in content:
                # Application des permissions admin
                for cmd in self.tree.get_commands():
                    if hasattr(cmd, 'callback') and hasattr(cmd.callback, '__module__'):
                        if cmd.callback.__module__ == module_path:
                            cmd.default_permissions = discord.Permissions(administrator=True)
                            cmd.dm_permission = False
                            logger.info(f"🔒 {cmd.name} → Admin uniquement")
                            
        except Exception as e:
            logger.warning(f"⚠️ Erreur restrictions {module_path} : {e}")
    
    async def on_ready(self):
        """Événement déclenché quand le bot est prêt"""
        logger.info(f"✅ Connecté : {self.user}")
        logger.info(f"📋 ID : {self.user.id}")
        logger.info(f"🌐 {len(self.guilds)} serveur(s)")
        
        # Synchronisation des commandes slash
        try:
            synced = await self.tree.sync()
            logger.info(f"✅ {len(synced)} commande(s) slash synchronisée(s)")
        except Exception as e:
            logger.error(f"❌ Erreur sync slash commands : {e}")
        
        # Statut du bot
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name=f"{len(self.guilds)} serveurs"
            ),
            status=discord.Status.online
        )

def decrypt_token() -> str:
    """Déchiffre le token du bot depuis les variables d'environnement"""
    encrypted_token = os.getenv("ENCRYPTED_TOKEN")
    encryption_key = os.getenv("ENCRYPTION_KEY")
    
    if not encrypted_token or not encryption_key:
        logger.error("❌ Token ou clé manquant dans .env")
        raise ValueError("Token ou clé de chiffrement non configuré")
    
    try:
        fernet = Fernet(encryption_key.encode())
        token = fernet.decrypt(encrypted_token.encode()).decode()
        return token
    except Exception as e:
        logger.error(f"❌ Erreur déchiffrement token : {e}")
        raise

async def main():
    """Fonction principale pour lancer le bot"""
    # Créer les fichiers manquants
    create_missing_files()
    
    bot = DiscordBot()
    
    try:
        token = decrypt_token()
        await bot.start(token)
    except KeyboardInterrupt:
        logger.info("🛑 Arrêt du bot")
    except Exception as e:
        logger.error(f"❌ Erreur critique : {e}")
    finally:
        await bot.close()

if __name__ == "__main__":
    asyncio.run(main())