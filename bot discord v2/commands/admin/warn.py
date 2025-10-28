import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta, timezone

__restricted__ = True

class Warn(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="warn", description="Avertit un membre. 3 warns = mute 24h automatique")
    @app_commands.describe(
        membre="Le membre à avertir",
        raison="Raison de l'avertissement"
    )
    async def warn(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        raison: str = "Aucune raison fournie"
    ):
        # Vérifications
        if not interaction.user.guild_permissions.moderate_members:
            await interaction.response.send_message(
                "❌ Vous n'avez pas la permission de modérer des membres.",
                ephemeral=True
            )
            return
        
        if membre == interaction.user:
            await interaction.response.send_message(
                "❌ Vous ne pouvez pas vous avertir vous-même.",
                ephemeral=True
            )
            return

        if membre.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ Vous ne pouvez pas avertir un administrateur.",
                ephemeral=True
            )
            return
        
        # Répondre IMMÉDIATEMENT
        await interaction.response.send_message("🔄 Traitement...", ephemeral=True)
        
        # Tout faire en une seule connexion DB
        try:
            import aiosqlite
            from database import db
            
            async with aiosqlite.connect(db.db_path) as database:
                # 1. Compter les warns
                async with database.execute(
                    "SELECT COUNT(*) FROM moderation WHERE guild_id = ? AND user_id = ? AND action = 'WARN' AND active = 1",
                    (interaction.guild_id, membre.id)
                ) as cursor:
                    result = await cursor.fetchone()
                    warn_count = (result[0] if result else 0) + 1
                
                # 2. Ajouter le warn
                await database.execute(
                    "INSERT INTO moderation (guild_id, user_id, moderator_id, action, reason, active) VALUES (?, ?, ?, ?, ?, ?)",
                    (interaction.guild_id, membre.id, interaction.user.id, "WARN", raison, 1)
                )
                
                # 3. Si 3+ warns, ajouter mute et reset warns
                if warn_count >= 3:
                    await database.execute(
                        "INSERT INTO moderation (guild_id, user_id, moderator_id, action, reason, duration, active) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (interaction.guild_id, membre.id, self.bot.user.id, "MUTE", "Mute auto (3 warns)", 86400, 1)
                    )
                    await database.execute(
                        "UPDATE moderation SET active = 0 WHERE guild_id = ? AND user_id = ? AND action = 'WARN'",
                        (interaction.guild_id, membre.id)
                    )
                
                await database.commit()
            
            # Log (en arrière-plan, pas bloquant)
            try:
                await db.add_log(interaction.guild.id, membre.id, "WARN", f"Averti par {interaction.user.name} ({warn_count} warn(s)) - {raison}")
            except:
                pass
            
        except Exception as e:
            return await interaction.edit_original_response(content=f"❌ Erreur : {e}")
        
        # MP au membre
        try:
            dm_embed = discord.Embed(
                title="⚠️ Avertissement",
                description=f"Vous avez reçu un avertissement sur **{interaction.guild.name}**",
                color=discord.Color.yellow()
            )
            dm_embed.add_field(name="Raison", value=raison, inline=False)
            dm_embed.add_field(name="Modérateur", value=interaction.user.name, inline=True)
            dm_embed.add_field(name="Total", value=f"{warn_count} avertissement(s)", inline=True)
            
            if warn_count >= 3:
                dm_embed.add_field(
                    name="⚠️ Sanction",
                    value="Vous avez atteint 3 avertissements et êtes automatiquement **mute pour 24h**.",
                    inline=False
                )
            else:
                dm_embed.add_field(
                    name="ℹ️ Information",
                    value=f"À 3 avertissements, vous serez automatiquement mute 24h. ({warn_count}/3)",
                    inline=False
                )
            
            dm_embed.set_footer(text=f"Serveur: {interaction.guild.name}")
            await membre.send(embed=dm_embed)
        except:
            pass
        
        # Si 3 warns ou plus : mute automatique 24h
        if warn_count >= 3:
            try:
                until = datetime.now(timezone.utc) + timedelta(hours=24)
                await membre.timeout(until, reason="3 warns - mute auto 24h")
                
                embed = discord.Embed(
                    title="🔇 Membre averti et mute",
                    description=f"{membre.mention} a reçu son **3ème avertissement** et a été **mute automatiquement pour 24h**.",
                    color=discord.Color.orange()
                )
                embed.add_field(name="Raison du warn", value=raison, inline=False)
                embed.add_field(name="Modérateur", value=interaction.user.mention, inline=True)
                embed.add_field(name="Total de warns", value=f"{warn_count} (réinitialisés)", inline=True)
                embed.set_thumbnail(url=membre.display_avatar.url)
                embed.set_footer(text=f"ID: {membre.id}")
                
                await interaction.edit_original_response(content=None, embed=embed)
                
            except discord.Forbidden:
                embed = discord.Embed(
                    title="⚠️ Membre averti (mute échoué)",
                    description=f"{membre.mention} a reçu un avertissement ({warn_count}/3) mais je n'ai pas pu le mute.",
                    color=discord.Color.yellow()
                )
                embed.add_field(name="Raison", value=raison, inline=False)
                embed.add_field(name="Modérateur", value=interaction.user.mention, inline=True)
                embed.set_thumbnail(url=membre.display_avatar.url)
                
                await interaction.edit_original_response(content=None, embed=embed)
        else:
            # Warns normaux (1-2)
            embed = discord.Embed(
                title="⚠️ Membre averti",
                description=f"{membre.mention} a reçu un avertissement",
                color=discord.Color.yellow()
            )
            embed.add_field(name="Raison", value=raison, inline=False)
            embed.add_field(name="Modérateur", value=interaction.user.mention, inline=True)
            embed.add_field(name="Total", value=f"{warn_count} avertissement(s)", inline=True)
            embed.add_field(name="ℹ️ Info", value=f"À 3 warns = mute auto 24h ({warn_count}/3)", inline=False)
            embed.set_thumbnail(url=membre.display_avatar.url)
            embed.set_footer(text=f"ID: {membre.id}")
            
            await interaction.edit_original_response(content=None, embed=embed)

async def setup(bot):
    await bot.add_cog(Warn(bot))