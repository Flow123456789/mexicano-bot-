import discord
from discord import app_commands
from discord.ext import commands
import asyncio
from datetime import datetime

class NukeConfirmView(discord.ui.View):
    def __init__(self, user_id: int, guild, channels_count: int, roles_count: int):
        super().__init__(timeout=60)
        self.user_id = user_id
        self.guild = guild
        self.channels_count = channels_count
        self.roles_count = roles_count
        self.confirmed = False
    
    @discord.ui.button(label="✅ OUI, DÉTRUIRE", style=discord.ButtonStyle.danger, custom_id="nuke_yes")
    async def confirm_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Vérifier que c'est le bon utilisateur
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message(
                "❌ Seul l'utilisateur qui a lancé /nuke peut confirmer !",
                ephemeral=True
            )
        
        self.confirmed = True
        self.stop()
        
        # Désactiver les boutons
        for item in self.children:
            item.disabled = True
        
        await interaction.response.edit_message(
            content="☢️ **DESTRUCTION EN COURS...**\nCette opération peut prendre plusieurs minutes.",
            view=self,
            embed=None
        )
        
        # Lancer la destruction
        await self.execute_nuke(interaction)
    
    @discord.ui.button(label="❌ NON, ANNULER", style=discord.ButtonStyle.secondary, custom_id="nuke_no")
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Vérifier que c'est le bon utilisateur
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message(
                "❌ Seul l'utilisateur qui a lancé /nuke peut annuler !",
                ephemeral=True
            )
        
        self.stop()
        
        embed = discord.Embed(
            title="✅ Nuke annulé",
            description="La commande de destruction a été annulée avec succès.",
            color=discord.Color.green()
        )
        
        await interaction.response.edit_message(embed=embed, view=None)
    
    async def execute_nuke(self, interaction: discord.Interaction):
        """Exécute la destruction du serveur"""
        destroyed_channels = 0
        destroyed_categories = 0
        destroyed_roles = 0
        errors = []
        
        try:
            # 1. DÉTRUIRE LES CATÉGORIES ET LEURS SALONS
            categories = [c for c in self.guild.channels if isinstance(c, discord.CategoryChannel)]
            for category in categories:
                try:
                    # Supprimer les salons enfants
                    children = list(category.channels)
                    for child in children:
                        try:
                            await child.delete(reason=f"Nuke exécuté par {interaction.user}")
                            destroyed_channels += 1
                            await asyncio.sleep(0.3)
                        except:
                            pass
                    
                    # Supprimer la catégorie
                    await category.delete(reason=f"Nuke exécuté par {interaction.user}")
                    destroyed_categories += 1
                    await asyncio.sleep(0.3)
                except Exception as e:
                    errors.append(f"Erreur catégorie {category.name}: {e}")
            
            # 2. DÉTRUIRE LES SALONS RESTANTS
            remaining_channels = [c for c in self.guild.channels if not isinstance(c, discord.CategoryChannel)]
            for channel in remaining_channels:
                try:
                    await channel.delete(reason=f"Nuke exécuté par {interaction.user}")
                    destroyed_channels += 1
                    await asyncio.sleep(0.3)
                except Exception as e:
                    errors.append(f"Erreur salon {channel.name}: {e}")
            
            # 3. DÉTRUIRE LES RÔLES
            for role in list(self.guild.roles):
                if role.is_default() or role.managed or role >= self.guild.me.top_role:
                    continue
                
                try:
                    await role.delete(reason=f"Nuke exécuté par {interaction.user}")
                    destroyed_roles += 1
                    await asyncio.sleep(0.3)
                except Exception as e:
                    errors.append(f"Erreur rôle {role.name}: {e}")
            
            # 4. CRÉER LE RAPPORT
            try:
                report_channel = await self.guild.create_text_channel(
                    name="nuke-rapport",
                    reason=f"Rapport de nuke par {interaction.user}"
                )
                
                embed = discord.Embed(
                    title="☢️ RAPPORT DE DESTRUCTION",
                    description="Le serveur a été nuke avec succès.",
                    color=discord.Color.dark_red()
                )
                embed.add_field(
                    name="📊 Statistiques",
                    value=(
                        f"• **Catégories détruites :** {destroyed_categories}\n"
                        f"• **Salons détruits :** {destroyed_channels}/{self.channels_count}\n"
                        f"• **Rôles détruits :** {destroyed_roles}/{self.roles_count}\n"
                        f"• **Erreurs :** {len(errors)}"
                    ),
                    inline=False
                )
                embed.add_field(
                    name="👤 Exécuté par",
                    value=f"{interaction.user.mention} (`{interaction.user.id}`)",
                    inline=False
                )
                embed.add_field(
                    name="⏰ Date",
                    value=f"<t:{int(datetime.now().timestamp())}:F>",
                    inline=False
                )
                
                if errors:
                    error_text = "\n".join(errors[:10])
                    if len(errors) > 10:
                        error_text += f"\n... et {len(errors) - 10} autre(s)"
                    embed.add_field(
                        name="⚠️ Erreurs",
                        value=f"```{error_text[:1000]}```",
                        inline=False
                    )
                
                await report_channel.send(embed=embed)
                
                # Envoyer en DM
                try:
                    await interaction.user.send(embed=embed)
                except:
                    pass
                
            except Exception as e:
                print(f"Erreur création rapport : {e}")
        
        except Exception as e:
            print(f"Erreur critique nuke: {e}")
    
    async def on_timeout(self):
        """Appelé quand le timeout est atteint"""
        # Désactiver les boutons
        for item in self.children:
            item.disabled = True

