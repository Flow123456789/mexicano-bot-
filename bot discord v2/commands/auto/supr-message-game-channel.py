import discord
from discord import app_commands
from discord.ext import commands, tasks
import aiosqlite

class GameChannelCleaner(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
        # Démarrer le nettoyage automatique
        self.auto_clean.start()
    
    def cog_unload(self):
        """Arrêter la tâche lors du déchargement du cog"""
        self.auto_clean.cancel()
    
    async def get_all_game_channels(self) -> list:
        """Récupère tous les salons de jeux de tous les serveurs"""
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                async with database.execute(
                    "SELECT guild_id, channel_id FROM game_channels"
                ) as cursor:
                    return await cursor.fetchall()
        except:
            return []
    
    @tasks.loop(seconds=10)
    async def auto_clean(self):
        """Nettoie automatiquement les salons de jeux toutes les 10 secondes"""
        game_channels = await self.get_all_game_channels()
        
        for guild_id, channel_id in game_channels:
            try:
                guild = self.bot.get_guild(guild_id)
                if not guild:
                    continue
                
                channel = guild.get_channel(channel_id)
                if not channel:
                    continue
                
                # Récupérer les messages récents (limite 100)
                messages_to_delete = []
                async for message in channel.history(limit=100):
                    # Garder seulement les messages du bot
                    if not message.author.bot:
                        messages_to_delete.append(message)
                
                # Supprimer les messages (par lots de 100 max)
                if messages_to_delete:
                    try:
                        # Discord limite la suppression en masse à 100 messages
                        await channel.delete_messages(messages_to_delete[:100])
                        print(f"🧹 {len(messages_to_delete)} message(s) supprimé(s) dans #{channel.name}")
                    except discord.Forbidden:
                        print(f"❌ Pas de permission pour supprimer dans #{channel.name}")
                    except discord.HTTPException as e:
                        # Si erreur (messages trop vieux), supprimer un par un
                        for msg in messages_to_delete:
                            try:
                                await msg.delete()
                            except:
                                pass
            
            except Exception as e:
                print(f"Erreur lors du nettoyage: {e}")
    
    @auto_clean.before_loop
    async def before_auto_clean(self):
        """Attendre que le bot soit prêt avant de démarrer le nettoyage"""
        await self.bot.wait_until_ready()
    
    @commands.Cog.listener()
    async def on_ready(self):
        """Message au démarrage"""
        print("✅ Nettoyage automatique des salons de jeux activé (toutes les 10s)")
    
    @app_commands.command(name="listgamechannels", description="Liste tous les salons de jeux configurés")
    async def list_game_channels(self, interaction: discord.Interaction):
        """Liste tous les salons de jeux configurés"""
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                async with database.execute(
                    "SELECT channel_id, game_name FROM game_channels WHERE guild_id = ?",
                    (interaction.guild.id,)
                ) as cursor:
                    results = await cursor.fetchall()
        except:
            results = []
        
        if not results:
            embed = discord.Embed(
                title="📋 Salons de jeux",
                description="Aucun salon de jeu configuré\nUtilisez `/gamecreate` pour créer les salons",
                color=discord.Color.blue()
            )
        else:
            embed = discord.Embed(
                title="📋 Salons de jeux configurés",
                description="Liste des jeux et leurs salons associés",
                color=discord.Color.blue()
            )
            
            for channel_id, game_name in results:
                channel = interaction.guild.get_channel(channel_id)
                if channel:
                    embed.add_field(
                        name=f"🎮 {game_name.capitalize()}",
                        value=channel.mention,
                        inline=True
                    )
                else:
                    embed.add_field(
                        name=f"🎮 {game_name.capitalize()}",
                        value="⚠️ Salon introuvable",
                        inline=True
                    )
        
        embed.set_footer(text="🧹 Nettoyage automatique toutes les 10s")
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(GameChannelCleaner(bot))