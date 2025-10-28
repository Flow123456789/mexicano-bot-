import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional

__restricted__ = True

class ClearCommand(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @app_commands.command(name="clear", description="Supprime des messages")
    @app_commands.describe(
        nombre="Nombre de messages à supprimer (1-100)",
        utilisateur="Supprimer uniquement les messages de cet utilisateur"
    )
    async def clear(
        self,
        interaction: discord.Interaction,
        nombre: int,
        utilisateur: Optional[discord.Member] = None
    ):
        # Vérification des permissions
        if not interaction.user.guild_permissions.manage_messages:
            await interaction.response.send_message(
                "❌ Vous devez avoir la permission de gérer les messages.",
                ephemeral=True
            )
            return
        
        # Vérifier le nombre
        if nombre < 1 or nombre > 100:
            await interaction.response.send_message(
                "❌ Le nombre doit être entre 1 et 100.",
                ephemeral=True
            )
            return
        
        # Répondre immédiatement
        await interaction.response.send_message(
            "🔄 Suppression en cours...",
            ephemeral=True
        )
        
        try:
            # Si un utilisateur spécifique est ciblé
            if utilisateur:
                def check_user(message):
                    return message.author == utilisateur
                
                deleted = await interaction.channel.purge(limit=nombre, check=check_user)
                
                await interaction.edit_original_response(
                    content=f"✅ {len(deleted)} message(s) de {utilisateur.mention} supprimé(s)."
                )
            else:
                # Supprimer tous les messages
                deleted = await interaction.channel.purge(limit=nombre)
                
                await interaction.edit_original_response(
                    content=f"✅ {len(deleted)} message(s) supprimé(s)."
                )
            
            # Log dans la base de données
            try:
                from database import db
                details = f"{len(deleted)} messages supprimés dans #{interaction.channel.name}"
                if utilisateur:
                    details += f" (utilisateur: {utilisateur.name})"
                
                await db.add_log(
                    guild_id=interaction.guild_id,
                    user_id=interaction.user.id,
                    action="CLEAR",
                    details=details
                )
            except:
                pass
                
        except discord.Forbidden:
            await interaction.edit_original_response(
                content="❌ Je n'ai pas les permissions nécessaires pour supprimer des messages."
            )
        except Exception as e:
            await interaction.edit_original_response(
                content=f"❌ Erreur : {str(e)}"
            )

async def setup(bot):
    await bot.add_cog(ClearCommand(bot))