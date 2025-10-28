import discord
from discord import app_commands
from discord.ext import commands

# Commande réservée aux admins (invisible pour les autres)
__restricted__ = True

class BanCommand(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @app_commands.command(name="ban", description="Bannir un membre du serveur")
    @app_commands.describe(
        member="Le membre à bannir",
        reason="Raison du bannissement"
    )
    async def ban(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "Aucune raison fournie"
    ):
        # Vérification des permissions
        if not interaction.user.guild_permissions.ban_members:
            await interaction.response.send_message(
                "❌ Vous n'avez pas la permission de bannir des membres.",
                ephemeral=True
            )
            return
        
        # Vérifier que l'utilisateur ne se ban pas lui-même
        if member == interaction.user:
            await interaction.response.send_message(
                "❌ Vous ne pouvez pas vous bannir vous-même !",
                ephemeral=True
            )
            return
        
        # Vérifier la hiérarchie des rôles
        if member.top_role >= interaction.user.top_role:
            await interaction.response.send_message(
                "❌ Vous ne pouvez pas bannir ce membre (rôle supérieur ou égal au vôtre).",
                ephemeral=True
            )
            return
        
        # Vérifier que le bot peut bannir ce membre
        if member.top_role >= interaction.guild.me.top_role:
            await interaction.response.send_message(
                "❌ Je ne peux pas bannir ce membre (son rôle est supérieur ou égal au mien).",
                ephemeral=True
            )
            return
        
        # Envoyer un MP au membre AVANT de le bannir
        dm_sent = False
        try:
            dm_embed = discord.Embed(
                title="🔨 Vous avez été banni",
                description=f"Vous avez été banni du serveur **{interaction.guild.name}**",
                color=discord.Color.red()
            )
            dm_embed.add_field(name="Raison", value=reason, inline=False)
            dm_embed.add_field(name="Modérateur", value=interaction.user.name, inline=True)
            dm_embed.set_thumbnail(url=interaction.guild.icon.url if interaction.guild.icon else None)
            dm_embed.set_footer(text=f"Serveur: {interaction.guild.name}")
            
            await member.send(embed=dm_embed)
            dm_sent = True
        except:
            pass
        
        # Bannir le membre
        try:
            await member.ban(reason=f"{reason} (par {interaction.user.name})")
            
            # Enregistrer dans la base de données
            try:
                import aiosqlite
                from database import db
                
                # Ajouter dans la table moderation
                async with aiosqlite.connect(db.db_path) as database:
                    await database.execute(
                        """
                        INSERT INTO moderation (guild_id, user_id, moderator_id, action, reason, active)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (interaction.guild_id, member.id, interaction.user.id, "BAN", reason, 1)
                    )
                    await database.commit()
                
                # Ajouter aussi dans les logs
                await db.add_log(
                    guild_id=interaction.guild.id,
                    user_id=member.id,
                    action="BAN",
                    details=f"Banni par {interaction.user.name} - Raison: {reason}"
                )
            except Exception as e:
                print(f"Erreur DB: {e}")
            
            # Confirmation
            embed = discord.Embed(
                title="🔨 Membre banni",
                description=f"{member.mention} (`{member.name}`) a été banni du serveur",
                color=discord.Color.red()
            )
            embed.add_field(name="Raison", value=reason, inline=False)
            embed.add_field(name="Modérateur", value=interaction.user.mention, inline=True)
            embed.add_field(
                name="Message privé",
                value="✅ Envoyé" if dm_sent else "❌ Non envoyé (MPs désactivés)",
                inline=True
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            embed.set_footer(text=f"ID: {member.id}")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Je n'ai pas les permissions nécessaires pour bannir ce membre.",
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur lors du bannissement : {str(e)}",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(BanCommand(bot))