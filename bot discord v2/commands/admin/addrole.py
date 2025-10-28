import discord
from discord import app_commands
from discord.ext import commands

# IDs des propriétaires avec tous les droits
OWNER_IDS = [443776215740841995, 558030302392352778]

class OwnerRoles(commands.Cog):
    """Commandes de gestion des rôles réservées aux owners"""
    
    def __init__(self, bot):
        self.bot = bot
        self.owner_ids = OWNER_IDS
    
    async def cog_load(self):
        """Appelé quand le cog est chargé"""
        print(f"✅ Commandes owner de rôles chargées pour les utilisateurs IDs: {', '.join(map(str, self.owner_ids))}")
    
    @app_commands.command(name="addrole", description="Ajouter un rôle à un membre (Owner uniquement)")
    @app_commands.describe(
        membre="Le membre à qui ajouter le rôle",
        role="Le rôle à ajouter"
    )
    @app_commands.default_permissions(administrator=True)
    async def addrole(self, interaction: discord.Interaction, membre: discord.Member, role: discord.Role):
        """Ajoute un rôle à un membre - Réservé au owner"""
        
        # Vérification stricte des owners
        if interaction.user.id not in OWNER_IDS:
            return await interaction.response.send_message(
                "❌ Cette commande est réservée aux propriétaires du bot !",
                ephemeral=True
            )
        
        # Vérifier que le bot a les permissions
        if not interaction.guild.me.guild_permissions.manage_roles:
            return await interaction.response.send_message(
                "❌ Le bot n'a pas la permission de gérer les rôles !",
                ephemeral=True
            )
        
        # Vérifier la hiérarchie des rôles
        if role >= interaction.guild.me.top_role:
            return await interaction.response.send_message(
                f"❌ Le rôle {role.mention} est plus haut ou égal au rôle le plus haut du bot !\n"
                f"Le rôle du bot doit être au-dessus de {role.mention} dans la hiérarchie.",
                ephemeral=True
            )
        
        # Vérifier si le membre a déjà le rôle
        if role in membre.roles:
            return await interaction.response.send_message(
                f"⚠️ {membre.mention} possède déjà le rôle {role.mention} !",
                ephemeral=True
            )
        
        # Ajouter le rôle
        try:
            await membre.add_roles(role, reason=f"Ajouté par le owner {interaction.user}")
            
            embed = discord.Embed(
                title="✅ Rôle ajouté avec succès",
                color=discord.Color.green()
            )
            embed.add_field(name="👤 Membre", value=membre.mention, inline=True)
            embed.add_field(name="🎭 Rôle", value=role.mention, inline=True)
            embed.add_field(name="👑 Par", value=interaction.user.mention, inline=True)
            
            # Informations sur le rôle
            role_info = []
            if role.permissions.administrator:
                role_info.append("⚠️ **ADMINISTRATEUR**")
            if role.permissions.manage_guild:
                role_info.append("⚙️ Gérer le serveur")
            if role.permissions.manage_roles:
                role_info.append("🎭 Gérer les rôles")
            if role.permissions.manage_channels:
                role_info.append("📁 Gérer les salons")
            if role.permissions.kick_members:
                role_info.append("👢 Expulser des membres")
            if role.permissions.ban_members:
                role_info.append("🔨 Bannir des membres")
            
            if role_info:
                embed.add_field(
                    name="🔑 Permissions importantes",
                    value="\n".join(role_info),
                    inline=False
                )
            
            embed.set_footer(text=f"ID Membre: {membre.id} • ID Rôle: {role.id}")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
            # Log dans la console
            print(f"👑 Owner {interaction.user} a ajouté le rôle {role.name} à {membre}")
        
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Je n'ai pas la permission d'ajouter ce rôle !",
                ephemeral=True
            )
        except discord.HTTPException as e:
            await interaction.response.send_message(
                f"❌ Erreur lors de l'ajout du rôle : {e}",
                ephemeral=True
            )
    
    @app_commands.command(name="removerole", description="Retirer un rôle à un membre (Owner uniquement)")
    @app_commands.describe(
        membre="Le membre à qui retirer le rôle",
        role="Le rôle à retirer"
    )
    @app_commands.default_permissions(administrator=True)
    async def removerole(self, interaction: discord.Interaction, membre: discord.Member, role: discord.Role):
        """Retire un rôle à un membre - Réservé au owner"""
        
        # Vérification stricte des owners
        if interaction.user.id not in OWNER_IDS:
            return await interaction.response.send_message(
                "❌ Cette commande est réservée aux propriétaires du bot !",
                ephemeral=True
            )
        
        # Vérifier que le bot a les permissions
        if not interaction.guild.me.guild_permissions.manage_roles:
            return await interaction.response.send_message(
                "❌ Le bot n'a pas la permission de gérer les rôles !",
                ephemeral=True
            )
        
        # Vérifier la hiérarchie des rôles
        if role >= interaction.guild.me.top_role:
            return await interaction.response.send_message(
                f"❌ Le rôle {role.mention} est plus haut ou égal au rôle le plus haut du bot !",
                ephemeral=True
            )
        
        # Vérifier si le membre a le rôle
        if role not in membre.roles:
            return await interaction.response.send_message(
                f"⚠️ {membre.mention} ne possède pas le rôle {role.mention} !",
                ephemeral=True
            )
        
        # Retirer le rôle
        try:
            await membre.remove_roles(role, reason=f"Retiré par le owner {interaction.user}")
            
            embed = discord.Embed(
                title="✅ Rôle retiré avec succès",
                color=discord.Color.orange()
            )
            embed.add_field(name="👤 Membre", value=membre.mention, inline=True)
            embed.add_field(name="🎭 Rôle", value=role.mention, inline=True)
            embed.add_field(name="👑 Par", value=interaction.user.mention, inline=True)
            
            embed.set_footer(text=f"ID Membre: {membre.id} • ID Rôle: {role.id}")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
            # Log dans la console
            print(f"👑 Owner {interaction.user} a retiré le rôle {role.name} à {membre}")
        
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Je n'ai pas la permission de retirer ce rôle !",
                ephemeral=True
            )
        except discord.HTTPException as e:
            await interaction.response.send_message(
                f"❌ Erreur lors du retrait du rôle : {e}",
                ephemeral=True
            )

async def setup(bot):
    """Setup du cog"""
    await bot.add_cog(OwnerRoles(bot))
    print("✅ Commandes owner de rôles chargées")