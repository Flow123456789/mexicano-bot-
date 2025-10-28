import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timezone
from database import db

__restricted__ = True  # Commande réservée aux administrateurs

class Banlist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="banlist", description="Affiche les bannissements actifs avec bouton de déban")
    @app_commands.default_permissions(administrator=True)
    async def banlist(self, interaction: discord.Interaction):
        # Vérifier les permissions
        if not interaction.user.guild_permissions.ban_members:
            return await interaction.response.send_message(
                "❌ Vous n'avez pas la permission de gérer les bannissements.",
                ephemeral=True
            )
        
        await interaction.response.defer(ephemeral=True)
        
        # Récupérer tous les bannissements actifs depuis la base de données
        try:
            import aiosqlite
            async with aiosqlite.connect(db.db_path) as database:
                database.row_factory = aiosqlite.Row
                async with database.execute(
                    """
                    SELECT * FROM moderation 
                    WHERE guild_id = ? 
                    AND action = 'BAN' 
                    AND active = 1
                    ORDER BY timestamp DESC
                    """,
                    (interaction.guild_id,)
                ) as cursor:
                    bans = await cursor.fetchall()
        except Exception as e:
            return await interaction.followup.send(
                f"❌ Erreur lors de la récupération des bans : {e}",
                ephemeral=True
            )
        
        if not bans:
            return await interaction.followup.send(
                "✅ Aucun bannissement actif dans la base de données.",
                ephemeral=True
            )
        
        # Vérifier les bans Discord réels
        try:
            discord_bans = [entry async for entry in interaction.guild.bans(limit=None)]
            discord_ban_ids = {ban.user.id for ban in discord_bans}
        except:
            discord_ban_ids = set()
        
        found = False
        
        for ban_record in bans:
            user_id = ban_record['user_id']
            
            # Vérifier si l'utilisateur est toujours banni sur Discord
            if user_id not in discord_ban_ids:
                # Marquer comme inactif dans la DB si pas banni sur Discord
                try:
                    async with aiosqlite.connect(db.db_path) as database:
                        await database.execute(
                            "UPDATE moderation SET active = 0 WHERE id = ?",
                            (ban_record['id'],)
                        )
                        await database.commit()
                except:
                    pass
                continue
            
            # Vérifier l'expiration si une durée est définie
            if ban_record['duration']:
                ban_timestamp = datetime.fromisoformat(ban_record['timestamp'])
                expiration = ban_timestamp.timestamp() + ban_record['duration']
                now = datetime.now(timezone.utc).timestamp()
                
                if now >= expiration:
                    # Ban expiré, débannir automatiquement
                    try:
                        user = discord.Object(id=user_id)
                        await interaction.guild.unban(user, reason="Durée de bannissement expirée")
                        
                        # Marquer comme inactif dans la DB
                        async with aiosqlite.connect(db.db_path) as database:
                            await database.execute(
                                "UPDATE moderation SET active = 0 WHERE id = ?",
                                (ban_record['id'],)
                            )
                            await database.commit()
                    except:
                        pass
                    continue
                
                remaining = expiration - now
                hours = int(remaining) // 3600
                minutes = (int(remaining) % 3600) // 60
                time_info = f"⏳ Temps restant : {hours}h {minutes}min"
            else:
                time_info = "⏳ Bannissement permanent"
            
            # Récupérer les infos de l'utilisateur
            try:
                user = await self.bot.fetch_user(user_id)
                display_name = user.name
                avatar_url = user.display_avatar.url
            except:
                display_name = f"Utilisateur inconnu ({user_id})"
                avatar_url = None
            
            # Créer l'embed
            embed = discord.Embed(
                title=f"🔨 {display_name}",
                description=(
                    f"📜 **Raison :** {ban_record['reason'] or 'Non spécifiée'}\n"
                    f"{time_info}\n"
                    f"👮 **Modérateur :** <@{ban_record['moderator_id']}>\n"
                    f"📅 **Date :** {ban_record['timestamp'][:16]}"
                ),
                color=discord.Color.red()
            )
            
            if avatar_url:
                embed.set_thumbnail(url=avatar_url)
            
            embed.set_footer(text=f"ID: {user_id} • Ban #{ban_record['id']}")
            
            # Créer le bouton de déban
            class UnbanButton(discord.ui.Button):
                def __init__(self, user_id, ban_id, display_name):
                    super().__init__(label="Débannir", style=discord.ButtonStyle.green, emoji="✅")
                    self.user_id = user_id
                    self.ban_id = ban_id
                    self.display_name = display_name
                
                async def callback(self, button_interaction: discord.Interaction):
                    # Vérifier les permissions
                    if not button_interaction.user.guild_permissions.ban_members:
                        return await button_interaction.response.send_message(
                            "❌ Vous n'avez pas la permission de débannir.",
                            ephemeral=True
                        )
                    
                    try:
                        # Débannir sur Discord
                        user = discord.Object(id=self.user_id)
                        await button_interaction.guild.unban(
                            user,
                            reason=f"Débanni par {button_interaction.user.name}"
                        )
                        
                        # Mettre à jour la base de données
                        async with aiosqlite.connect(db.db_path) as database:
                            await database.execute(
                                "UPDATE moderation SET active = 0 WHERE id = ?",
                                (self.ban_id,)
                            )
                            await database.commit()
                        
                        # Ajouter un log
                        await db.add_log(
                            guild_id=button_interaction.guild_id,
                            user_id=self.user_id,
                            action="UNBAN",
                            details=f"Débanni par {button_interaction.user.name}"
                        )
                        
                        # Désactiver le bouton
                        self.disabled = True
                        self.label = "Débanni ✓"
                        self.style = discord.ButtonStyle.gray
                        
                        await button_interaction.response.edit_message(view=self.view)
                        await button_interaction.followup.send(
                            f"✅ **{self.display_name}** a été débanni avec succès.",
                            ephemeral=True
                        )
                        
                    except discord.NotFound:
                        await button_interaction.response.send_message(
                            "❌ Cet utilisateur n'est pas banni.",
                            ephemeral=True
                        )
                    except discord.Forbidden:
                        await button_interaction.response.send_message(
                            "❌ Je n'ai pas les permissions pour débannir cet utilisateur.",
                            ephemeral=True
                        )
                    except Exception as e:
                        await button_interaction.response.send_message(
                            f"❌ Erreur lors du débannissement : {e}",
                            ephemeral=True
                        )
            
            view = discord.ui.View(timeout=None)
            view.add_item(UnbanButton(user_id, ban_record['id'], display_name))
            
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            found = True
        
        if found:
            await interaction.followup.send(
                "🔍 **Liste des bannissements actifs affichée ci-dessus.**",
                ephemeral=True
            )
        else:
            await interaction.followup.send(
                "✅ Aucun bannissement actif trouvé.",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(Banlist(bot))