import discord
from discord.ext import commands
from discord import app_commands

__restricted__ = True  # Commande réservée aux administrateurs

class DM(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="dm", description="Envoie un message privé à un membre")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(membre="Le membre à qui envoyer le message", message="Le contenu du message")
    async def dm(self, interaction: discord.Interaction, membre: discord.Member, message: str):
        try:
            await membre.send(message)
            await interaction.response.send_message("✅ Message envoyé en privé.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("❌ Impossible d’envoyer un DM à ce membre.", ephemeral=True)

async def setup(bot):
    await bot.add_cog(DM(bot))
