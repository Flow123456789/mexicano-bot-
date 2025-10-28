import discord
from discord.ext import commands, tasks
from discord import app_commands
import json
from datetime import datetime
from typing import Optional
import asyncio
import aiosqlite

__restricted__ = True

class BackupLoadView(discord.ui.View):
    """Vue avec bouton de confirmation pour charger une backup"""
    def __init__(self, cog, backup_id, backup_name, origin_guild, is_auto=False):
        super().__init__(timeout=60)
        self.cog = cog
        self.backup_id = backup_id
        self.backup_name = backup_name
        self.origin_guild = origin_guild
        self.is_auto = is_auto
    
    @discord.ui.button(label="✅ Confirmer la restauration", style=discord.ButtonStyle.green)
    async def confirm_load(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Désactiver tous les boutons
        for item in self.children:
            item.disabled = True
        
        await interaction.response.edit_message(
            content="🔄 **Restauration en cours...**\nCela peut prendre plusieurs minutes.",
            view=self
        )
        
        # Charger la backup
        await self.cog.load_backup_process(interaction, self.backup_id, self.is_auto)
    
    @discord.ui.button(label="❌ Annuler", style=discord.ButtonStyle.red)
    async def cancel_load(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="❌ Restauration annulée.",
            view=None
        )
        self.stop()

class BackupListView(discord.ui.View):
    """Vue avec boutons Load et Delete pour chaque backup"""
    def __init__(self, cog, backups_data):
        super().__init__(timeout=180)
        self.cog = cog
        
        # Limiter à 5 backups max (5 backups × 2 boutons = 10 composants)
        for i, backup in enumerate(backups_data[:5]):
            # Bouton Load
            load_button = discord.ui.Button(
                label=f"📥 {backup['backup_name'][:20]}",
                style=discord.ButtonStyle.green,
                custom_id=f"load_{i}",
                row=i
            )
            load_button.callback = self.create_load_callback(backup)
            self.add_item(load_button)
            
            # Bouton Delete (seulement si pas auto-backup)
            if not backup.get('is_auto', False):
                delete_button = discord.ui.Button(
                    label="🗑️",
                    style=discord.ButtonStyle.red,
                    custom_id=f"delete_{i}",
                    row=i
                )
                delete_button.callback = self.create_delete_callback(backup)
                self.add_item(delete_button)
    
    def create_load_callback(self, backup):
        async def callback(interaction: discord.Interaction):
            # Créer l'embed de confirmation
            backup_type = "🤖 Automatique" if backup.get('is_auto', False) else "👤 Manuelle"
            
            embed = discord.Embed(
                title="⚠️ CONFIRMATION DE RESTAURATION",
                description=(
                    f"**Type :** {backup_type}\n"
                    f"**Sauvegarde :** `{backup['backup_name']}`\n"
                    f"**Serveur d'origine :** `{backup['guild_name']}`\n"
                    f"**Serveur de destination :** `{interaction.guild.name}`\n"
                    f"**Créé par :** {backup.get('creator_name', 'Système Auto')}\n"
                    f"**Date :** {backup['created_at'][:19]}\n\n"
                    f"⚠️ **ATTENTION : Cette action va modifier le serveur !**\n\n"
                    f"**Cela va :**\n"
                    f"• Créer les rôles manquants\n"
                    f"• Créer les salons manquants\n"
                    f"• Restaurer les permissions\n\n"
                    f"**Voulez-vous vraiment restaurer cette sauvegarde ?**"
                ),
                color=discord.Color.orange()
            )
            
            # Vue avec confirmation
            view = BackupLoadView(
                self.cog, 
                backup['id'], 
                backup['backup_name'], 
                backup['guild_name'],
                backup.get('is_auto', False)
            )
            
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        
        return callback
    
    def create_delete_callback(self, backup):
        async def callback(interaction: discord.Interaction):
            # Vérifier que c'est le créateur
            if interaction.user.id != backup['creator_id']:
                return await interaction.response.send_message(
                    "❌ Seul le créateur de cette backup peut la supprimer !",
                    ephemeral=True
                )
            
            # Confirmation de suppression
            embed = discord.Embed(
                title="⚠️ CONFIRMATION DE SUPPRESSION",
                description=(
                    f"**Sauvegarde :** `{backup['backup_name']}`\n"
                    f"**Serveur :** `{backup['guild_name']}`\n"
                    f"**Date :** {backup['created_at'][:19]}\n\n"
                    f"⚠️ **Cette action est irréversible !**\n\n"
                    f"Voulez-vous vraiment supprimer cette sauvegarde ?"
                ),
                color=discord.Color.red()
            )
            
            # Vue avec confirmation
            view = BackupDeleteView(self.cog, backup['id'], backup['backup_name'])
            
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        
        return callback

class BackupDeleteView(discord.ui.View):
    """Vue avec bouton de confirmation pour supprimer une backup"""
    def __init__(self, cog, backup_id, backup_name):
        super().__init__(timeout=30)
        self.cog = cog
        self.backup_id = backup_id
        self.backup_name = backup_name
    
    @discord.ui.button(label="✅ Confirmer la suppression", style=discord.ButtonStyle.red)
    async def confirm_delete(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            from database import db
            
            async with aiosqlite.connect(db.db_path) as database:
                await database.execute(
                    "DELETE FROM backups WHERE id = ? AND creator_id = ?",
                    (self.backup_id, interaction.user.id)
                )
                await database.commit()
            
            embed = discord.Embed(
                title="✅ Sauvegarde supprimée",
                description=f"La sauvegarde `{self.backup_name}` a été supprimée avec succès.",
                color=discord.Color.green()
            )
            
            await interaction.response.edit_message(embed=embed, view=None)
        
        except Exception as e:
            await interaction.response.edit_message(
                content=f"❌ Erreur lors de la suppression : {e}",
                view=None
            )
    
    @discord.ui.button(label="❌ Annuler", style=discord.ButtonStyle.grey)
    async def cancel_delete(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="❌ Suppression annulée.",
            view=None
        )
        self.stop()

class Backup(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.auto_backup_task.start()  # Démarrer l'auto-backup
    
    def cog_unload(self):
        """Arrêter la tâche quand le cog est déchargé"""
        self.auto_backup_task.cancel()
    
    # ============ AUTO-BACKUP TOUTES LES HEURES ============
    
    @tasks.loop(hours=1)
    async def auto_backup_task(self):
        """Backup automatique toutes les heures pour tous les serveurs"""
        print("🔄 Début du backup automatique de tous les serveurs...")
        
        backup_count = 0
        error_count = 0
        
        for guild in self.bot.guilds:
            try:
                await self.create_auto_backup(guild)
                backup_count += 1
            except Exception as e:
                error_count += 1
                print(f"❌ Erreur backup serveur {guild.name}: {e}")
        
        print(f"✅ Backup terminé: {backup_count} serveurs sauvegardés, {error_count} erreurs")
    
    @auto_backup_task.before_loop
    async def before_auto_backup(self):
        """Attendre que le bot soit prêt et faire un backup initial"""
        await self.bot.wait_until_ready()
        print("✅ Système de backup automatique activé (toutes les heures)")
        
        # Faire un backup immédiatement au démarrage
        print("🔄 Backup initial au démarrage...")
        backup_count = 0
        error_count = 0
        
        for guild in self.bot.guilds:
            try:
                await self.create_auto_backup(guild)
                backup_count += 1
            except Exception as e:
                error_count += 1
                print(f"❌ Erreur backup initial {guild.name}: {e}")
        
        print(f"✅ Backup initial terminé: {backup_count} serveurs sauvegardés, {error_count} erreurs")
    
    async def create_auto_backup(self, guild: discord.Guild):
        """Crée une backup automatique d'un serveur"""
        from database import db
        
        # Créer la table autobackups si elle n'existe pas
        async with aiosqlite.connect(db.db_path) as database:
            await database.execute("""
                CREATE TABLE IF NOT EXISTS autobackups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL UNIQUE,
                    guild_name TEXT NOT NULL,
                    backup_data TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await database.commit()
        
        backup_data = {
            "guild_info": {
                "name": guild.name,
                "description": guild.description,
                "icon_url": str(guild.icon.url) if guild.icon else None,
                "verification_level": str(guild.verification_level),
                "backup_date": str(datetime.now())
            },
            "roles": [],
            "categories": [],
            "text_channels": [],
            "voice_channels": [],
            "members": []
        }
        
        # Sauvegarder les rôles
        for role in sorted(guild.roles, key=lambda r: r.position):
            if role.is_default() or role.managed:
                continue
            
            backup_data["roles"].append({
                "name": role.name,
                "color": role.color.value,
                "hoist": role.hoist,
                "mentionable": role.mentionable,
                "position": role.position,
                "permissions": role.permissions.value
            })
        
        # Sauvegarder les catégories
        for category in guild.categories:
            category_data = {
                "name": category.name,
                "position": category.position,
                "overwrites": []
            }
            
            for target, overwrite in category.overwrites.items():
                if isinstance(target, discord.Role):
                    category_data["overwrites"].append({
                        "type": "role",
                        "name": target.name,
                        "allow": overwrite.pair()[0].value,
                        "deny": overwrite.pair()[1].value
                    })
            
            backup_data["categories"].append(category_data)
        
        # Sauvegarder les salons texte
        for channel in guild.text_channels:
            channel_data = {
                "name": channel.name,
                "category": channel.category.name if channel.category else None,
                "position": channel.position,
                "topic": channel.topic,
                "nsfw": channel.nsfw,
                "slowmode_delay": channel.slowmode_delay,
                "overwrites": []
            }
            
            for target, overwrite in channel.overwrites.items():
                if isinstance(target, discord.Role):
                    channel_data["overwrites"].append({
                        "type": "role",
                        "name": target.name,
                        "allow": overwrite.pair()[0].value,
                        "deny": overwrite.pair()[1].value
                    })
            
            backup_data["text_channels"].append(channel_data)
        
        # Sauvegarder les salons vocaux
        for channel in guild.voice_channels:
            channel_data = {
                "name": channel.name,
                "category": channel.category.name if channel.category else None,
                "position": channel.position,
                "bitrate": channel.bitrate,
                "user_limit": channel.user_limit,
                "overwrites": []
            }
            
            for target, overwrite in channel.overwrites.items():
                if isinstance(target, discord.Role):
                    channel_data["overwrites"].append({
                        "type": "role",
                        "name": target.name,
                        "allow": overwrite.pair()[0].value,
                        "deny": overwrite.pair()[1].value
                    })
            
            backup_data["voice_channels"].append(channel_data)
        
        # Sauvegarder les membres
        for member in guild.members:
            if member.bot:
                continue
            
            backup_data["members"].append({
                "id": member.id,
                "name": str(member),
                "roles": [role.name for role in member.roles if not role.is_default()]
            })
        
        # Sauvegarder dans la table autobackups
        async with aiosqlite.connect(db.db_path) as database:
            await database.execute("""
                INSERT OR REPLACE INTO autobackups (guild_id, guild_name, backup_data, created_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            """, (guild.id, guild.name, json.dumps(backup_data)))
            
            await database.commit()
        
        print(f"✅ AutoBackup créé pour {guild.name}")
    
    # ============ COMMANDES BACKUP ============
    
    backup_group = app_commands.Group(name="backup", description="Gestion des sauvegardes du serveur", default_permissions=discord.Permissions(administrator=True))
    
    @backup_group.command(name="create", description="Crée une sauvegarde complète du serveur")
    @app_commands.describe(nom="Nom de la sauvegarde (optionnel)")
    async def backup_create(self, interaction: discord.Interaction, nom: Optional[str] = None):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                "❌ Seuls les administrateurs peuvent créer des sauvegardes.",
                ephemeral=True
            )
        
        await interaction.response.send_message("🔄 Création de la sauvegarde...", ephemeral=True)
        
        guild = interaction.guild
        backup_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        if not nom:
            nom = f"Backup_{datetime.now().strftime('%d/%m/%Y_%H:%M')}"
        
        backup_data = {
            "guild_info": {
                "name": guild.name,
                "description": guild.description,
                "icon_url": str(guild.icon.url) if guild.icon else None,
                "banner_url": str(guild.banner.url) if guild.banner else None,
                "verification_level": str(guild.verification_level),
                "default_notifications": str(guild.default_notifications),
                "explicit_content_filter": str(guild.explicit_content_filter),
                "afk_timeout": guild.afk_timeout,
                "created_at": str(guild.created_at),
                "backup_date": str(datetime.now())
            },
            "roles": [],
            "categories": [],
            "text_channels": [],
            "voice_channels": [],
            "members": []
        }
        
        # Sauvegarder les rôles
        for role in sorted(guild.roles, key=lambda r: r.position):
            if role.is_default() or role.managed:
                continue
            
            backup_data["roles"].append({
                "name": role.name,
                "color": role.color.value,
                "hoist": role.hoist,
                "mentionable": role.mentionable,
                "position": role.position,
                "permissions": role.permissions.value
            })
        
        # Sauvegarder les catégories
        for category in guild.categories:
            category_data = {
                "name": category.name,
                "position": category.position,
                "overwrites": []
            }
            
            for target, overwrite in category.overwrites.items():
                if isinstance(target, discord.Role):
                    category_data["overwrites"].append({
                        "type": "role",
                        "name": target.name,
                        "allow": overwrite.pair()[0].value,
                        "deny": overwrite.pair()[1].value
                    })
            
            backup_data["categories"].append(category_data)
        
        # Sauvegarder les salons texte
        for channel in guild.text_channels:
            channel_data = {
                "name": channel.name,
                "category": channel.category.name if channel.category else None,
                "position": channel.position,
                "topic": channel.topic,
                "nsfw": channel.nsfw,
                "slowmode_delay": channel.slowmode_delay,
                "overwrites": []
            }
            
            for target, overwrite in channel.overwrites.items():
                if isinstance(target, discord.Role):
                    channel_data["overwrites"].append({
                        "type": "role",
                        "name": target.name,
                        "allow": overwrite.pair()[0].value,
                        "deny": overwrite.pair()[1].value
                    })
            
            backup_data["text_channels"].append(channel_data)
        
        # Sauvegarder les salons vocaux
        for channel in guild.voice_channels:
            channel_data = {
                "name": channel.name,
                "category": channel.category.name if channel.category else None,
                "position": channel.position,
                "bitrate": channel.bitrate,
                "user_limit": channel.user_limit,
                "overwrites": []
            }
            
            for target, overwrite in channel.overwrites.items():
                if isinstance(target, discord.Role):
                    channel_data["overwrites"].append({
                        "type": "role",
                        "name": target.name,
                        "allow": overwrite.pair()[0].value,
                        "deny": overwrite.pair()[1].value
                    })
            
            backup_data["voice_channels"].append(channel_data)
        
        # Sauvegarder les membres
        for member in guild.members:
            if member.bot:
                continue
            
            backup_data["members"].append({
                "id": member.id,
                "name": str(member),
                "roles": [role.name for role in member.roles if not role.is_default()]
            })
        
        # Sauvegarder dans la base de données
        try:
            from database import db
            
            async with aiosqlite.connect(db.db_path) as database:
                await database.execute("""
                    CREATE TABLE IF NOT EXISTS backups (
                        id TEXT PRIMARY KEY,
                        guild_id INTEGER NOT NULL,
                        guild_name TEXT NOT NULL,
                        backup_name TEXT NOT NULL,
                        backup_data TEXT NOT NULL,
                        creator_id INTEGER NOT NULL,
                        creator_name TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                
                await database.execute(
                    """INSERT INTO backups 
                       (id, guild_id, guild_name, backup_name, backup_data, creator_id, creator_name, created_at) 
                       VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
                    (backup_id, guild.id, guild.name, nom, 
                     json.dumps(backup_data), interaction.user.id, str(interaction.user))
                )
                
                await database.commit()
            
            # Succès
            embed = discord.Embed(
                title="✅ Sauvegarde créée",
                description=f"La sauvegarde **{nom}** a été créée avec succès !",
                color=discord.Color.green(),
                timestamp=datetime.now()
            )
            
            embed.add_field(name="📊 Contenu", value=(
                f"• **Rôles :** {len(backup_data['roles'])}\n"
                f"• **Catégories :** {len(backup_data['categories'])}\n"
                f"• **Salons texte :** {len(backup_data['text_channels'])}\n"
                f"• **Salons vocaux :** {len(backup_data['voice_channels'])}\n"
                f"• **Membres :** {len(backup_data['members'])}"
            ))
            
            embed.set_footer(text=f"ID: {backup_id}")
            
            await interaction.edit_original_response(embed=embed)
            
        except Exception as e:
            await interaction.edit_original_response(content=f"❌ Erreur lors de la création : {e}")
    
    @backup_group.command(name="list", description="Liste vos sauvegardes + l'auto-backup du serveur")
    async def backup_list(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                "❌ Seuls les administrateurs peuvent voir les sauvegardes.",
                ephemeral=True
            )
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            from database import db
            
            all_backups = []
            
            async with aiosqlite.connect(db.db_path) as database:
                database.row_factory = aiosqlite.Row
                
                # Créer les tables si elles n'existent pas
                await database.execute("""
                    CREATE TABLE IF NOT EXISTS autobackups (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL UNIQUE,
                        guild_name TEXT NOT NULL,
                        backup_data TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                
                await database.execute("""
                    CREATE TABLE IF NOT EXISTS backups (
                        id TEXT PRIMARY KEY,
                        guild_id INTEGER NOT NULL,
                        guild_name TEXT NOT NULL,
                        backup_name TEXT NOT NULL,
                        backup_data TEXT NOT NULL,
                        creator_id INTEGER NOT NULL,
                        creator_name TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                
                await database.commit()
                
                # 1. Récupérer l'AUTO-BACKUP du serveur actuel
                async with database.execute(
                    "SELECT * FROM autobackups WHERE guild_id = ?",
                    (interaction.guild.id,)
                ) as cursor:
                    auto_row = await cursor.fetchone()
                    if auto_row:
                        all_backups.append({
                            'id': auto_row['id'],
                            'backup_name': f"🤖 AutoBackup - {auto_row['guild_name']}",
                            'guild_name': auto_row['guild_name'],
                            'creator_id': None,
                            'creator_name': 'Système Auto',
                            'created_at': auto_row['created_at'],
                            'is_auto': True
                        })
                
                # 2. Récupérer TOUTES les backups manuelles de l'utilisateur (tous serveurs)
                async with database.execute(
                    "SELECT * FROM backups WHERE creator_id = ? ORDER BY created_at DESC",
                    (interaction.user.id,)
                ) as cursor:
                    async for row in cursor:
                        all_backups.append({
                            'id': row['id'],
                            'backup_name': row['backup_name'],
                            'guild_name': row['guild_name'],
                            'creator_id': row['creator_id'],
                            'creator_name': row['creator_name'],
                            'created_at': row['created_at'],
                            'is_auto': False
                        })
            
            if not all_backups:
                return await interaction.followup.send(
                    "❌ Aucune sauvegarde trouvée pour ce serveur.\n\n"
                    "💡 Créez-en une avec `/backup create`",
                    ephemeral=True
                )
            
            # Créer l'embed
            embed = discord.Embed(
                title=f"📋 Vos sauvegardes",
                description=(
                    f"**{len(all_backups)} sauvegarde(s) trouvée(s)**\n\n"
                    f"🤖 **Auto-backup** : Serveur actuel uniquement\n"
                    f"👤 **Backups manuelles** : Tous vos serveurs"
                ),
                color=discord.Color.blue(),
                timestamp=datetime.now()
            )
            
            for i, backup in enumerate(all_backups[:5], 1):
                backup_type = "🤖 Automatique" if backup['is_auto'] else "👤 Manuelle"
                embed.add_field(
                    name=f"{i}. {backup['backup_name'][:50]}",
                    value=(
                        f"**Type :** {backup_type}\n"
                        f"**Créateur :** {backup['creator_name']}\n"
                        f"**Date :** {backup['created_at'][:19]}\n"
                        f"**ID :** `{backup['id']}`"
                    ),
                    inline=False
                )
            
            if len(all_backups) > 5:
                embed.set_footer(text=f"📌 Affichage de 5/{len(all_backups)} sauvegardes")
            
            # Vue avec boutons
            view = BackupListView(self, all_backups)
            
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            
        except Exception as e:
            await interaction.followup.send(f"❌ Erreur : {e}", ephemeral=True)
    
    @backup_group.command(name="delete", description="Supprime une de vos sauvegardes")
    @app_commands.describe(backup_id="L'ID de la sauvegarde à supprimer")
    async def backup_delete(self, interaction: discord.Interaction, backup_id: str):
        try:
            from database import db
            
            async with aiosqlite.connect(db.db_path) as database:
                database.row_factory = aiosqlite.Row
                
                async with database.execute(
                    "SELECT * FROM backups WHERE id = ? AND creator_id = ?",
                    (backup_id, interaction.user.id)
                ) as cursor:
                    backup = await cursor.fetchone()
                    
                    if not backup:
                        return await interaction.response.send_message(
                            "❌ Sauvegarde introuvable ou vous n'en êtes pas le créateur.",
                            ephemeral=True
                        )
                
                await database.execute(
                    "DELETE FROM backups WHERE id = ? AND creator_id = ?",
                    (backup_id, interaction.user.id)
                )
                await database.commit()
            
            embed = discord.Embed(
                title="✅ Sauvegarde supprimée",
                description=f"La sauvegarde `{backup['backup_name']}` a été supprimée.",
                color=discord.Color.green()
            )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            await interaction.response.send_message(f"❌ Erreur : {e}", ephemeral=True)
    
    async def load_backup_process(self, interaction: discord.Interaction, backup_id: str, is_auto: bool = False):
        """Processus de chargement d'une backup"""
        try:
            from database import db
            
            async with aiosqlite.connect(db.db_path) as database:
                database.row_factory = aiosqlite.Row
                
                if is_auto:
                    async with database.execute(
                        "SELECT backup_data FROM autobackups WHERE id = ?",
                        (backup_id,)
                    ) as cursor:
                        result = await cursor.fetchone()
                else:
                    async with database.execute(
                        "SELECT backup_data FROM backups WHERE id = ? AND creator_id = ?",
                        (backup_id, interaction.user.id)
                    ) as cursor:
                        result = await cursor.fetchone()
                
                if not result:
                    return await interaction.edit_original_response(
                        content="❌ Sauvegarde introuvable."
                    )
                
                backup_data = json.loads(result['backup_data'])
        except Exception as e:
            return await interaction.edit_original_response(content=f"❌ Erreur : {e}")
        
        guild = interaction.guild
        created_roles = {}
        created_categories = {}
        skipped_roles = 0
        skipped_categories = 0
        skipped_text_channels = 0
        skipped_voice_channels = 0
        
        try:
            # 1. Créer les rôles UNIQUEMENT s'ils n'existent pas
            for role_data in backup_data["roles"]:
                try:
                    # Vérifier si le rôle existe déjà
                    existing_role = discord.utils.get(guild.roles, name=role_data["name"])
                    
                    if existing_role:
                        # Le rôle existe déjà, on le réutilise
                        created_roles[role_data["name"]] = existing_role
                        skipped_roles += 1
                        print(f"✓ Rôle '{role_data['name']}' existe déjà, ignoré")
                    else:
                        # Le rôle n'existe pas, on le crée
                        new_role = await guild.create_role(
                            name=role_data["name"],
                            color=discord.Color(role_data["color"]),
                            hoist=role_data["hoist"],
                            mentionable=role_data["mentionable"],
                            permissions=discord.Permissions(role_data["permissions"])
                        )
                        created_roles[role_data["name"]] = new_role
                        print(f"+ Rôle '{role_data['name']}' créé")
                except Exception as e:
                    print(f"Erreur traitement rôle {role_data['name']}: {e}")
            
            # 2. Créer les catégories UNIQUEMENT si elles n'existent pas
            for cat_data in backup_data["categories"]:
                try:
                    # Vérifier si la catégorie existe déjà
                    existing_cat = discord.utils.get(guild.categories, name=cat_data["name"])
                    
                    if existing_cat:
                        # La catégorie existe déjà, on la réutilise
                        created_categories[cat_data["name"]] = existing_cat
                        skipped_categories += 1
                        print(f"✓ Catégorie '{cat_data['name']}' existe déjà, ignorée")
                    else:
                        # La catégorie n'existe pas, on la crée
                        overwrites = {}
                        for ow in cat_data["overwrites"]:
                            if ow["name"] in created_roles:
                                role = created_roles[ow["name"]]
                                overwrites[role] = discord.PermissionOverwrite.from_pair(
                                    discord.Permissions(ow["allow"]),
                                    discord.Permissions(ow["deny"])
                                )
                        
                        new_cat = await guild.create_category(
                            name=cat_data["name"],
                            overwrites=overwrites
                        )
                        created_categories[cat_data["name"]] = new_cat
                        print(f"+ Catégorie '{cat_data['name']}' créée")
                except Exception as e:
                    print(f"Erreur traitement catégorie {cat_data['name']}: {e}")
            
            # 3. Créer les salons texte UNIQUEMENT s'ils n'existent pas
            for chan_data in backup_data["text_channels"]:
                try:
                    # Vérifier si le salon existe déjà
                    existing_channel = discord.utils.get(guild.text_channels, name=chan_data["name"])
                    
                    if existing_channel:
                        # Le salon existe déjà, on l'ignore
                        skipped_text_channels += 1
                        print(f"✓ Salon texte '{chan_data['name']}' existe déjà, ignoré")
                    else:
                        # Le salon n'existe pas, on le crée
                        category = created_categories.get(chan_data["category"])
                        
                        overwrites = {}
                        for ow in chan_data["overwrites"]:
                            if ow["name"] in created_roles:
                                role = created_roles[ow["name"]]
                                overwrites[role] = discord.PermissionOverwrite.from_pair(
                                    discord.Permissions(ow["allow"]),
                                    discord.Permissions(ow["deny"])
                                )
                        
                        await guild.create_text_channel(
                            name=chan_data["name"],
                            topic=chan_data["topic"],
                            category=category,
                            nsfw=chan_data["nsfw"],
                            slowmode_delay=chan_data["slowmode_delay"],
                            overwrites=overwrites
                        )
                        print(f"+ Salon texte '{chan_data['name']}' créé")
                except Exception as e:
                    print(f"Erreur traitement salon texte {chan_data['name']}: {e}")
            
            # 4. Créer les salons vocaux UNIQUEMENT s'ils n'existent pas
            for chan_data in backup_data["voice_channels"]:
                try:
                    # Vérifier si le salon existe déjà
                    existing_channel = discord.utils.get(guild.voice_channels, name=chan_data["name"])
                    
                    if existing_channel:
                        # Le salon existe déjà, on l'ignore
                        skipped_voice_channels += 1
                        print(f"✓ Salon vocal '{chan_data['name']}' existe déjà, ignoré")
                    else:
                        # Le salon n'existe pas, on le crée
                        category = created_categories.get(chan_data["category"])
                        
                        overwrites = {}
                        for ow in chan_data["overwrites"]:
                            if ow["name"] in created_roles:
                                role = created_roles[ow["name"]]
                                overwrites[role] = discord.PermissionOverwrite.from_pair(
                                    discord.Permissions(ow["allow"]),
                                    discord.Permissions(ow["deny"])
                                )
                        
                        await guild.create_voice_channel(
                            name=chan_data["name"],
                            category=category,
                            bitrate=chan_data["bitrate"],
                            user_limit=chan_data["user_limit"],
                            overwrites=overwrites
                        )
                        print(f"+ Salon vocal '{chan_data['name']}' créé")
                except Exception as e:
                    print(f"Erreur traitement salon vocal {chan_data['name']}: {e}")
            
            # 5. Sauvegarder les rôles des membres et inviter les absents
            from database import db
            
            async with aiosqlite.connect(db.db_path) as database:
                # Créer la table si elle n'existe pas
                await database.execute("""
                    CREATE TABLE IF NOT EXISTS backup_members (
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        roles TEXT NOT NULL,
                        PRIMARY KEY (guild_id, user_id)
                    )
                """)
                
                for member_data in backup_data["members"]:
                    await database.execute(
                        "INSERT OR REPLACE INTO backup_members (guild_id, user_id, roles) VALUES (?, ?, ?)",
                        (guild.id, member_data["id"], json.dumps(member_data["roles"]))
                    )
                
                await database.commit()
            
            # 6. Inviter les membres qui ne sont pas sur le serveur
            invited_count = 0
            failed_count = 0
            already_on_server = 0
            
            for member_data in backup_data["members"]:
                try:
                    user_id = member_data["id"]
                    
                    # Vérifier si le membre est déjà sur le serveur
                    if guild.get_member(user_id):
                        already_on_server += 1
                        continue
                    
                    # Récupérer l'utilisateur
                    try:
                        user = await self.bot.fetch_user(user_id)
                    except:
                        failed_count += 1
                        continue
                    
                    # Créer une invitation permanente (ou récupérer une existante)
                    invite = None
                    for channel in guild.text_channels:
                        if channel.permissions_for(guild.me).create_instant_invite:
                            try:
                                invite = await channel.create_invite(
                                    max_age=86400,  # 24 heures
                                    max_uses=1,
                                    unique=True,
                                    reason=f"Invitation automatique après restauration de backup"
                                )
                                break
                            except:
                                continue
                    
                    if not invite:
                        failed_count += 1
                        continue
                    
                    # Envoyer l'invitation en DM
                    try:
                        embed = discord.Embed(
                            title="🔄 Invitation automatique",
                            description=(
                                f"Le serveur **{guild.name}** a été restauré depuis une sauvegarde.\n\n"
                                f"Vous faisiez partie de ce serveur avant la sauvegarde.\n"
                                f"Souhaitez-vous rejoindre à nouveau ?"
                            ),
                            color=discord.Color.blue()
                        )
                        embed.add_field(
                            name="📋 Informations",
                            value=(
                                f"**Serveur :** {guild.name}\n"
                                f"**Vos anciens rôles :** {', '.join(member_data['roles']) if member_data['roles'] else 'Aucun'}\n"
                                f"**Invitation valide :** 24 heures"
                            )
                        )
                        embed.set_footer(text="Cette invitation a été envoyée automatiquement après une restauration de sauvegarde")
                        
                        if guild.icon:
                            embed.set_thumbnail(url=guild.icon.url)
                        
                        await user.send(embed=embed)
                        await user.send(f"🔗 Lien d'invitation : {invite.url}")
                        invited_count += 1
                        
                        # Petit délai pour éviter le rate limit
                        await asyncio.sleep(1)
                        
                    except discord.Forbidden:
                        # L'utilisateur a bloqué les DMs
                        failed_count += 1
                    except Exception as e:
                        print(f"Erreur envoi invitation à {user_id}: {e}")
                        failed_count += 1
                
                except Exception as e:
                    print(f"Erreur traitement membre {member_data.get('id', 'unknown')}: {e}")
                    failed_count += 1
            
            # Succès
            embed = discord.Embed(
                title="✅ Restauration terminée",
                description="Le serveur a été restauré avec succès !",
                color=discord.Color.green()
            )
            embed.add_field(name="📊 Créations", value=(
                f"• **Rôles :** {len(created_roles)}\n"
                f"• **Catégories :** {len(created_categories)}\n"
                f"• **Salons texte :** {len([c for c in backup_data['text_channels']])}\n"
                f"• **Salons vocaux :** {len([c for c in backup_data['voice_channels']])}"
            ), inline=False)
            
            # Stats des invitations
            total_members = len(backup_data["members"])
            embed.add_field(name="👥 Membres", value=(
                f"• **Total dans la backup :** {total_members}\n"
                f"• **Déjà sur le serveur :** {already_on_server}\n"
                f"• **Invitations envoyées :** {invited_count} 📨\n"
                f"• **Échecs :** {failed_count}"
            ), inline=False)
            
            if invited_count > 0:
                embed.add_field(
                    name="💡 Info",
                    value=f"{invited_count} membre(s) ont reçu une invitation en DM pour rejoindre le serveur.",
                    inline=False
                )
            
            await interaction.edit_original_response(content=None, embed=embed)
            
        except Exception as e:
            await interaction.edit_original_response(content=f"❌ Erreur lors de la restauration : {e}")
    
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Attribue automatiquement les rôles sauvegardés"""
        try:
            from database import db
            
            async with aiosqlite.connect(db.db_path) as database:
                database.row_factory = aiosqlite.Row
                async with database.execute(
                    "SELECT roles FROM backup_members WHERE guild_id = ? AND user_id = ?",
                    (member.guild.id, member.id)
                ) as cursor:
                    result = await cursor.fetchone()
                    
                    if not result:
                        return
                    
                    saved_roles = json.loads(result['roles'])
                    
                    roles_to_add = []
                    for role_name in saved_roles:
                        role = discord.utils.get(member.guild.roles, name=role_name)
                        if role:
                            roles_to_add.append(role)
                    
                    if roles_to_add:
                        await member.add_roles(*roles_to_add, reason="Restauration automatique depuis backup")
        except:
            pass

async def setup(bot):
    await bot.add_cog(Backup(bot))