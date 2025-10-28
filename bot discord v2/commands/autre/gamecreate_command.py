import discord
from discord import app_commands
from discord.ext import commands
import os
import aiosqlite

__restricted__ = True

class GameCreate(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def init_game_channels_table(self):
        """Initialise la table game_channels via game_utils"""
        from database import db
        async with aiosqlite.connect(db.db_path) as database:
            await database.execute("""
                CREATE TABLE IF NOT EXISTS game_channels (
                    guild_id INTEGER NOT NULL,
                    game_name TEXT NOT NULL,
                    channel_id INTEGER NOT NULL,
                    PRIMARY KEY (guild_id, game_name)
                )
            """)
            await database.commit()

    async def save_game_channel(self, guild_id: int, game_name: str, channel_id: int):
        """Enregistre un salon de jeu dans la DB"""
        from database import db
        async with aiosqlite.connect(db.db_path) as database:
            await database.execute(
                "INSERT OR REPLACE INTO game_channels (guild_id, game_name, channel_id) VALUES (?, ?, ?)",
                (guild_id, game_name, channel_id)
            )
            await database.commit()

    @app_commands.command(name="gamecreate", description="Crée automatiquement tous les salons de jeux et le salon musique")
    async def gamecreate(self, interaction: discord.Interaction):
        # Vérification admin
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                "❌ Seuls les administrateurs peuvent créer les salons.",
                ephemeral=True
            )
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            guild = interaction.guild
            channels_to_create = []
            
            # 1. Scanner les jeux
            games_path = "commands/games"
            if os.path.exists(games_path):
                for filename in os.listdir(games_path):
                    if filename.endswith(".py") and not filename.startswith("_"):
                        game_name = filename[:-3]
                        channels_to_create.append({
                            "name": game_name,
                            "channel_name": f"🎮│{game_name}",
                            "type": "game"
                        })
            
            # 2. Détecter la musique
            music_commands = []
            for cmd in self.bot.tree.get_commands():
                # Vérifier si c'est un groupe de commandes
                if hasattr(cmd, 'commands'):
                    # C'est un groupe, parcourir les sous-commandes
                    for subcmd in cmd.commands:
                        if hasattr(subcmd, 'binding') and subcmd.binding:
                            cog_name = subcmd.binding.__class__.__name__.lower()
                            if "music" in cog_name:
                                music_commands.append(subcmd.name)
                # Commande normale
                elif hasattr(cmd, 'binding') and cmd.binding:
                    cog_name = cmd.binding.__class__.__name__.lower()
                    if "music" in cog_name:
                        music_commands.append(cmd.name)
            
            if music_commands:
                channels_to_create.append({
                    "name": "music",
                    "channel_name": "🎵│musique",
                    "type": "music",
                    "commands": music_commands
                })
            
            if not channels_to_create:
                return await interaction.followup.send("❌ Aucun jeu ou musique détecté.", ephemeral=True)
            
            # 3. Initialiser la table
            await self.init_game_channels_table()
            
            # 4. Créer catégorie
            category = discord.utils.get(guild.categories, name="🎮 JEUX")
            if not category:
                category = await guild.create_category("🎮 JEUX")
            
            # 5. Créer salons
            created = []
            existing = []
            
            for item in channels_to_create:
                # Check si existe
                existing_channel = discord.utils.get(guild.text_channels, name=item["channel_name"])
                
                if existing_channel:
                    existing.append(item["channel_name"])
                    # Update DB
                    await self.save_game_channel(guild.id, item["name"], existing_channel.id)
                else:
                    # Créer salon
                    new_channel = await guild.create_text_channel(
                        name=item["channel_name"],
                        category=category
                    )
                    
                    # Save DB
                    await self.save_game_channel(guild.id, item["name"], new_channel.id)
                    
                    # Message bienvenue
                    embed = discord.Embed(
                        color=discord.Color.blue()
                    )
                    
                    if item["type"] == "music":
                        embed.title = "🎵 Bienvenue dans le salon de musique !"
                        embed.description = "Ce salon est dédié à la musique du bot. Vous pouvez jouer vos musiques préférées, gérer votre playlist personnelle et contrôler la lecture."
                        
                        embed.add_field(
                            name="🎵 Commandes disponibles",
                            value="\n".join([f"• `/{cmd}` - Commande de musique" for cmd in item["commands"]]),
                            inline=False
                        )
                        embed.add_field(
                            name="📌 Règles",
                            value="• Toutes les commandes de musique doivent être utilisées ici\n• Soyez respectueux avec les choix musicaux des autres\n• Amusez-vous bien !",
                            inline=False
                        )
                    else:
                        embed.title = f"🎮 Bienvenue dans le salon {item['name']} !"
                        embed.description = f"Ce salon est dédié au jeu **{item['name']}**. Lancez une partie et amusez-vous !"
                        
                        embed.add_field(
                            name="🎮 Comment jouer ?",
                            value=f"Utilisez la commande `/{item['name']}` pour lancer une partie !",
                            inline=False
                        )
                        embed.add_field(
                            name="📌 Règles",
                            value="• Ce salon est réservé à ce jeu uniquement\n• Soyez fair-play et respectueux\n• Bonne chance !",
                            inline=False
                        )
                    
                    embed.set_footer(text="Bon jeu à tous !" if item["type"] == "game" else "Bonne écoute à tous !")
                    
                    await new_channel.send(embed=embed)
                    created.append(item["channel_name"])
            
            # 6. Résumé
            embed = discord.Embed(title="✅ Terminé", color=discord.Color.green())
            embed.add_field(
                name="Résumé",
                value=f"**Créés :** {len(created)}\n**Existants :** {len(existing)}",
                inline=False
            )
            
            if created:
                embed.add_field(name="✅ Nouveaux salons", value="\n".join(created), inline=False)
            if existing:
                embed.add_field(name="ℹ️ Déjà existants", value="\n".join(existing), inline=False)
            
            await interaction.followup.send(embed=embed, ephemeral=True)
        
        except Exception as e:
            await interaction.followup.send(f"❌ Erreur : {str(e)}", ephemeral=True)

async def setup(bot):
    await bot.add_cog(GameCreate(bot))