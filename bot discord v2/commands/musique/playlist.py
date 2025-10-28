import discord
from discord import app_commands
from discord.ext import commands
import aiosqlite
import yt_dlp

class AddVideoModal(discord.ui.Modal, title="Ajouter une vidéo"):
    """Modal pour ajouter une vidéo à la playlist"""
    
    url = discord.ui.TextInput(
        label="URL de la vidéo",
        placeholder="https://youtube.com/watch?v=...",
        style=discord.TextStyle.short,
        required=True
    )
    
    def __init__(self, cog, user_id: int, guild_id: int):
        super().__init__()
        self.cog = cog
        self.user_id = user_id
        self.guild_id = guild_id
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        url = self.url.value
        
        ytdl_options = {
            'format': 'bestaudio/best',
            'noplaylist': True,
            'quiet': True,
            'no_warnings': True,
        }
        
        try:
            with yt_dlp.YoutubeDL(ytdl_options) as ydl:
                info = ydl.extract_info(url, download=False)
                
                duration = info.get('duration', 0)
                duration_str = f"{duration // 60}:{duration % 60:02d}" if duration else 'Inconnu'
                
                video_info = {
                    'url': info.get('url'),
                    'title': info.get('title', 'Titre inconnu'),
                    'duration': duration_str,
                    'thumbnail': info.get('thumbnail'),
                    'uploader': info.get('uploader', 'Inconnu'),
                    'webpage_url': info.get('webpage_url', url)
                }
            
            await self.cog.add_to_user_playlist(self.guild_id, self.user_id, video_info)
            
            embed = discord.Embed(
                title="✅ Vidéo ajoutée",
                description=f"**{video_info['title']}**",
                color=discord.Color.green()
            )
            embed.add_field(name="⏱️ Durée", value=video_info['duration'], inline=True)
            embed.add_field(name="📺 Chaîne", value=video_info['uploader'], inline=True)
            
            if video_info['thumbnail']:
                embed.set_thumbnail(url=video_info['thumbnail'])
            
            await interaction.followup.send(embed=embed, ephemeral=True)
        
        except Exception as e:
            await interaction.followup.send(
                f"❌ Erreur lors de l'ajout : {str(e)[:500]}",
                ephemeral=True
            )


