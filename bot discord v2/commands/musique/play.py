import discord
from discord import app_commands
from discord.ext import commands
import asyncio
import yt_dlp
from game_utils import check_music_channel

class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.voice_clients = {}
        self.queues = {}
        
        # Options yt-dlp
        self.ytdl_options = {
            'format': 'bestaudio/best',
            'noplaylist': True,
            'nocheckcertificate': True,
            'ignoreerrors': False,
            'quiet': True,
            'no_warnings': True,
            'default_search': 'auto',
            'source_address': '0.0.0.0',
            'extract_flat': False,
            'geo_bypass': True,
            'age_limit': None,
        }
        
        # Options FFmpeg
        self.ffmpeg_options = {
            'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
            'options': '-vn'
        }
    
    def get_queue(self, guild_id):
        """Récupère ou crée la queue pour un serveur"""
        if guild_id not in self.queues:
            self.queues[guild_id] = []
        return self.queues[guild_id]
    
    async def play_next(self, guild_id):
        """Joue la prochaine musique dans la queue"""
        queue = self.get_queue(guild_id)
        
        if len(queue) == 0:
            return
        
        if guild_id not in self.voice_clients:
            return
        
        voice_client = self.voice_clients[guild_id]
        
        if voice_client.is_playing():
            return
        
        # Récupérer la prochaine musique
        next_song = queue.pop(0)
        
        try:
            # Créer l'audio source
            audio_source = discord.FFmpegPCMAudio(
                next_song['url'],
                **self.ffmpeg_options
            )
            
            # Jouer la musique
            def after_playing(error):
                if error:
                    print(f"Erreur de lecture: {error}")
                
                # Jouer la suivante
                coro = self.play_next(guild_id)
                fut = asyncio.run_coroutine_threadsafe(coro, self.bot.loop)
                try:
                    fut.result()
                except Exception as e:
                    print(f"Erreur lors du passage à la suivante: {e}")
            
            voice_client.play(audio_source, after=after_playing)
            
        except Exception as e:
            print(f"Erreur lors de la lecture: {e}")
            # Essayer de jouer la suivante
            await self.play_next(guild_id)
    
    @app_commands.command(name="play", description="Joue une musique/vidéo depuis n'importe quel site")
    @app_commands.describe(url="URL de la vidéo/musique (YouTube, Twitch, TikTok, Facebook, Twitter, Instagram, etc.)")
    async def play(self, interaction: discord.Interaction, url: str):
        """Joue une musique depuis n'importe quel site supporté par yt-dlp"""
        
        # Vérifier le salon avec game_utils
        allowed, error = await check_music_channel(interaction)
        if not allowed:
            return await interaction.response.send_message(error, ephemeral=True)
        
        # Vérifier que l'utilisateur est dans un salon vocal
        if not interaction.user.voice:
            return await interaction.response.send_message(
                "❌ Vous devez être dans un salon vocal !",
                ephemeral=True
            )
        
        voice_channel = interaction.user.voice.channel
        guild_id = interaction.guild.id
        
        # Répondre immédiatement
        await interaction.response.defer()
        
        try:
            # Extraire les infos avec yt-dlp (supporte 1000+ sites)
            with yt_dlp.YoutubeDL(self.ytdl_options) as ydl:
                info = ydl.extract_info(url, download=False)
                
                # Si c'est une playlist, prendre le premier élément
                if 'entries' in info:
                    info = info['entries'][0]
                
                # Récupérer les informations
                video_url = info.get('url')
                title = info.get('title', 'Titre inconnu')
                duration = info.get('duration', 0)
                thumbnail = info.get('thumbnail')
                uploader = info.get('uploader', 'Inconnu')
                webpage_url = info.get('webpage_url', url)
                extractor = info.get('extractor_key', 'Site inconnu')
                
                # Convertir la durée
                if duration:
                    minutes = duration // 60
                    seconds = duration % 60
                    duration_str = f"{minutes}:{seconds:02d}"
                else:
                    duration_str = "Inconnu"
        
        except Exception as e:
            error_msg = str(e)
            # Messages d'erreur plus clairs
            if "Unsupported URL" in error_msg:
                return await interaction.followup.send(
                    f"❌ Site non supporté ou URL invalide.\n"
                    f"yt-dlp supporte 1000+ sites dont YouTube, Twitch, TikTok, Facebook, Twitter, Instagram, Vimeo, Dailymotion, SoundCloud, etc.",
                    ephemeral=True
                )
            else:
                return await interaction.followup.send(
                    f"❌ Erreur lors de l'extraction :\n```{error_msg[:500]}```",
                    ephemeral=True
                )
        
        # Se connecter au salon vocal si nécessaire
        if guild_id not in self.voice_clients or not self.voice_clients[guild_id].is_connected():
            try:
                voice_client = await voice_channel.connect()
                self.voice_clients[guild_id] = voice_client
            except Exception as e:
                return await interaction.followup.send(
                    f"❌ Impossible de rejoindre le salon vocal : {e}",
                    ephemeral=True
                )
        else:
            voice_client = self.voice_clients[guild_id]
            
            # Vérifier si on est dans le bon salon
            if voice_client.channel.id != voice_channel.id:
                await voice_client.move_to(voice_channel)
        
        # Ajouter à la queue
        song_info = {
            'url': video_url,
            'title': title,
            'duration': duration_str,
            'thumbnail': thumbnail,
            'uploader': uploader,
            'webpage_url': webpage_url,
            'extractor': extractor,
            'requester': interaction.user
        }
        
        queue = self.get_queue(guild_id)
        queue.append(song_info)
        
        # Créer l'embed
        if voice_client.is_playing():
            # Ajouté à la queue
            embed = discord.Embed(
                title="📋 Ajouté à la file d'attente",
                description=f"**[{title[:100]}]({webpage_url})**",
                color=discord.Color.blue()
            )
            embed.add_field(name="⏱️ Durée", value=duration_str, inline=True)
            embed.add_field(name="📺 Source", value=f"{uploader[:30]}", inline=True)
            embed.add_field(name="🌐 Site", value=extractor, inline=True)
            embed.add_field(name="🔢 Position", value=f"{len(queue)}", inline=True)
            embed.add_field(name="👤 Demandé par", value=interaction.user.mention, inline=True)
            
            if thumbnail:
                embed.set_thumbnail(url=thumbnail)
            
            await interaction.followup.send(embed=embed)
        else:
            # Lecture immédiate
            embed = discord.Embed(
                title="▶️ Lecture en cours",
                description=f"**[{title[:100]}]({webpage_url})**",
                color=discord.Color.green()
            )
            embed.add_field(name="⏱️ Durée", value=duration_str, inline=True)
            embed.add_field(name="📺 Source", value=f"{uploader[:30]}", inline=True)
            embed.add_field(name="🌐 Site", value=extractor, inline=True)
            embed.add_field(name="👤 Demandé par", value=interaction.user.mention, inline=True)
            embed.add_field(
                name="📋 File d'attente", 
                value=f"{len(queue) - 1} autre(s) en attente" if len(queue) > 1 else "Vide",
                inline=True
            )
            
            if thumbnail:
                embed.set_thumbnail(url=thumbnail)
            
            embed.set_footer(text=f"Supporté par yt-dlp • 1000+ sites disponibles")
            
            await interaction.followup.send(embed=embed)
            
            # Démarrer la lecture
            await self.play_next(guild_id)

async def setup(bot):
    await bot.add_cog(Music(bot))