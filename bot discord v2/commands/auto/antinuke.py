import discord
from discord.ext import commands
from discord import app_commands
import asyncio
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Dict, List, Optional
import json

__restricted__ = True

class AntiNuke(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
        # Tracking des actions suspectes (par utilisateur)
        self.ban_tracking: Dict[int, List[datetime]] = defaultdict(list)  # guild_id -> [(timestamp, user_id)]
        self.kick_tracking: Dict[int, List[datetime]] = defaultdict(list)
        self.channel_delete_tracking: Dict[int, List[datetime]] = defaultdict(list)
        
        # Seuils de détection
        self.BAN_LIMIT = 2  # 2 bans
        self.KICK_LIMIT = 2  # 2 kicks
        self.CHANNEL_DELETE_LIMIT = 2  # 2 suppressions de channel
        self.TIME_WINDOW = 10  # en 10 secondes
        
        # Sauvegarde temporaire pour restauration
        self.deleted_channels: Dict[int, List[dict]] = defaultdict(list)  # guild_id -> [channel_data]
        self.banned_users: Dict[int, List[int]] = defaultdict(list)  # guild_id -> [user_ids]
        self.kicked_users: Dict[int, List[int]] = defaultdict(list)  # guild_id -> [user_ids]
        
        # Liste des utilisateurs protégés (ne seront jamais bannis)
        self.protected_users: Dict[int, List[int]] = defaultdict(list)  # guild_id -> [user_ids]
        
        # Statut de l'anti-nuke par serveur
        self.enabled_guilds: Dict[int, bool] = {}  # guild_id -> enabled
    
    # ============ CONFIGURATION ============
    
    antinuke_group = app_commands.Group(
        name="antinuke",
        description="Configuration de l'anti-nuke",
        default_permissions=discord.Permissions(administrator=True)
    )
    
    @antinuke_group.command(name="enable", description="Active l'anti-nuke sur ce serveur")
    async def antinuke_enable(self, interaction: discord.Interaction):
        self.enabled_guilds[interaction.guild.id] = True
        
        embed = discord.Embed(
            title="🛡️ Anti-Nuke activé",
            description=(
                "Le système anti-nuke est maintenant **actif** sur ce serveur.\n\n"
                "**Protection contre :**\n"
                f"• ⛔ **Spam de bans** : {self.BAN_LIMIT} bans en {self.TIME_WINDOW}s\n"
                f"• 👢 **Spam de kicks** : {self.KICK_LIMIT} kicks en {self.TIME_WINDOW}s\n"
                f"• 🗑️ **Spam de suppressions** : {self.CHANNEL_DELETE_LIMIT} channels en {self.TIME_WINDOW}s\n\n"
                "**Actions automatiques :**\n"
                "✅ Ban du nuker\n"
                "✅ Débannir tous les utilisateurs\n"
                "✅ Inviter les utilisateurs bannis en DM\n"
                "✅ Restaurer les channels supprimés"
            ),
            color=discord.Color.green()
        )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @antinuke_group.command(name="disable", description="Désactive l'anti-nuke sur ce serveur")
    async def antinuke_disable(self, interaction: discord.Interaction):
        self.enabled_guilds[interaction.guild.id] = False
        
        embed = discord.Embed(
            title="🛡️ Anti-Nuke désactivé",
            description="Le système anti-nuke est maintenant **inactif** sur ce serveur.",
            color=discord.Color.red()
        )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @antinuke_group.command(name="status", description="Affiche l'état de l'anti-nuke")
    async def antinuke_status(self, interaction: discord.Interaction):
        enabled = self.enabled_guilds.get(interaction.guild.id, False)
        
        embed = discord.Embed(
            title="🛡️ Statut de l'Anti-Nuke",
            description=f"**État :** {'✅ Actif' if enabled else '❌ Inactif'}",
            color=discord.Color.green() if enabled else discord.Color.red()
        )
        
        if enabled:
            embed.add_field(
                name="⚙️ Configuration",
                value=(
                    f"• **Limite bans :** {self.BAN_LIMIT} en {self.TIME_WINDOW}s\n"
                    f"• **Limite kicks :** {self.KICK_LIMIT} en {self.TIME_WINDOW}s\n"
                    f"• **Limite suppressions :** {self.CHANNEL_DELETE_LIMIT} en {self.TIME_WINDOW}s"
                ),
                inline=False
            )
            
            protected_count = len(self.protected_users.get(interaction.guild.id, []))
            embed.add_field(
                name="🛡️ Utilisateurs protégés",
                value=f"{protected_count} utilisateur(s)",
                inline=False
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @antinuke_group.command(name="whitelist", description="Ajoute un utilisateur à la liste blanche (ne sera jamais banni)")
    @app_commands.describe(user="L'utilisateur à protéger")
    async def antinuke_whitelist(self, interaction: discord.Interaction, user: discord.Member):
        if user.id not in self.protected_users[interaction.guild.id]:
            self.protected_users[interaction.guild.id].append(user.id)
            
            embed = discord.Embed(
                title="✅ Utilisateur protégé",
                description=f"{user.mention} a été ajouté à la liste blanche.\n\nCet utilisateur ne sera jamais banni par l'anti-nuke.",
                color=discord.Color.green()
            )
        else:
            embed = discord.Embed(
                title="ℹ️ Déjà protégé",
                description=f"{user.mention} est déjà dans la liste blanche.",
                color=discord.Color.blue()
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @antinuke_group.command(name="unwhitelist", description="Retire un utilisateur de la liste blanche")
    @app_commands.describe(user="L'utilisateur à retirer")
    async def antinuke_unwhitelist(self, interaction: discord.Interaction, user: discord.Member):
        if user.id in self.protected_users[interaction.guild.id]:
            self.protected_users[interaction.guild.id].remove(user.id)
            
            embed = discord.Embed(
                title="✅ Protection retirée",
                description=f"{user.mention} a été retiré de la liste blanche.",
                color=discord.Color.green()
            )
        else:
            embed = discord.Embed(
                title="ℹ️ Non protégé",
                description=f"{user.mention} n'est pas dans la liste blanche.",
                color=discord.Color.blue()
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    # ============ DÉTECTION ET RÉACTION ============
    
    def is_enabled(self, guild_id: int) -> bool:
        """Vérifie si l'anti-nuke est activé sur ce serveur"""
        return self.enabled_guilds.get(guild_id, False)
    
    def is_protected(self, guild_id: int, user_id: int) -> bool:
        """Vérifie si l'utilisateur est protégé"""
        return user_id in self.protected_users.get(guild_id, [])
    
    def clean_old_tracking(self, tracking_dict: Dict[int, List[datetime]], guild_id: int):
        """Nettoie les anciennes entrées de tracking (> TIME_WINDOW secondes)"""
        now = datetime.now()
        cutoff = now - timedelta(seconds=self.TIME_WINDOW)
        
        if guild_id in tracking_dict:
            tracking_dict[guild_id] = [
                timestamp for timestamp in tracking_dict[guild_id]
                if timestamp > cutoff
            ]
    
    async def get_action_author(self, guild: discord.Guild, action_type: str, target_id: int = None) -> Optional[discord.Member]:
        """Récupère l'auteur d'une action via l'audit log"""
        try:
            await asyncio.sleep(0.5)  # Petit délai pour que l'audit log soit mis à jour
            
            action_map = {
                'ban': discord.AuditLogAction.ban,
                'kick': discord.AuditLogAction.kick,
                'channel_delete': discord.AuditLogAction.channel_delete
            }
            
            async for entry in guild.audit_logs(limit=5, action=action_map.get(action_type)):
                # Vérifier que l'action est récente (moins de 5 secondes)
                if (datetime.now(entry.created_at.tzinfo) - entry.created_at).total_seconds() < 5:
                    if target_id is None or (hasattr(entry.target, 'id') and entry.target.id == target_id):
                        return entry.user
            
            return None
        except:
            return None
    
    async def trigger_antinuke(self, guild: discord.Guild, nuker: discord.Member, action_type: str):
        """Déclenche les actions anti-nuke"""
        
        # Vérifier si l'utilisateur est protégé
        if self.is_protected(guild.id, nuker.id):
            print(f"⚠️ {nuker} est protégé, anti-nuke annulé")
            return
        
        # Vérifier si c'est le propriétaire
        if nuker.id == guild.owner_id:
            print(f"⚠️ {nuker} est le propriétaire, anti-nuke annulé")
            return
        
        print(f"🚨 ANTI-NUKE DÉCLENCHÉ sur {guild.name} - Nuker: {nuker} - Action: {action_type}")
        
        # 1. Ban le nuker IMMÉDIATEMENT (avant toute restauration)
        try:
            await guild.ban(nuker, reason=f"🚨 ANTI-NUKE: Spam de {action_type} détecté")
            print(f"✅ Nuker {nuker} banni")
        except Exception as e:
            print(f"❌ Erreur ban nuker: {e}")
        
        # 2. Charger et restaurer l'auto-backup
        restored_roles = 0
        restored_categories = 0
        restored_text_channels = 0
        restored_voice_channels = 0
        
        try:
            from database import db
            import aiosqlite
            
            async with aiosqlite.connect(db.db_path) as database:
                database.row_factory = aiosqlite.Row
                
                # Récupérer l'auto-backup
                async with database.execute(
                    "SELECT backup_data FROM autobackups WHERE guild_id = ?",
                    (guild.id,)
                ) as cursor:
                    result = await cursor.fetchone()
                    
                    if result:
                        backup_data = json.loads(result['backup_data'])
                        print(f"✅ Auto-backup chargée pour {guild.name}")
                        
                        # Restaurer les rôles manquants
                        created_roles = {}
                        for role_data in backup_data.get("roles", []):
                            try:
                                existing_role = discord.utils.get(guild.roles, name=role_data["name"])
                                if existing_role:
                                    created_roles[role_data["name"]] = existing_role
                                else:
                                    new_role = await guild.create_role(
                                        name=role_data["name"],
                                        color=discord.Color(role_data["color"]),
                                        hoist=role_data["hoist"],
                                        mentionable=role_data["mentionable"],
                                        permissions=discord.Permissions(role_data["permissions"]),
                                        reason="🚨 ANTI-NUKE: Restauration depuis auto-backup"
                                    )
                                    created_roles[role_data["name"]] = new_role
                                    restored_roles += 1
                                    print(f"✅ Rôle '{role_data['name']}' restauré")
                            except Exception as e:
                                print(f"❌ Erreur restauration rôle {role_data['name']}: {e}")
                        
                        # Restaurer les catégories manquantes
                        created_categories = {}
                        for cat_data in backup_data.get("categories", []):
                            try:
                                existing_cat = discord.utils.get(guild.categories, name=cat_data["name"])
                                if existing_cat:
                                    created_categories[cat_data["name"]] = existing_cat
                                else:
                                    overwrites = {}
                                    for ow in cat_data.get("overwrites", []):
                                        if ow["name"] in created_roles:
                                            role = created_roles[ow["name"]]
                                            overwrites[role] = discord.PermissionOverwrite.from_pair(
                                                discord.Permissions(ow["allow"]),
                                                discord.Permissions(ow["deny"])
                                            )
                                    
                                    new_cat = await guild.create_category(
                                        name=cat_data["name"],
                                        overwrites=overwrites,
                                        reason="🚨 ANTI-NUKE: Restauration depuis auto-backup"
                                    )
                                    created_categories[cat_data["name"]] = new_cat
                                    restored_categories += 1
                                    print(f"✅ Catégorie '{cat_data['name']}' restaurée")
                            except Exception as e:
                                print(f"❌ Erreur restauration catégorie {cat_data['name']}: {e}")
                        
                        # Restaurer les channels texte manquants
                        for chan_data in backup_data.get("text_channels", []):
                            try:
                                existing_channel = discord.utils.get(guild.text_channels, name=chan_data["name"])
                                if not existing_channel:
                                    category = created_categories.get(chan_data.get("category"))
                                    
                                    overwrites = {}
                                    for ow in chan_data.get("overwrites", []):
                                        if ow["name"] in created_roles:
                                            role = created_roles[ow["name"]]
                                            overwrites[role] = discord.PermissionOverwrite.from_pair(
                                                discord.Permissions(ow["allow"]),
                                                discord.Permissions(ow["deny"])
                                            )
                                    
                                    await guild.create_text_channel(
                                        name=chan_data["name"],
                                        topic=chan_data.get("topic"),
                                        category=category,
                                        nsfw=chan_data.get("nsfw", False),
                                        slowmode_delay=chan_data.get("slowmode_delay", 0),
                                        overwrites=overwrites,
                                        reason="🚨 ANTI-NUKE: Restauration depuis auto-backup"
                                    )
                                    restored_text_channels += 1
                                    print(f"✅ Channel texte '{chan_data['name']}' restauré")
                            except Exception as e:
                                print(f"❌ Erreur restauration channel texte {chan_data['name']}: {e}")
                        
                        # Restaurer les channels vocaux manquants
                        for chan_data in backup_data.get("voice_channels", []):
                            try:
                                existing_channel = discord.utils.get(guild.voice_channels, name=chan_data["name"])
                                if not existing_channel:
                                    category = created_categories.get(chan_data.get("category"))
                                    
                                    overwrites = {}
                                    for ow in chan_data.get("overwrites", []):
                                        if ow["name"] in created_roles:
                                            role = created_roles[ow["name"]]
                                            overwrites[role] = discord.PermissionOverwrite.from_pair(
                                                discord.Permissions(ow["allow"]),
                                                discord.Permissions(ow["deny"])
                                            )
                                    
                                    await guild.create_voice_channel(
                                        name=chan_data["name"],
                                        category=category,
                                        bitrate=chan_data.get("bitrate", 64000),
                                        user_limit=chan_data.get("user_limit", 0),
                                        overwrites=overwrites,
                                        reason="🚨 ANTI-NUKE: Restauration depuis auto-backup"
                                    )
                                    restored_voice_channels += 1
                                    print(f"✅ Channel vocal '{chan_data['name']}' restauré")
                            except Exception as e:
                                print(f"❌ Erreur restauration channel vocal {chan_data['name']}: {e}")
                    
                    else:
                        print(f"⚠️ Aucun auto-backup trouvé pour {guild.name}")
                        
        except Exception as e:
            print(f"❌ Erreur restauration depuis auto-backup: {e}")
        
        # 3. Débannir tous les utilisateurs récemment bannis
        unbanned_count = 0
        banned_users_list = []
        
        if action_type == 'ban':
            try:
                async for ban_entry in guild.bans(limit=100):
                    user = ban_entry.user
                    
                    # Ne pas débannir le nuker
                    if user.id == nuker.id:
                        continue
                    
                    try:
                        await guild.unban(user, reason="🚨 ANTI-NUKE: Débannissement automatique")
                        unbanned_count += 1
                        banned_users_list.append(user)
                        print(f"✅ {user} débanni")
                    except:
                        pass
            except Exception as e:
                print(f"❌ Erreur débannissement: {e}")
        
        # 4. Inviter les utilisateurs débannés en DM
        invited_count = 0
        
        for user in banned_users_list:
            try:
                # Créer une invitation
                invite = None
                for channel in guild.text_channels:
                    if channel.permissions_for(guild.me).create_instant_invite:
                        invite = await channel.create_invite(
                            max_age=86400,  # 24h
                            max_uses=1,
                            unique=True,
                            reason="🚨 ANTI-NUKE: Invitation automatique après débannissement"
                        )
                        break
                
                if invite:
                    embed = discord.Embed(
                        title="🚨 Vous avez été débanni automatiquement",
                        description=(
                            f"Le serveur **{guild.name}** a subi une attaque nuke.\n\n"
                            f"Vous avez été banni par erreur durant cette attaque.\n"
                            f"Notre système anti-nuke vous a **automatiquement débanni**.\n\n"
                            f"Souhaitez-vous rejoindre à nouveau ?"
                        ),
                        color=discord.Color.orange()
                    )
                    
                    if guild.icon:
                        embed.set_thumbnail(url=guild.icon.url)
                    
                    embed.add_field(
                        name="📋 Informations",
                        value=(
                            f"**Serveur :** {guild.name}\n"
                            f"**Raison :** Débannissement automatique après attaque\n"
                            f"**Invitation valide :** 24 heures"
                        )
                    )
                    
                    await user.send(embed=embed)
                    await user.send(f"🔗 Lien d'invitation : {invite.url}")
                    invited_count += 1
                    
                    await asyncio.sleep(1)  # Rate limit
                    
            except Exception as e:
                print(f"❌ Erreur invitation {user}: {e}")
        
        # 5. Envoyer un rapport dans le premier channel disponible
        try:
            report_channel = None
            for channel in guild.text_channels:
                if channel.permissions_for(guild.me).send_messages:
                    report_channel = channel
                    break
            
            if report_channel:
                embed = discord.Embed(
                    title="🚨 ANTI-NUKE DÉCLENCHÉ",
                    description=f"Une attaque nuke a été détectée et automatiquement contrée !",
                    color=discord.Color.red(),
                    timestamp=datetime.now()
                )
                
                embed.add_field(
                    name="👤 Attaquant",
                    value=f"{nuker.mention} (`{nuker.id}`)\n**Action :** {nuker.name} a été banni",
                    inline=False
                )
                
                embed.add_field(
                    name="📊 Actions automatiques",
                    value=(
                        f"• **Utilisateurs débannis :** {unbanned_count}\n"
                        f"• **Invitations envoyées :** {invited_count}\n"
                        f"• **Rôles restaurés :** {restored_roles}\n"
                        f"• **Catégories restaurées :** {restored_categories}\n"
                        f"• **Channels texte restaurés :** {restored_text_channels}\n"
                        f"• **Channels vocaux restaurés :** {restored_voice_channels}"
                    ),
                    inline=False
                )
                
                embed.add_field(
                    name="⚙️ Détection",
                    value=f"**Type :** Spam de {action_type}\n**Seuil :** Dépassé",
                    inline=False
                )
                
                embed.set_footer(text=f"Serveur protégé par {self.bot.user.name} • Restauration depuis auto-backup")
                
                await report_channel.send(embed=embed)
                print(f"✅ Rapport envoyé dans {report_channel.name}")
                
        except Exception as e:
            print(f"❌ Erreur envoi rapport: {e}")

async def setup(bot):
    await bot.add_cog(AntiNuke(bot))