import discord
from discord import app_commands
from discord.ext import commands
import random
import os
import asyncio
from datetime import datetime, timedelta

# Importer les utilitaires de jeu - méthode compatible
import sys
if os.path.exists('game_utils.py'):
    import game_utils
    check_game_channel = game_utils.check_game_channel
    record_game_result = game_utils.record_game_result
    get_random_word = game_utils.get_random_word
    load_words_from_file = game_utils.load_words_from_file
else:
    # Fallback si game_utils n'existe pas
    async def check_game_channel(interaction, game_name):
        return True, None
    async def record_game_result(*args, **kwargs):
        pass
    async def get_random_word(*args, **kwargs):
        return "PYTHON"
    async def load_words_from_file(*args):
        pass

class Motus(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.parties = {}
        self.max_tentatives = 20
        self.timeout_duration = 300  # 5 minutes en secondes

    def charger_mots(self):
        """Cette fonction est conservée pour compatibilité mais n'est plus utilisée"""
        return []

    def generer_indice(self, mot_secret, proposition):
        """Génère les indices (vert/jaune/rouge) pour une proposition"""
        resultat = [""] * len(proposition)
        mot_temp = list(mot_secret)

        # Premier passage : lettres bien placées (vert)
        for i, lettre in enumerate(proposition):
            if lettre == mot_secret[i]:
                resultat[i] = "🟢"
                mot_temp[i] = None

        # Deuxième passage : lettres mal placées (jaune)
        for i, lettre in enumerate(proposition):
            if resultat[i] == "":
                if lettre in mot_temp:
                    resultat[i] = "🟡"
                    mot_temp[mot_temp.index(lettre)] = None
                else:
                    resultat[i] = "🔴"

        return resultat

    async def timeout_handler(self, channel_id):
        """Gère le timeout de 5 minutes avec mise à jour du timer"""
        start_time = datetime.now()
        partie = self.parties.get(channel_id)
        
        if not partie:
            return
        
        while True:
            await asyncio.sleep(1)  # Mettre à jour toutes les secondes
            
            # Vérifier si la partie existe encore
            partie = self.parties.get(channel_id)
            if not partie:
                return
            
            # Calculer le temps écoulé depuis la dernière tentative
            elapsed = (datetime.now() - partie["last_attempt"]).total_seconds()
            time_left = int(self.timeout_duration - elapsed)
            
            # Si le temps est écoulé
            if time_left <= 0:
                mot_secret = partie["mot"]
                
                embed = discord.Embed(
                    title="⏰ Temps écoulé !",
                    description='\n\n'.join(partie["tentatives"]) if partie["tentatives"] else "Aucune tentative effectuée",
                    color=discord.Color.red()
                )
                embed.add_field(
                    name="❌ Défaite par timeout",
                    value=f"Le mot était : **{mot_secret}**\nVous avez dépassé les 5 minutes !",
                    inline=False
                )
                
                await partie["message"].edit(embed=embed)

                # Enregistrer les défaites
                channel = self.bot.get_channel(channel_id)
                if channel:
                    if partie["autorises"] is None:
                        participants = list(set([msg.author.id async for msg in channel.history(limit=100) 
                                               if not msg.author.bot]))
                    else:
                        participants = list(partie["autorises"])

                    for uid in participants:
                        await record_game_result(
                            guild_id=channel.guild.id,
                            user_id=uid,
                            game_name="motus",
                            result="loss",
                            attempts=len(partie["tentatives"])
                        )

                del self.parties[channel_id]
                return
            
            # Mettre à jour l'affichage du timer
            try:
                minutes_left = time_left // 60
                seconds_left = time_left % 60
                nb_tentatives = len(partie["tentatives"])
                
                embed = discord.Embed(
                    title="🎯 Motus",
                    description='\n\n'.join(partie["tentatives"]) if partie["tentatives"] else f"**Mot à deviner ({len(partie['mot'])} lettres) :**\n{' '.join(['⬛' for _ in partie['mot']])}\n\n💡 Tapez un mot de la bonne longueur !",
                    color=discord.Color.blue()
                )
                embed.add_field(
                    name="📊 Progression",
                    value=f"Tentatives : **{nb_tentatives}**/{self.max_tentatives}",
                    inline=True
                )
                embed.add_field(
                    name="⏰ Temps restant",
                    value=f"**{minutes_left}:{seconds_left:02d}**",
                    inline=True
                )
                embed.set_footer(text="🟢 = Bien placée | 🟡 = Mal placée | 🔴 = Absente • Timer reset à chaque tentative")
                
                await partie["message"].edit(embed=embed)
            except:
                # Si l'édition échoue, continuer quand même
                pass

    @app_commands.command(name="motus", description="Commencer une partie de Motus")
    @app_commands.describe(
        membre="Mentionnez un membre pour jouer à deux",
        all="Si True, permet à tout le monde de jouer"
    )
    async def motus(
        self,
        interaction: discord.Interaction,
        membre: discord.Member = None,
        all: bool = False
    ):
        # Vérifier le salon
        allowed, error = await check_game_channel(interaction, "motus")
        if not allowed:
            return await interaction.response.send_message(error, ephemeral=True)
        
        # Vérifier qu'il n'y a pas déjà une partie en cours
        if interaction.channel_id in self.parties:
            return await interaction.response.send_message(
                "❌ Une partie est déjà en cours dans ce salon !",
                ephemeral=True
            )
        
        # Déterminer le mode de jeu
        if all:
            mode = "all"
            autorises = None
        else:
            mode = "duo" if membre else "solo"
            autorises = {interaction.user.id}
            if membre:
                if membre.bot:
                    return await interaction.response.send_message(
                        "❌ Vous ne pouvez pas jouer avec un bot !",
                        ephemeral=True
                    )
                autorises.add(membre.id)

        # Charger les mots depuis la DB (charger depuis le fichier si première fois)
        await load_words_from_file("json files/liste_francais.txt")
        
        # Récupérer un mot aléatoire
        mot_secret = await get_random_word(min_length=3, max_length=15)
        
        if not mot_secret:
            return await interaction.response.send_message(
                "❌ Aucun mot disponible dans la base de données. Contactez un administrateur.",
                ephemeral=True
            )

        # Créer l'embed de jeu
        embed = discord.Embed(
            title="🎯 Motus",
            description=(
                f"**Mot à deviner ({len(mot_secret)} lettres) :**\n"
                f"{' '.join(['⬛' for _ in mot_secret])}\n\n"
                f"**Mode :** {mode.upper()}\n"
                f"**Tentatives restantes :** {self.max_tentatives}\n\n"
                "💡 Tapez un mot de la bonne longueur dans le chat !"
            ),
            color=discord.Color.blue()
        )
        
        if mode == "duo":
            embed.add_field(
                name="👥 Joueurs",
                value=f"{interaction.user.mention} vs {membre.mention}",
                inline=False
            )
        elif mode == "solo":
            embed.add_field(
                name="👤 Joueur",
                value=interaction.user.mention,
                inline=False
            )
        else:
            embed.add_field(
                name="👥 Mode",
                value="Tout le monde peut jouer !",
                inline=False
            )
        
        embed.set_footer(text="🟢 = Bien placée | 🟡 = Mal placée | 🔴 = Absente")
        
        message = await interaction.channel.send(embed=embed)

        # Enregistrer la partie
        self.parties[interaction.channel_id] = {
            "mot": mot_secret,
            "message": message,
            "tentatives": [],
            "autorises": autorises,
            "mode": mode,
            "lanceur": interaction.user.id,
            "timeout_task": None,
            "last_attempt": datetime.now()
        }
        
        # Lancer le timer de 5 minutes
        timeout_task = asyncio.create_task(self.timeout_handler(interaction.channel_id))
        self.parties[interaction.channel_id]["timeout_task"] = timeout_task

        await interaction.response.send_message(
            f"🎮 Partie de Motus lancée en mode **{mode}** !\n⏰ Vous avez **5 minutes** pour trouver le mot (le timer se reset à chaque tentative).",
            ephemeral=True
        )

    @commands.Cog.listener()
    async def on_message(self, message):
        """Écoute les propositions de mots dans le chat"""
        if message.author.bot:
            return

        partie = self.parties.get(message.channel.id)
        if not partie:
            return

        # Vérifier si le joueur est autorisé
        if partie["autorises"] is not None and message.author.id not in partie["autorises"]:
            return

        mot_secret = partie["mot"]
        proposition = message.content.strip().upper()

        # Vérifier la longueur
        if len(proposition) != len(mot_secret):
            return
        
        # Vérifier que c'est bien des lettres
        if not proposition.isalpha():
            return

        # Supprimer le message pour garder le salon propre
        try:
            await message.delete()
        except:
            pass
        
        # Annuler l'ancien timer
        if partie["timeout_task"]:
            partie["timeout_task"].cancel()

        # Générer les indices
        indices = self.generer_indice(mot_secret, proposition)
        lettres_emoji = " ".join(f":regional_indicator_{c.lower()}:" for c in proposition)
        ligne = f"{lettres_emoji}\n{' '.join(indices)}"

        partie["tentatives"].append(ligne)
        nb_tentatives = len(partie["tentatives"])
        partie["last_attempt"] = datetime.now()
        
        # Relancer le timer de 5 minutes
        timeout_task = asyncio.create_task(self.timeout_handler(message.channel.id))
        partie["timeout_task"] = timeout_task

        # Vérifier la victoire
        if proposition == mot_secret:
            # Annuler le timer
            if partie["timeout_task"]:
                partie["timeout_task"].cancel()
            
            embed = discord.Embed(
                title="🏆 Victoire !",
                description='\n\n'.join(partie["tentatives"]),
                color=discord.Color.green()
            )
            embed.add_field(
                name="✅ Mot trouvé",
                value=f"**{mot_secret}**",
                inline=True
            )
            embed.add_field(
                name="🎯 Tentatives",
                value=f"**{nb_tentatives}**/{self.max_tentatives}",
                inline=True
            )
            embed.add_field(
                name="🎮 Trouvé par",
                value=message.author.mention,
                inline=True
            )
            
            await partie["message"].edit(embed=embed)

            # Enregistrer les résultats dans la base de données
            if partie["autorises"] is None:
                # Mode all : tous les participants gagnent
                participants = list(set([msg.author.id async for msg in message.channel.history(limit=100) 
                                       if not msg.author.bot]))
            else:
                participants = list(partie["autorises"])

            for uid in participants:
                await record_game_result(
                    guild_id=message.guild.id,
                    user_id=uid,
                    game_name="motus",
                    result="win",
                    attempts=nb_tentatives,
                    score=len(mot_secret) * 10  # Score basé sur la longueur
                )

            del self.parties[message.channel.id]
            return

        # Vérifier la défaite
        if nb_tentatives >= self.max_tentatives:
            # Annuler le timer
            if partie["timeout_task"]:
                partie["timeout_task"].cancel()
            
            embed = discord.Embed(
                title="💀 Défaite",
                description='\n\n'.join(partie["tentatives"]),
                color=discord.Color.red()
            )
            embed.add_field(
                name="❌ Mot non trouvé",
                value=f"Le mot était : **{mot_secret}**",
                inline=False
            )
            embed.add_field(
                name="🎯 Tentatives",
                value=f"{self.max_tentatives}/{self.max_tentatives}",
                inline=True
            )
            
            await partie["message"].edit(embed=embed)

            # Enregistrer les défaites
            if partie["autorises"] is None:
                participants = list(set([msg.author.id async for msg in message.channel.history(limit=100) 
                                       if not msg.author.bot]))
            else:
                participants = list(partie["autorises"])

            for uid in participants:
                await record_game_result(
                    guild_id=message.guild.id,
                    user_id=uid,
                    game_name="motus",
                    result="loss",
                    attempts=nb_tentatives
                )

            del self.parties[message.channel.id]
            return

        # Continuer la partie
        # Le timer se met à jour automatiquement toutes les secondes
        embed = discord.Embed(
            title="🎯 Motus",
            description='\n\n'.join(partie["tentatives"]),
            color=discord.Color.blue()
        )
        embed.add_field(
            name="📊 Progression",
            value=f"Tentatives : **{nb_tentatives}**/{self.max_tentatives}",
            inline=True
        )
        embed.add_field(
            name="⏰ Temps",
            value=f"**5:00** (reset)",
            inline=True
        )
        embed.set_footer(text="🟢 = Bien placée | 🟡 = Mal placée | 🔴 = Absente • Timer reset à chaque tentative")
        
        await partie["message"].edit(embed=embed)

async def setup(bot):
    await bot.add_cog(Motus(bot))