class Nuke(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @app_commands.command(name="nuke", description="⚠️ DÉTRUIT TOUS LES SALONS ET RÔLES DU SERVEUR")
    @app_commands.default_permissions(administrator=True)
    async def nuke(self, interaction: discord.Interaction):
        """Commande ultra-dangereuse qui détruit le serveur"""
        
        # Vérification des permissions
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                "❌ Seuls les administrateurs peuvent utiliser cette commande !",
                ephemeral=True
            )
        
        # Vérifier les permissions du bot
        bot_member = interaction.guild.me
        if not bot_member.guild_permissions.manage_channels or not bot_member.guild_permissions.manage_roles:
            return await interaction.response.send_message(
                "❌ Le bot n'a pas les permissions nécessaires !",
                ephemeral=True
            )
        
        # Compter les éléments
        channels_count = len(interaction.guild.channels)
        roles_count = len([r for r in interaction.guild.roles if not r.is_default() and not r.managed])
        
        # Créer l'embed d'avertissement
        embed = discord.Embed(
            title="☢️ ⚠️ COMMANDE NUKE ⚠️ ☢️",
            description=(
                "**ATTENTION : CETTE ACTION EST IRRÉVERSIBLE !**\n\n"
                "Cette commande va **DÉTRUIRE** :\n"
                f"• **{channels_count} salons** (texte, vocal, catégories)\n"
                f"• **{roles_count} rôles** (sauf @everyone et rôles de bots)\n\n"
                "⚠️ **AUCUN MEMBRE NE SERA BANNI**\n"
                "⚠️ **LE SERVEUR SERA VIDE**\n"
                "⚠️ **IMPOSSIBLE D'ANNULER**\n\n"
                "**Cliquez sur un bouton ci-dessous :**"
            ),
            color=discord.Color.red()
        )
        embed.set_footer(text="⏰ Vous avez 60 secondes pour confirmer")
        
        # Créer la vue avec boutons
        view = NukeConfirmView(
            interaction.user.id,
            interaction.guild,
            channels_count,
            roles_count
        )
        
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

async def setup(bot):
    await bot.add_cog(Nuke(bot))