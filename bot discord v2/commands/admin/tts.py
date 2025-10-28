import discord
from discord import app_commands
from discord.ext import commands
import asyncio
from gtts import gTTS
import os
import tempfile

class TTS(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.tts_clients = {}
    
    @app_commands.command(name="tts", description="Le bot rejoint un vocal et dit un message à l'oral")
    @app_commands.describe(
        vocal="Le salon vocal à rejoindre",
        message="Le message à dire à l'oral",
        langue="Langue (fr, en, es, de, it, etc.)"
    )
    async def tts(
        self, 
        interaction: discord.Interaction, 
        vocal: discord.VoiceChannel,
        message: str,
        langue: str = "fr"
    ):
        """Le bot rejoint un vocal et dit un message"""
        
        await interaction.response.defer(ephemeral=True)
        
        guild_id = interaction.guild.id
        
        try:
            # Se connecter au vocal si nécessaire
            if guild_id in self.tts_clients and self.tts_clients[guild_id].is_connected():
                voice_client = self.tts_clients[guild_id]
                
                # Si dans un autre salon, se déplacer
                if voice_client.channel.id != vocal.id:
                    await voice_client.move_to(vocal)
            else:
                # Se connecter
                voice_client = await vocal.connect()
                self.tts_clients[guild_id] = voice_client
            
            # Attendre si le bot parle déjà
            if voice_client.is_playing():
                await interaction.followup.send(
                    "⏳ Le bot parle déjà, veuillez attendre...",
                    ephemeral=True
                )
                
                # Attendre que ça finisse (max 30 secondes)
                timeout = 30
                while voice_client.is_playing() and timeout > 0:
                    await asyncio.sleep(1)
                    timeout -= 1
                
                if voice_client.is_playing():
                    return await interaction.followup.send(
                        "❌ Timeout : le bot parle toujours.",
                        ephemeral=True
                    )
            
            # Générer le fichier audio TTS
            temp_dir = tempfile.gettempdir()
            temp_file = os.path.join(temp_dir, f"tts_{guild_id}_{interaction.id}.mp3")
            
            try:
                tts = gTTS(text=message, lang=langue, slow=False)
                tts.save(temp_file)
            except Exception as e:
                return await interaction.followup.send(
                    f"❌ Erreur lors de la génération TTS : {str(e)}\n"
                    f"Langues supportées : fr, en, es, de, it, pt, ru, ja, ko, zh-cn, ar",
                    ephemeral=True
                )
            
            # Jouer le fichier audio
            def after_playing(error):
                if error:
                    print(f"Erreur TTS: {error}")
                
                # Supprimer le fichier temporaire
                try:
                    if os.path.exists(temp_file):
                        os.remove(temp_file)
                except:
                    pass
                
                # Déconnecter le bot après avoir parlé
                async def disconnect():
                    try:
                        if guild_id in self.tts_clients:
                            await self.tts_clients[guild_id].disconnect()
                            del self.tts_clients[guild_id]
                            print(f"🔌 Bot TTS déconnecté du serveur {guild_id}")
                    except Exception as e:
                        print(f"Erreur déconnexion TTS: {e}")
                
                # Lancer la déconnexion
                fut = asyncio.run_coroutine_threadsafe(disconnect(), self.bot.loop)
                try:
                    fut.result()
                except Exception as e:
                    print(f"Erreur lors de la déconnexion: {e}")
            
            audio_source = discord.FFmpegPCMAudio(temp_file)
            voice_client.play(audio_source, after=after_playing)
            
            embed = discord.Embed(
                title="🔊 TTS en cours",
                description=f"**Message :** {message[:1000]}",
                color=discord.Color.blue()
            )
            embed.add_field(name="📍 Salon", value=vocal.mention, inline=True)
            embed.add_field(name="🌍 Langue", value=langue.upper(), inline=True)
            
            await interaction.followup.send(embed=embed, ephemeral=True)
        
        except discord.Forbidden:
            await interaction.followup.send(
                "❌ Je n'ai pas la permission de rejoindre ce salon vocal !",
                ephemeral=True
            )
        except Exception as e:
            await interaction.followup.send(
                f"❌ Erreur : {str(e)}",
                ephemeral=True
            )
    
    @app_commands.command(name="tts_disconnect", description="Déconnecte le bot du salon vocal TTS")
    async def tts_disconnect(self, interaction: discord.Interaction):
        """Déconnecte le bot du vocal TTS"""
        
        guild_id = interaction.guild.id
        
        if guild_id not in self.tts_clients:
            return await interaction.response.send_message(
                "❌ Le bot n'est pas connecté à un salon vocal !",
                ephemeral=True
            )
        
        voice_client = self.tts_clients[guild_id]
        
        # Arrêter la lecture
        if voice_client.is_playing():
            voice_client.stop()
        
        # Se déconnecter
        await voice_client.disconnect()
        del self.tts_clients[guild_id]
        
        embed = discord.Embed(
            title="✅ Déconnecté",
            description="Le bot a quitté le salon vocal.",
            color=discord.Color.green()
        )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(TTS(bot))