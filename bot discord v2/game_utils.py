"""
Utilitaires pour les jeux - À importer dans chaque commande de jeu
"""
import discord
import aiosqlite
from database import db
import random

async def check_game_channel(interaction, game_name):
    """
    Vérifie si la commande est utilisée dans le bon salon
    
    Args:
        interaction: L'interaction Discord
        game_name: Le nom du jeu (ex: "motus", "pendu")
    
    Returns:
        tuple: (bool: autorisé, str: message d'erreur ou None)
    """
    try:
        async with aiosqlite.connect(db.db_path) as database:
            async with database.execute(
                "SELECT channel_id FROM game_channels WHERE guild_id = ? AND game_name = ?",
                (interaction.guild_id, game_name)
            ) as cursor:
                result = await cursor.fetchone()
                
                if not result:
                    return True, None  # Pas de restriction si pas configuré
                
                if interaction.channel_id != result[0]:
                    channel = interaction.guild.get_channel(result[0])
                    if channel:
                        return False, f"❌ Cette commande ne peut être utilisée que dans {channel.mention}"
                    return False, "❌ Ce jeu n'est pas disponible dans ce salon."
                
                return True, None
    except:
        return True, None  # En cas d'erreur, autoriser quand même

async def init_game_stats_table():
    """Initialise la table des statistiques de jeux"""
    async with aiosqlite.connect(db.db_path) as database:
        await database.execute("""
            CREATE TABLE IF NOT EXISTS game_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                game_name TEXT NOT NULL,
                wins INTEGER DEFAULT 0,
                losses INTEGER DEFAULT 0,
                draws INTEGER DEFAULT 0,
                total_games INTEGER DEFAULT 0,
                total_attempts INTEGER DEFAULT 0,
                best_score INTEGER DEFAULT 0,
                last_played TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(guild_id, user_id, game_name)
            )
        """)
        await database.commit()

async def init_words_table():
    """Initialise la table des mots pour les jeux"""
    async with aiosqlite.connect(db.db_path) as database:
        await database.execute("""
            CREATE TABLE IF NOT EXISTS game_words (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                word TEXT NOT NULL UNIQUE,
                length INTEGER NOT NULL,
                language TEXT DEFAULT 'fr'
            )
        """)
        await database.commit()

async def load_words_from_file(filepath: str):
    """
    Charge les mots depuis un fichier texte vers la base de données
    
    Args:
        filepath: Chemin du fichier contenant les mots (un par ligne)
    """
    import os
    
    if not os.path.exists(filepath):
        return False
    
    await init_words_table()
    
    async with aiosqlite.connect(db.db_path) as database:
        # Vérifier si des mots existent déjà
        async with database.execute("SELECT COUNT(*) FROM game_words") as cursor:
            result = await cursor.fetchone()
            if result[0] > 0:
                return True  # Déjà chargé
        
        # Charger les mots
        with open(filepath, 'r', encoding='utf-8') as f:
            words = [line.strip().upper() for line in f if line.strip()]
        
        # Insérer dans la DB
        for word in words:
            try:
                await database.execute(
                    "INSERT OR IGNORE INTO game_words (word, length) VALUES (?, ?)",
                    (word, len(word))
                )
            except:
                pass
        
        await database.commit()
        return True

async def get_random_word(min_length: int = 3, max_length: int = 15):
    """
    Récupère un mot aléatoire de la base de données
    
    Args:
        min_length: Longueur minimale
        max_length: Longueur maximale
    
    Returns:
        str: Un mot aléatoire ou None
    """
    await init_words_table()
    
    async with aiosqlite.connect(db.db_path) as database:
        async with database.execute(
            "SELECT word FROM game_words WHERE length BETWEEN ? AND ? ORDER BY RANDOM() LIMIT 1",
            (min_length, max_length)
        ) as cursor:
            result = await cursor.fetchone()
            return result[0] if result else None