class PlaylistView(discord.ui.View):
    """Vue avec boutons pour gérer la playlist"""
    
    def __init__(self, cog, playlist: list, user_id: int, guild_id: int, page: int = 0):
        super().__init__(timeout=180)
        self.cog = cog
        self.playlist = playlist
        self.user_id = user_id
        self.guild_id = guild_id
        self.page = page
        self.items_per_page = 5
        self.total_pages = max(1, (len(playlist) + self.items_per_page - 1) // self.items_per_page)
        
        self.update_buttons()
    
    def update_buttons(self):
        """Met à jour les boutons en fonction de la page"""
        self.clear_items()
        
        if not self.playlist:
            self.add_add_button()
            return
        
        start_idx = self.page * self.items_per_page
        end_idx = min(start_idx + self.items_per_page, len(self.playlist))
        page_videos = self.playlist[start_idx:end_idx]
        
        # Boutons pour chaque vidéo
        for i, video in enumerate(page_videos):
            actual_idx = start_idx + i
            
            # Bouton Lire
            play_button = discord.ui.Button(
                label=f"▶️ {video['video_title'][:20]}",
                style=discord.ButtonStyle.green,
                row=i
            )
            play_button.callback = self.create_play_callback(video)
            self.add_item(play_button)
            
            # Bouton Supprimer
            delete_button = discord.ui.Button(
                label="🗑️",
                style=discord.ButtonStyle.red,
                row=i
            )
            delete_button.callback = self.create_delete_callback(video)
            self.add_item(delete_button)
        
        # Bouton Ajouter
        self.add_add_button()
        
        # Boutons de pagination
        if self.total_pages > 1:
            if self.page > 0:
                prev_button = discord.ui.Button(
                    label="◀️ Précédent",
                    style=discord.ButtonStyle.grey,
                    row=4
                )
                prev_button.callback = self.prev_page_callback
                self.add_item(prev_button)
            
            if self.page < self.total_pages - 1:
                next_button = discord.ui.Button(
                    label="Suivant ▶️",
                    style=discord.ButtonStyle.grey,
                    row=4
                )
                next_button.callback = self.next_page_callback
                self.add_item(next_button)
    
    def add_add_button(self):
        """Ajoute le bouton d'ajout de vidéo"""
        add_button = discord.ui.Button(
            label="➕ Ajouter une vidéo",
            style=discord.ButtonStyle.primary,
            row=4
        )
        add_button.callback = self.add_video_callback
        self.add_item(add_button)
    
    def create_play_callback(self, video: dict):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id != self.user_id:
                return await interaction.response.send_message(
                    "❌ Ce n'est pas votre playlist !",
                    ephemeral=True
                )
            
            if not interaction.user.voice:
                return await interaction.response.send_message(
                    "❌ Vous devez être dans un salon vocal !",
                    ephemeral=True
                )
            
            await interaction.response.defer(ephemeral=True)
            
            voice_channel = interaction.user.voice.channel
            guild_id = interaction.guild.id
            
            music_cog = self.cog.bot.get_cog('Music')
            if not music_cog:
                return await interaction.followup.send(
                    "❌ Le module de musique n'est pas chargé !",
                    ephemeral=True
                )
            
            # Connexion au vocal
            if guild_id not in music_cog.voice_clients or not music_cog.voice_clients[guild_id].is_connected():
                try:
                    voice_client = await voice_channel.connect()
                    music_cog.voice_clients[guild_id] = voice_client
                except Exception as e:
                    return await interaction.followup.send(
                        f"❌ Impossible de rejoindre le salon vocal : {e}",
                        ephemeral=True
                    )
            else:
                voice_client = music_cog.voice_clients[guild_id]
                if voice_client.channel.id != voice_channel.id:
                    await voice_client.move_to(voice_channel)
            
            # Ajouter à la queue
            song_info = {
                'url': video['video_url'],
                'title': video['video_title'],
                'duration': video['video_duration'],
                'thumbnail': video['video_thumbnail'],
                'uploader': video['video_uploader'],
                'webpage_url': video['webpage_url'],
                'extractor': 'Playlist',
                'requester': interaction.user,
                'playlist_id': video['id'],  # ID pour supprimer après lecture
                'playlist_user_id': self.user_id,
                'playlist_guild_id': self.guild_id
            }
            
            queue = music_cog.get_queue(guild_id)
            queue.append(song_info)
            
            if not voice_client.is_playing():
                await music_cog.play_next(guild_id)
            
            embed = discord.Embed(
                title="✅ Ajouté à la queue",
                description=f"**{video['video_title']}**\n⚠️ Sera supprimé de votre playlist après lecture",
                color=discord.Color.green()
            )
            
            await interaction.followup.send(embed=embed, ephemeral=True)
        
        return callback
    
    def create_delete_callback(self, video: dict):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id != self.user_id:
                return await interaction.response.send_message(
                    "❌ Ce n'est pas votre playlist !",
                    ephemeral=True
                )
            
            await interaction.response.defer()
            
            await self.cog.remove_from_user_playlist(
                self.guild_id,
                self.user_id,
                video['id']
            )
            
            self.playlist = await self.cog.get_user_playlist(self.guild_id, self.user_id)
            self.total_pages = max(1, (len(self.playlist) + self.items_per_page - 1) // self.items_per_page)
            
            if self.page >= self.total_pages and self.page > 0:
                self.page -= 1
            
            self.update_buttons()
            embed = self.create_embed()
            
            await interaction.edit_original_response(embed=embed, view=self)
        
        return callback
    
    async def add_video_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message(
                "❌ Ce n'est pas votre playlist !",
                ephemeral=True
            )
        
        modal = AddVideoModal(self.cog, self.user_id, self.guild_id)
        await interaction.response.send_modal(modal)
    
    async def prev_page_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message(
                "❌ Ce n'est pas votre playlist !",
                ephemeral=True
            )
        
        self.page = max(0, self.page - 1)
        self.update_buttons()
        
        embed = self.create_embed()
        await interaction.response.edit_message(embed=embed, view=self)
    
    async def next_page_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message(
                "❌ Ce n'est pas votre playlist !",
                ephemeral=True
            )
        
        self.page = min(self.total_pages - 1, self.page + 1)
        self.update_buttons()
        
        embed = self.create_embed()
        await interaction.response.edit_message(embed=embed, view=self)
    
    def create_embed(self) -> discord.Embed:
        """Crée l'embed de la playlist"""
        embed = discord.Embed(
            title="📋 Votre Playlist",
            color=discord.Color.blue()
        )
        
        if not self.playlist:
            embed.description = "Votre playlist est vide !\nCliquez sur ➕ pour ajouter une vidéo."
            return embed
        
        embed.description = f"**{len(self.playlist)} vidéo(s) au total**"
        
        start_idx = self.page * self.items_per_page
        end_idx = min(start_idx + self.items_per_page, len(self.playlist))
        page_videos = self.playlist[start_idx:end_idx]
        
        for i, video in enumerate(page_videos, start_idx + 1):
            title = video['video_title'][:50]
            uploader = video['video_uploader'][:30]
            embed.add_field(
                name=f"{i}. {title}",
                value=f"⏱️ {video['video_duration']} • 📺 {uploader}",
                inline=False
            )
        
        if self.total_pages > 1:
            embed.set_footer(text=f"Page {self.page + 1}/{self.total_pages} • ▶️ = Lire • 🗑️ = Supprimer • ➕ = Ajouter")
        else:
            embed.set_footer(text="▶️ = Lire • 🗑️ = Supprimer • ➕ = Ajouter")
        
        return embed


class PlaylistInteractive(commands.Cog):
    """Cog pour gérer les playlists personnelles avec interface interactive"""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        print("📋 Cog PlaylistInteractive initialisé")
    
    async def cog_load(self):
        """Appelé automatiquement quand le cog est chargé"""
        await self.init_playlists_table()
        print("✅ Table user_playlists prête")
    
    async def init_playlists_table(self):
        """Initialise la table des playlists"""
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                await database.execute("""
                    CREATE TABLE IF NOT EXISTS user_playlists (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        video_url TEXT NOT NULL,
                        video_title TEXT NOT NULL,
                        video_duration TEXT,
                        video_thumbnail TEXT,
                        video_uploader TEXT,
                        webpage_url TEXT,
                        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                await database.commit()
        except Exception as e:
            print(f"❌ Erreur init table: {e}")
    
    async def get_user_playlist(self, guild_id: int, user_id: int) -> list:
        """Récupère la playlist d'un utilisateur"""
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                database.row_factory = aiosqlite.Row
                async with database.execute("""
                    SELECT * FROM user_playlists 
                    WHERE guild_id = ? AND user_id = ?
                    ORDER BY added_at DESC
                """, (guild_id, user_id)) as cursor:
                    results = await cursor.fetchall()
                    return [dict(row) for row in results]
        except Exception as e:
            print(f"❌ Erreur get playlist: {e}")
            return []
    
    async def add_to_user_playlist(self, guild_id: int, user_id: int, video_info: dict):
        """Ajoute une vidéo à la playlist"""
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                await database.execute("""
                    INSERT INTO user_playlists 
                    (guild_id, user_id, video_url, video_title, video_duration, 
                     video_thumbnail, video_uploader, webpage_url)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    guild_id, user_id,
                    video_info['url'],
                    video_info['title'],
                    video_info.get('duration', 'Inconnu'),
                    video_info.get('thumbnail'),
                    video_info.get('uploader', 'Inconnu'),
                    video_info.get('webpage_url', '')
                ))
                await database.commit()
        except Exception as e:
            print(f"❌ Erreur add video: {e}")
    
    async def remove_from_user_playlist(self, guild_id: int, user_id: int, video_id: int):
        """Supprime une vidéo de la playlist"""
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                await database.execute("""
                    DELETE FROM user_playlists 
                    WHERE id = ? AND guild_id = ? AND user_id = ?
                """, (video_id, guild_id, user_id))
                await database.commit()
        except Exception as e:
            print(f"❌ Erreur delete video: {e}")
    
    async def check_game_music_channel(self, interaction: discord.Interaction):
        """Vérifie si la commande est utilisée dans le bon salon"""
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                async with database.execute("""
                    SELECT channel_id FROM game_channels 
                    WHERE guild_id = ? AND game_name = 'music'
                """, (interaction.guild.id,)) as cursor:
                    result = await cursor.fetchone()
                    
                    if not result:
                        return False, "❌ Aucun salon de musique n'a été configuré ! Un admin doit utiliser `/gamecreate music` d'abord."
                    
                    music_channel_id = result[0]
                    
                    if interaction.channel.id != music_channel_id:
                        return False, f"❌ Cette commande ne peut être utilisée que dans <#{music_channel_id}> !"
                    
                    return True, None
        except Exception as e:
            print(f"❌ Erreur check_game_music_channel: {e}")
            return True, None  # En cas d'erreur, on laisse passer
    
    @app_commands.command(
        name="playlist",
        description="Gérer votre playlist personnelle"
    )
    async def playlist(self, interaction: discord.Interaction):
        """Affiche et gère la playlist de l'utilisateur"""
        
        # Vérifier le salon
        allowed, error = await self.check_game_music_channel(interaction)
        if not allowed:
            return await interaction.response.send_message(error, ephemeral=True)
        
        try:
            await interaction.response.defer(ephemeral=True)
            
            playlist = await self.get_user_playlist(
                interaction.guild.id,
                interaction.user.id
            )
            
            view = PlaylistView(
                self,
                playlist,
                interaction.user.id,
                interaction.guild.id
            )
            
            embed = view.create_embed()
            
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            
        except Exception as e:
            print(f"❌ Erreur /playlist: {e}")
            await interaction.followup.send(
                f"❌ Erreur : {str(e)}",
                ephemeral=True
            )


async def setup(bot: commands.Bot):
    """Fonction pour charger le cog"""
    await bot.add_cog(PlaylistInteractive(bot))