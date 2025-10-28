import discord
from discord.ext import commands
from discord import app_commands

__restricted__ = True  # Commande réservée aux administrateurs

class Say(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="say", description="Fait parler le bot avec le texte donné")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(texte="Le message à envoyer dans le salon")
    async def say(self, interaction: discord.Interaction, texte: str):
        await interaction.channel.send(texte)
        await interaction.response.send_message("✅ Message envoyé.", ephemeral=True)

async def setup(bot):
    await bot.add_cog(Say(bot))
