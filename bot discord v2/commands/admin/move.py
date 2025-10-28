import discord
from discord import app_commands
from discord.ext import commands
import asyncio

class MoveVoice(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @app_commands.command(name="move", description="Déplace tous les membres d'un salon vocal vers un autre")
    @app_commands.describe(
        source="Salon vocal source (d'où déplacer les membres)",
        destination="Salon vocal de destination (où déplacer les membres)"
    )
    @app_commands.default_permissions(move_members=True)
    async def move(
        self, 
        interaction: discord.Interaction, 
        source: discord.VoiceChannel, 
        destination: discord.VoiceChannel
    ):
        """Déplace tous les membres d'un salon vocal vers un autre"""
        
        # Vérifier les permissions
        if not interaction.user.guild_permissions.move_members:
            return await interaction.response.send_message(
                "❌ Vous devez avoir la permission **Déplacer des membres** pour utiliser cette commande !",
                ephemeral=True
            )
        
        # Vérifier que le bot a les permissions
        if not interaction.guild.me.guild_permissions.move_members:
            return await interaction.response.send_message(
                "❌ Le bot n'a pas la permission de déplacer des membres !",
                ephemeral=True
            )
        
        # Vérifier qu'il y a des membres dans le salon source
        if len(source.members) == 0:
            return await interaction.response.send_message(
                f"❌ Aucun membre dans {source.mention} !",
                ephemeral=True
            )
        
        # Vérifier que source et destination sont différents
        if source.id == destination.id:
            return await interaction.response.send_message(
                "❌ Le salon source et destination doivent être différents !",
                ephemeral=True
            )
        
        # Récupérer les membres
        members_to_move = list(source.members)
        total_members = len(members_to_move)
        
        # Répondre immédiatement
        await interaction.response.send_message(
            f"🔄 Déplacement de **{total_members} membre(s)** de {source.mention} vers {destination.mention}...",
            ephemeral=True
        )
        
        # Déplacer les membres
        moved = 0
        failed = 0
        errors = []
        
        for member in members_to_move:
            try:
                await member.move_to(destination, reason=f"Move par {interaction.user}")
                moved += 1
                # Petit délai pour éviter les rate limits
                await asyncio.sleep(0.2)
            except discord.Forbidden:
                failed += 1
                errors.append(f"{member.mention} - Permission refusée")
            except discord.HTTPException as e:
                failed += 1
                errors.append(f"{member.mention} - Erreur: {e}")
            except Exception as e:
                failed += 1
                errors.append(f"{member.mention} - Erreur inconnue: {e}")
        
        # Créer l'embed de résultat
        embed = discord.Embed(
            title="✅ Déplacement terminé",
            color=discord.Color.green() if failed == 0 else discord.Color.orange()
        )
        
        embed.add_field(
            name="📊 Statistiques",
            value=(
                f"• **Déplacés :** {moved}/{total_members}\n"
                f"• **Échecs :** {failed}/{total_members}"
            ),
            inline=False
        )
        
        embed.add_field(
            name="📍 Salons",
            value=f"**De :** {source.mention}\n**Vers :** {destination.mention}",
            inline=False
        )
        
        if errors and len(errors) <= 10:
            embed.add_field(
                name="⚠️ Erreurs",
                value="\n".join(errors[:10]),
                inline=False
            )
        elif errors:
            embed.add_field(
                name="⚠️ Erreurs",
                value=f"{len(errors)} erreur(s) - Trop d'erreurs pour tout afficher",
                inline=False
            )
        
        embed.set_footer(text=f"Exécuté par {interaction.user}")
        
        await interaction.edit_original_response(content=None, embed=embed)

async def setup(bot):
    await bot.add_cog(MoveVoice(bot))