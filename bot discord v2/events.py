"""Gestionnaire d'événements du bot Discord"""
import discord
from discord.ext import commands
import logging

logger = logging.getLogger('Events')

class EventsHandler(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        """Quand le bot rejoint un serveur"""
        logger.info(f"✅ Bot ajouté au serveur: {guild.name} (ID: {guild.id})")
    
    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild):
        """Quand le bot est retiré d'un serveur"""
        logger.info(f"❌ Bot retiré du serveur: {guild.name} (ID: {guild.id})")

async def setup(bot):
    await bot.add_cog(EventsHandler(bot))
