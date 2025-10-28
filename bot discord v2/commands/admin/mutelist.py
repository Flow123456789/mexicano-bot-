import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timezone
from database import db

__restricted__ = True

class Mutelist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="mutelist", description="Affiche les membres mute avec bouton de démute")
    @app_commands.default_permissions(administrator=True)
    async def mutelist(self, interaction: discord.Interaction):
        # Vérification des permissions
        if not interaction.user.guild_permissions.moderate_members:
            return await interaction.response.send_message(
                "❌ Vous n'avez pas la permission de modérer des membres.",
                ephemeral=True
            )
        
        await interaction.response.defer(ephemeral=True)
        
        # Récupérer tous les membres mute via l'API Discord
        found = False
        now = datetime.now(timezone.utc)
        
        for member in interaction.guild.members:
            # Vérifier si le membre a un timeout actif
            if member.timed_out_until and member.timed_out_until > now:
                found = True
                
                # Calculer le temps restant
                remaining = member.timed_out_until - now
                hours = int(remaining.total_seconds()) // 3600
                minutes = (int(remaining.total_seconds()) % 3600) // 60
                
                # Récupérer les infos de la DB si disponible
                try:
                    import aiosqlite
                    async with aiosqlite.connect(db.db_path) as database:
                        database.row_factory = aiosqlite.Row
                        async with database.execute(
                            """
                            SELECT * FROM moderation 
                            WHERE guild_id = ? AND user_id = ? AND action = 'MUTE' AND active = 1
                            ORDER BY timestamp DESC LIMIT 1
                            """,
                            (interaction.guild_id, member.id)
                        ) as cursor:
                            mute_record = await cursor.fetchone()
                except:
                    mute_record = None
                
                # Créer l'embed
                embed = discord.Embed(
                    title=f"🔇 {member.name}",
                    description=(
                        f"⏳ **Temps restant :** {hours}h {minutes}min\n"
                        f"📜 **Raison :** {mute_record['reason'] if mute_record else 'Non spécifiée'}\n"
                        f"👮 **Modérateur :** <@{mute_record['moderator_id']}>" if mute_record else "👮 **Modérateur :** Inconnu"
                    ),
                    color=discord.Color.orange()
                )
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text=f"ID: {member.id}")
                
                # Bouton de démute
                class UnmuteButton(discord.ui.Button):
                    def __init__(self, member_obj, mute_record_id):
                        super().__init__(label="Démute", style=discord.ButtonStyle.green, emoji="🔊")
                        self.member_obj = member_obj
                        self.mute_record_id = mute_record_id
                    
                    async def callback(self, button_interaction: discord.Interaction):
                        # Vérifier les permissions
                        if not button_interaction.user.guild_permissions.moderate_members:
                            return await button_interaction.response.send_message(
                                "❌ Vous n'avez pas la permission de démute.",
                                ephemeral=True
                            )
                        
                        try:
                            # Retirer le timeout
                            await self.member_obj.timeout(None, reason=f"Démute par {button_interaction.user.name}")
                            
                            # Mettre à jour la base de données
                            if self.mute_record_id:
                                async with aiosqlite.connect(db.db_path) as database:
                                    await database.execute(
                                        "UPDATE moderation SET active = 0 WHERE id = ?",
                                        (self.mute_record_id,)
                                    )
                                    await database.commit()
                            
                            # Ajouter un log
                            await db.add_log(
                                guild_id=button_interaction.guild_id,
                                user_id=self.member_obj.id,
                                action="UNMUTE",
                                details=f"Démute par {button_interaction.user.name}"
                            )
                            
                            # Désactiver le bouton
                            self.disabled = True
                            self.label = "Démuté ✓"
                            self.style = discord.ButtonStyle.gray
                            
                            await button_interaction.response.edit_message(view=self.view)
                            await button_interaction.followup.send(
                                f"✅ **{self.member_obj.name}** a été démuté avec succès.",
                                ephemeral=True
                            )
                            
                        except discord.Forbidden:
                            await button_interaction.response.send_message(
                                "❌ Je n'ai pas les permissions pour démute cet utilisateur.",
                                ephemeral=True
                            )
                        except Exception as e:
                            await button_interaction.response.send_message(
                                f"❌ Erreur lors du démute : {e}",
                                ephemeral=True
                            )
                
                view = discord.ui.View(timeout=None)
                view.add_item(UnmuteButton(member, mute_record['id'] if mute_record else None))
                
                await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        
        if found:
            await interaction.followup.send(
                "🔍 **Liste des membres mute affichée ci-dessus.**",
                ephemeral=True
            )
        else:
            await interaction.followup.send(
                "✅ Aucun membre mute actuellement.",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(Mutelist(bot))