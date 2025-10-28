import discord
from discord import app_commands
from discord.ext import commands
import inspect
import os

class CommandInfo(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @app_commands.command(name="commandinfo", description="Affiche d'où vient une commande")
    @app_commands.describe(nom_commande="Nom de la commande à rechercher")
    @app_commands.default_permissions(administrator=True)
    async def commandinfo(self, interaction: discord.Interaction, nom_commande: str):
        """Affiche les informations sur une commande et son fichier source"""
        
        # Chercher la commande dans l'arbre de commandes
        command = None
        for cmd in self.bot.tree.walk_commands():
            if cmd.name == nom_commande:
                command = cmd
                break
        
        if not command:
            return await interaction.response.send_message(
                f"❌ Commande `/{nom_commande}` introuvable.",
                ephemeral=True
            )
        
        # Récupérer les informations
        try:
            # Récupérer le callback de la commande
            callback = command.callback
            
            # Récupérer le fichier source
            source_file = inspect.getfile(callback)
            source_file_name = os.path.basename(source_file)
            source_file_path = os.path.relpath(source_file)
            
            # Récupérer le numéro de ligne
            source_lines = inspect.getsourcelines(callback)
            line_number = source_lines[1]
            
            # Récupérer le cog
            cog_name = command.binding.__class__.__name__ if command.binding else "Aucun"
            
            # Récupérer la description
            description = command.description or "Aucune description"
            
            # Créer l'embed
            embed = discord.Embed(
                title=f"📋 Informations sur /{command.name}",
                description=description,
                color=discord.Color.blue()
            )
            
            embed.add_field(
                name="📁 Fichier source",
                value=f"`{source_file_name}`",
                inline=True
            )
            
            embed.add_field(
                name="📂 Chemin complet",
                value=f"`{source_file_path}`",
                inline=False
            )
            
            embed.add_field(
                name="📍 Ligne",
                value=f"Ligne **{line_number}**",
                inline=True
            )
            
            embed.add_field(
                name="🔧 Cog",
                value=f"`{cog_name}`",
                inline=True
            )
            
            # Paramètres de la commande
            if command.parameters:
                params_text = []
                for param in command.parameters:
                    required = "❌" if param.required else "✅"
                    params_text.append(f"{required} `{param.name}` - {param.description}")
                
                embed.add_field(
                    name="⚙️ Paramètres (❌ = obligatoire, ✅ = optionnel)",
                    value="\n".join(params_text) if params_text else "Aucun",
                    inline=False
                )
            
            # Permissions requises
            if command.default_permissions:
                perms = []
                if command.default_permissions.administrator:
                    perms.append("👑 Administrateur")
                if command.default_permissions.manage_guild:
                    perms.append("⚙️ Gérer le serveur")
                if command.default_permissions.manage_roles:
                    perms.append("🎭 Gérer les rôles")
                if command.default_permissions.manage_channels:
                    perms.append("📁 Gérer les salons")
                
                if perms:
                    embed.add_field(
                        name="🔒 Permissions requises",
                        value="\n".join(perms),
                        inline=False
                    )
            
            # Groupe de commandes
            if hasattr(command, 'parent') and command.parent:
                embed.add_field(
                    name="📦 Groupe",
                    value=f"`/{command.parent.name}`",
                    inline=True
                )
            
            embed.set_footer(text=f"Type: {type(command).__name__}")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
        
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur lors de la récupération des informations :\n```{e}```",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(CommandInfo(bot))