async def record_game_result(guild_id: int, user_id: int, game_name: str, 
                            result: str, attempts: int = 0, score: int = 0):
    """
    Enregistre le résultat d'une partie
    
    Args:
        guild_id: ID du serveur
        user_id: ID de l'utilisateur
        game_name: Nom du jeu (ex: "motus", "pendu")
        result: "win", "loss", ou "draw"
        attempts: Nombre d'essais (pour motus, pendu, etc.)
        score: Score de la partie (optionnel)
    """
    await init_game_stats_table()
    
    async with aiosqlite.connect(db.db_path) as database:
        # Récupérer les stats actuelles
        async with database.execute(
            "SELECT wins, losses, draws, total_games, best_score FROM game_stats WHERE guild_id = ? AND user_id = ? AND game_name = ?",
            (guild_id, user_id, game_name)
        ) as cursor:
            current = await cursor.fetchone()
        
        if current:
            wins, losses, draws, total_games, best_score = current
            
            # Mettre à jour selon le résultat
            if result == "win":
                wins += 1
            elif result == "loss":
                losses += 1
            elif result == "draw":
                draws += 1
            
            total_games += 1
            
            # Mettre à jour le meilleur score si nécessaire
            if score > 0 and (best_score == 0 or score > best_score):
                best_score = score
            
            await database.execute("""
                UPDATE game_stats 
                SET wins = ?, losses = ?, draws = ?, total_games = ?, 
                    total_attempts = total_attempts + ?, best_score = ?, last_played = CURRENT_TIMESTAMP
                WHERE guild_id = ? AND user_id = ? AND game_name = ?
            """, (wins, losses, draws, total_games, attempts, best_score, guild_id, user_id, game_name))
        else:
            # Première partie
            wins = 1 if result == "win" else 0
            losses = 1 if result == "loss" else 0
            draws = 1 if result == "draw" else 0
            
            await database.execute("""
                INSERT INTO game_stats (guild_id, user_id, game_name, wins, losses, draws, total_games, total_attempts, best_score)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
            """, (guild_id, user_id, game_name, wins, losses, draws, attempts, score))
        
        await database.commit()

async def get_user_stats(guild_id: int, user_id: int, game_name: str = None):
    """
    Récupère les statistiques d'un utilisateur
    
    Args:
        guild_id: ID du serveur
        user_id: ID de l'utilisateur
        game_name: Nom du jeu (None = tous les jeux)
    
    Returns:
        dict ou list: Statistiques
    """
    await init_game_stats_table()
    
    async with aiosqlite.connect(db.db_path) as database:
        database.row_factory = aiosqlite.Row
        
        if game_name:
            # Stats pour un jeu spécifique
            async with database.execute(
                "SELECT * FROM game_stats WHERE guild_id = ? AND user_id = ? AND game_name = ?",
                (guild_id, user_id, game_name)
            ) as cursor:
                result = await cursor.fetchone()
                return dict(result) if result else None
        else:
            # Stats pour tous les jeux
            async with database.execute(
                "SELECT * FROM game_stats WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            ) as cursor:
                results = await cursor.fetchall()
                return [dict(row) for row in results]

async def get_leaderboard(guild_id: int, game_name: str, limit: int = 10):
    """
    Récupère le classement pour un jeu
    
    Args:
        guild_id: ID du serveur
        game_name: Nom du jeu
        limit: Nombre de joueurs à récupérer
    
    Returns:
        list: Liste des meilleurs joueurs
    """
    await init_game_stats_table()
    
    async with aiosqlite.connect(db.db_path) as database:
        database.row_factory = aiosqlite.Row
        async with database.execute("""
            SELECT user_id, wins, losses, draws, total_games, best_score, total_attempts
            FROM game_stats 
            WHERE guild_id = ? AND game_name = ?
            ORDER BY wins DESC, total_games ASC
            LIMIT ?
        """, (guild_id, game_name, limit)) as cursor:
            results = await cursor.fetchall()
            return [dict(row) for row in results]

# ==================== AJOUT POUR LA MUSIQUE ====================

async def check_music_channel(interaction):
    """
    Vérifie si la commande de musique est utilisée dans le bon salon
    
    Args:
        interaction: L'interaction Discord
    
    Returns:
        tuple: (bool: autorisé, str: message d'erreur ou None)
    """
    return await check_game_channel(interaction, "music")

# ================================================================

# Emojis pour les jeux
GAME_EMOJIS = {
    "motus": "🎯",
    "pendu": "👤",
    "morpion": "⭕",
    "puissance4": "🔴",
    "shifumi": "✊",
    "blackjack": "🃏",
    "devinette": "🤔",
    "quiz": "❓",
    "dés": "🎲",
    "akinator": "🧞",
    "music": "🎵"  # Ajout de l'emoji pour la musique
}

def get_game_emoji(game_name: str) -> str:
    """Retourne l'emoji associé au jeu"""
    return GAME_EMOJIS.get(game_name, "🎮")