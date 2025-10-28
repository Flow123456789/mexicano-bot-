import discord
from discord.ext import commands
from discord import app_commands
from typing import Optional

class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
        # Catégories avec leurs emojis
        self.categories = {
            "admin": {"emoji": "🔒", "name": "Administration", "description": "Commandes de modération"},
            "utility": {"emoji": "🛠️", "name": "Utilitaires", "description": "Outils pratiques"},
            "fun": {"emoji": "🎉", "name": "Fun", "description": "Commandes divertissantes"},
            "economy": {"emoji": "💰", "name": "Économie", "description": "Système d'économie"},
            "info": {"emoji": "ℹ️", "name": "Informations", "description": "Informations diverses"}
        }

    @app_commands.command(name="help", description="Affiche les commandes disponibles")
    @app_commands.describe(commande="Nom d'une commande pour voir les détails")
    async def help(self, interaction: discord.Interaction, commande: Optional[str] = None):
        user = interaction.user
        is_admin = user.guild_permissions.administrator

        # Si une commande spécifique est demandée
        if commande:
            await self.show_command_details(interaction, commande, is_admin)
        else:
            await self.show_main_help(interaction, is_admin)

    async def show_command_details(self, interaction: discord.Interaction, cmd_name: str, is_admin: bool):
        """Affiche les détails d'une commande spécifique"""
        cmd_name = cmd_name.lower().strip()
        
        # Chercher la commande
        found_cmd = None
        for cmd in self.bot.tree.get_commands():
            if cmd.name == cmd_name:
                found_cmd = cmd
                break
        
        if not found_cmd:
            return await interaction.response.send_message(
                f"❌ La commande `/{cmd_name}` n'existe pas.",
                ephemeral=True
            )
        
        # Vérifier si l'utilisateur a accès
        if found_cmd.default_permissions and not is_admin:
            return await interaction.response.send_message(
                f"❌ Vous n'avez pas accès à la commande `/{cmd_name}`.",
                ephemeral=True
            )
        
        # Créer l'embed détaillé
        embed = discord.Embed(
            title=f"📖 /{found_cmd.name}",
            description=found_cmd.description or "Aucune description disponible",
            color=discord.Color.blue()
        )
        
        # Ajouter les paramètres si disponibles
        if hasattr(found_cmd, '_params') and found_cmd._params:
            params_list = []
            for param_name, param in found_cmd._params.items():
                if param_name in ['self', 'interaction']:
                    continue
                
                required = "Obligatoire" if param.required else "Optionnel"
                param_desc = param.description if hasattr(param, 'description') else "Aucune description"
                params_list.append(f"• `{param_name}` - {required}\n  {param_desc}")
            
            if params_list:
                embed.add_field(
                    name="📝 Paramètres",
                    value="\n\n".join(params_list),
                    inline=False
                )
        
        # Permissions requises
        if found_cmd.default_permissions:
            embed.add_field(
                name="🔒 Permissions",
                value="Administrateur uniquement",
                inline=False
            )
        
        embed.set_footer(text="Utilisez /help pour voir toutes les commandes")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def show_main_help(self, interaction: discord.Interaction, is_admin: bool):
        """Affiche le menu principal avec toutes les commandes accessibles"""
        
        # Récupérer toutes les commandes et les organiser par catégorie
        commands_by_category = {}
        
        for cmd in self.bot.tree.get_commands():
            # Vérifier les permissions
            if cmd.default_permissions and not is_admin:
                continue
            
            # Déterminer la catégorie depuis le module
            category = "info"
            if hasattr(cmd, 'callback') and hasattr(cmd.callback, '__module__'):
                module_parts = cmd.callback.__module__.split('.')
                if len(module_parts) >= 2:
                    category = module_parts[1]  # commands.admin.ban -> admin
            
            if category not in commands_by_category:
                commands_by_category[category] = []
            
            commands_by_category[category].append(cmd)
        
        if not commands_by_category:
            return await interaction.response.send_message(
                "❌ Aucune commande disponible.",
                ephemeral=True
            )
        
        # Créer l'embed principal
        embed = discord.Embed(
            title="📚 Menu d'Aide",
            description=(
                f"Voici toutes les commandes disponibles pour vous.\n"
                f"Utilisez `/help <commande>` pour plus de détails.\n\n"
                f"**Total : {sum(len(cmds) for cmds in commands_by_category.values())} commande(s)**"
            ),
            color=discord.Color.blue()
        )
        
        # Ajouter chaque catégorie
        for cat_key, cmds in sorted(commands_by_category.items()):
            cat_info = self.categories.get(cat_key, {
                "emoji": "📌",
                "name": cat_key.capitalize(),
                "description": "Commandes diverses"
            })
            
            # Trier les commandes par nom
            cmds_sorted = sorted(cmds, key=lambda c: c.name)
            
            # Créer la liste des commandes
            cmd_list = []
            for cmd in cmds_sorted:
                cmd_list.append(f"`/{cmd.name}` - {cmd.description or 'Aucune description'}")
            
            # Limiter à 10 commandes par catégorie pour éviter les embeds trop longs
            if len(cmd_list) > 10:
                display_list = cmd_list[:10]
                display_list.append(f"... et {len(cmd_list) - 10} autre(s)")
                cmd_text = "\n".join(display_list)
            else:
                cmd_text = "\n".join(cmd_list)
            
            embed.add_field(
                name=f"{cat_info['emoji']} {cat_info['name']} ({len(cmds)})",
                value=cmd_text,
                inline=False
            )
        
        # Footer
        embed.set_footer(
            text=f"Demandé par {interaction.user.display_name}",
            icon_url=interaction.user.display_avatar.url
        )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(Help(bot))