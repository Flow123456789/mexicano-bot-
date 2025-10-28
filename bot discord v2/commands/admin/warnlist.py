import discord
from discord.ext import commands
from discord import app_commands
from database import db

__restricted__ = True

class Warnlist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="warnlist", description="Affiche la liste des avertissements actifs")
    @app_commands.default_permissions(administrator=True)
    async def warnlist(self, interaction: discord.Interaction):
        # Vérification
        if not interaction.user.guild_permissions.moderate_members:
            return await interaction.response.send_message(
                "❌ Vous n'avez pas la permission de modérer des membres.",
                ephemeral=True
            )
        
        await interaction.response.defer(ephemeral=True)
        
        # Récupérer tous les warns actifs groupés par utilisateur
        try:
            import aiosqlite
            async with aiosqlite.connect(db.db_path) as database:
                database.row_factory = aiosqlite.Row
                async with database.execute(
                    """
                    SELECT user_id, COUNT(*) as warn_count, GROUP_CONCAT(reason, ' | ') as reasons
                    FROM moderation 
                    WHERE guild_id = ? AND action = 'WARN' AND active = 1
                    GROUP BY user_id
                    ORDER BY warn_count DESC
                    """,
                    (interaction.guild_id,)
                ) as cursor:
                    warns = await cursor.fetchall()
        except Exception as e:
            return await interaction.followup.send(
                f"❌ Erreur lors de la récupération des warns : {e}",
                ephemeral=True
            )
        
        if not warns:
            return await interaction.followup.send(
                "✅ Aucun avertissement actif.",
                ephemeral=True
            )
        
        found = False
        
        for warn_record in warns:
            user_id = warn_record['user_id']
            warn_count = warn_record['warn_count']
            reasons = warn_record['reasons']
            
            # Récupérer l'utilisateur
            try:
                member = await interaction.guild.fetch_member(user_id)
                display_name = member.name
                avatar_url = member.display_avatar.url
            except:
                display_name = f"Utilisateur inconnu ({user_id})"
                avatar_url = None
            
            # Créer l'embed
            embed = discord.Embed(
                title=f"⚠️ {display_name}",
                description=f"**{warn_count} avertissement(s) actif(s)**",
                color=discord.Color.yellow() if warn_count < 3 else discord.Color.red()
            )
            
            # Afficher les raisons (limitées)
            reasons_list = reasons.split(' | ')[:3]  # Max 3 raisons affichées
            reasons_display = '\n'.join([f"• {r}" for r in reasons_list])
            if len(reasons.split(' | ')) > 3:
                reasons_display += f"\n... et {len(reasons.split(' | ')) - 3} autre(s)"
            
            embed.add_field(name="📜 Raisons", value=reasons_display, inline=False)
            
            if warn_count >= 3:
                embed.add_field(
                    name="🚨 Attention",
                    value="Cet utilisateur a atteint le seuil de mute automatique !",
                    inline=False
                )
            else:
                embed.add_field(
                    name="ℹ️ Info",
                    value=f"À 3 warns = mute auto 24h ({warn_count}/3)",
                    inline=False
                )
            
            if avatar_url:
                embed.set_thumbnail(url=avatar_url)
            
            embed.set_footer(text=f"ID: {user_id}")
            
            # Bouton pour retirer tous les warns
            class RemoveWarnsButton(discord.ui.Button):
                def __init__(self, user_id_btn, display_name_btn, warn_count_btn):
                    super().__init__(
                        label=f"Retirer les {warn_count_btn} warn(s)",
                        style=discord.ButtonStyle.red,
                        emoji="🗑️"
                    )
                    self.user_id_btn = user_id_btn
                    self.display_name_btn = display_name_btn
                    self.warn_count_btn = warn_count_btn
                
                async def callback(self, button_interaction: discord.Interaction):
                    if not button_interaction.user.guild_permissions.moderate_members:
                        return await button_interaction.response.send_message(
                            "❌ Permission refusée.",
                            ephemeral=True
                        )
                    
                    try:
                        # Désactiver tous les warns de cet utilisateur
                        async with aiosqlite.connect(db.db_path) as database:
                            await database.execute(
                                "UPDATE moderation SET active = 0 WHERE guild_id = ? AND user_id = ? AND action = 'WARN'",
                                (button_interaction.guild_id, self.user_id_btn)
                            )
                            await database.commit()
                        
                        # Log
                        await db.add_log(
                            guild_id=button_interaction.guild_id,
                            user_id=self.user_id_btn,
                            action="UNWARN",
                            details=f"Tous les warns retirés par {button_interaction.user.name}"
                        )
                        
                        # Désactiver le bouton
                        self.disabled = True
                        self.label = "Warns retirés ✓"
                        self.style = discord.ButtonStyle.gray
                        
                        await button_interaction.response.edit_message(view=self.view)
                        await button_interaction.followup.send(
                            f"✅ **{self.warn_count_btn} avertissement(s)** de **{self.display_name_btn}** retiré(s) avec succès.",
                            ephemeral=True
                        )
                        
                    except Exception as e:
                        await button_interaction.response.send_message(
                            f"❌ Erreur : {e}",
                            ephemeral=True
                        )
            
            view = discord.ui.View(timeout=None)
            view.add_item(RemoveWarnsButton(user_id, display_name, warn_count))
            
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            found = True
        
        if found:
            await interaction.followup.send(
                "📋 **Liste des avertissements affichée ci-dessus.**",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(Warnlist(bot))