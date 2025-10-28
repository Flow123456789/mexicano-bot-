import discord
from discord import app_commands
from discord.ext import commands
from datetime import timedelta
from typing import Optional

__restricted__ = True

class MuteCommand(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @app_commands.command(name="mute", description="Mute un membre du serveur")
    @app_commands.describe(
        member="Le membre à mute",
        duree="Durée (ex: 10s, 5m, 2h, 1d - max 28j)",
        reason="Raison du mute"
    )
    async def mute(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        duree: str,
        reason: str = "Aucune raison fournie"
    ):
        # Vérification des permissions
        if not interaction.user.guild_permissions.moderate_members:
            await interaction.response.send_message(
                "❌ Vous n'avez pas la permission de modérer des membres.",
                ephemeral=True
            )
            return
        
        if member == interaction.user:
            await interaction.response.send_message(
                "❌ Vous ne pouvez pas vous mute vous-même !",
                ephemeral=True
            )
            return
        
        if member.top_role >= interaction.user.top_role:
            await interaction.response.send_message(
                "❌ Vous ne pouvez pas mute ce membre (rôle supérieur ou égal).",
                ephemeral=True
            )
            return
        
        if member.top_role >= interaction.guild.me.top_role:
            await interaction.response.send_message(
                "❌ Je ne peux pas mute ce membre (son rôle est supérieur au mien).",
                ephemeral=True
            )
            return
        
        # Parser la durée
        try:
            duree_lower = duree.lower().strip()
            
            if duree_lower.endswith('s'):
                secondes = int(duree_lower[:-1])
                duree_minutes = secondes / 60
                duree_display = f"{secondes} seconde(s)"
            elif duree_lower.endswith('m'):
                duree_minutes = int(duree_lower[:-1])
                duree_display = f"{int(duree_minutes)} minute(s)"
            elif duree_lower.endswith('h'):
                heures = int(duree_lower[:-1])
                duree_minutes = heures * 60
                duree_display = f"{heures} heure(s)"
            elif duree_lower.endswith('d') or duree_lower.endswith('j'):
                jours = int(duree_lower[:-1])
                duree_minutes = jours * 1440
                duree_display = f"{jours} jour(s)"
            else:
                await interaction.response.send_message(
                    "❌ Format invalide. Utilisez: `10s`, `5m`, `2h`, `1d`",
                    ephemeral=True
                )
                return
            
            # Vérifier les limites (1 seconde minimum, 28 jours maximum)
            if duree_minutes < 0.0166:  # 1 seconde
                await interaction.response.send_message(
                    "❌ La durée minimale est de 1 seconde.",
                    ephemeral=True
                )
                return
            
            if duree_minutes > 40320:  # 28 jours
                await interaction.response.send_message(
                    "❌ La durée maximale est de 28 jours.",
                    ephemeral=True
                )
                return
                
        except ValueError:
            await interaction.response.send_message(
                "❌ Format invalide. Utilisez: `10s`, `5m`, `2h`, `1d`",
                ephemeral=True
            )
            return
        
        # Répondre immédiatement
        await interaction.response.send_message(
            "🔄 Mute en cours...",
            ephemeral=True
        )
        
        # MP au membre
        dm_sent = False
        try:
            dm_embed = discord.Embed(
                title="🔇 Vous avez été mute",
                description=f"Vous avez été mute sur le serveur **{interaction.guild.name}**",
                color=discord.Color.orange()
            )
            dm_embed.add_field(name="Durée", value=duree_display, inline=True)
            dm_embed.add_field(name="Raison", value=reason, inline=False)
            dm_embed.add_field(name="Modérateur", value=interaction.user.name, inline=True)
            dm_embed.set_thumbnail(url=interaction.guild.icon.url if interaction.guild.icon else None)
            dm_embed.set_footer(text=f"Serveur: {interaction.guild.name}")
            await member.send(embed=dm_embed)
            dm_sent = True
        except:
            pass
        
        # Mute avec timeout Discord natif
        try:
            # Convertir en timedelta (Discord attend des minutes)
            timeout_duration = timedelta(minutes=duree_minutes)
            await member.timeout(timeout_duration, reason=f"{reason} (par {interaction.user.name})")
            
            # Enregistrer dans la base de données
            try:
                import aiosqlite
                from database import db
                
                # Ajouter dans la table moderation
                async with aiosqlite.connect(db.db_path) as database:
                    await database.execute(
                        """
                        INSERT INTO moderation (guild_id, user_id, moderator_id, action, reason, duration, active)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (interaction.guild_id, member.id, interaction.user.id, "MUTE", reason, int(duree_minutes * 60), 1)
                    )
                    await database.commit()
                
                # Log
                await db.add_log(
                    guild_id=interaction.guild.id,
                    user_id=member.id,
                    action="MUTE",
                    details=f"Mute par {interaction.user.name} pour {duree_display} - Raison: {reason}"
                )
            except Exception as e:
                print(f"Erreur DB: {e}")
            
            # Confirmation
            embed = discord.Embed(
                title="🔇 Membre mute",
                description=f"{member.mention} (`{member.name}`) a été mute",
                color=discord.Color.orange()
            )
            embed.add_field(name="Durée", value=duree_display, inline=True)
            embed.add_field(name="Raison", value=reason, inline=False)
            embed.add_field(name="Modérateur", value=interaction.user.mention, inline=True)
            embed.add_field(name="Message privé", value="✅ Envoyé" if dm_sent else "❌ Non envoyé", inline=True)
            embed.set_thumbnail(url=member.display_avatar.url)
            embed.set_footer(text=f"ID: {member.id}")
            
            await interaction.edit_original_response(content=None, embed=embed)
            
        except discord.Forbidden:
            await interaction.edit_original_response(content="❌ Permissions insuffisantes.")
        except Exception as e:
            await interaction.edit_original_response(content=f"❌ Erreur : {str(e)}")

async def setup(bot):
    await bot.add_cog(MuteCommand(bot))