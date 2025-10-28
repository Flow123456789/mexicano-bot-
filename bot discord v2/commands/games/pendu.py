import discord
from discord import app_commands
from discord.ext import commands, tasks
import asyncio
from datetime import datetime

# Importer les utilitaires de jeu
import os
if os.path.exists('game_utils.py'):
    import game_utils
    check_game_channel = game_utils.check_game_channel
    record_game_result = game_utils.record_game_result
    get_random_word = game_utils.get_random_word
    load_words_from_file = game_utils.load_words_from_file
else:
    async def check_game_channel(interaction, game_name):
        return True, None
    async def record_game_result(*args, **kwargs):
        pass
    async def get_random_word(*args, **kwargs):
        return "PYTHON"
    async def load_words_from_file(*args):
        pass

PENDU_PICS = [
    """
       +-------+
       |
       |
       |
       |
       |
    ==============
    """,
    """
       +-------+
       |       |
       |       O
       |
       |
       |
    ==============
    """,
    """
       +-------+
       |       |
       |       O
       |       |
       |
       |
    ==============
    """,
    """
       +-------+
       |       |
       |       O
       |      -|
       |
       |
    ==============
    """,
    """
       +-------+
       |       |
       |       O
       |      -|-
       |
       |
    ==============
    """,
    """
       +-------+
       |       |
       |       O
       |      -|-
       |      |
       |
    ==============
    """,
    """
       +-------+
       |       |
       |       O
       |      -|-
       |      | |
       |
    ==============
    """
]

class Pendu(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.parties = {}
        self.timeout_duration = 180  # 3 minutes

    def format_display_word(self, word, guesses):
        """Formate l'affichage du mot avec les lettres trouvées"""
        return " ".join([l.upper() if l in guesses else "_" for l in word])

    def build_embed(self, game):
        """Construit l'embed du jeu"""
        word_display = self.format_display_word(game["word"], game["guessed"])
        hangman = PENDU_PICS[len(game["wrong"])]
        temps_restant = game["temps"]
        
        embed = discord.Embed(
            title="🎮 Jeu du Pendu",
            color=discord.Color.purple()
        )
        embed.description = f"```{hangman}```\n**Mot :** `{word_display}`\n\n❌ **Lettres incorrectes :** `{', '.join([l.upper() for l in game['wrong']]) or 'Aucune'}`"
        embed.add_field(name="⏱️ Temps restant", value=f"**{temps_restant}s**", inline=True)
        embed.add_field(name="🎯 Essais restants", value=f"**{6 - len(game['wrong'])}**/6", inline=True)
        
        if game.get("mode") == "multi":
            joueurs_text = " vs ".join([j.mention for j in game["joueurs"]])
            embed.add_field(name="👥 Joueurs", value=joueurs_text, inline=False)
        else:
            embed.add_field(name="👤 Joueur", value=game["joueurs"][0].mention, inline=False)
        
        embed.set_footer(text="Tapez une lettre ou le mot complet • ❌ pour annuler")
        return embed

    async def timeout_handler(self, channel_id):
        """Gère le timeout avec mise à jour du timer"""
        partie = self.parties.get(channel_id)
        
        if not partie:
            return
        
        while True:
            await asyncio.sleep(1)  # Mise à jour chaque seconde
            
            partie = self.parties.get(channel_id)
            if not partie or partie.get("annulee", False):
                return
            
            # Calculer le temps écoulé
            elapsed = (datetime.now() - partie["last_attempt"]).total_seconds()
            time_left = int(self.timeout_duration - elapsed)
            partie["temps"] = time_left
            
            # Si le temps est écoulé
            if time_left <= 0:
                mot_secret = partie["word"]
                hangman_final = PENDU_PICS[-1]
                
                embed = discord.Embed(
                    title="💀 DÉFAITE - Temps écoulé !",
                    description=f"```{hangman_final}```\n\n❌ **Le mot était : {mot_secret.upper()}**",
                    color=discord.Color.red()
                )
                
                if partie["mode"] == "multi":
                    joueurs_text = " et ".join([j.mention for j in partie["joueurs"]])
                    embed.add_field(name="💀 Perdants", value=joueurs_text, inline=False)
                else:
                    embed.add_field(name="💀 Perdant", value=partie["joueurs"][0].mention, inline=False)
                
                embed.add_field(name="🎯 Erreurs", value=f"{len(partie['wrong'])}/6", inline=True)
                embed.add_field(name="📝 Lettres trouvées", value=f"{len(partie['guessed'])}/{len(mot_secret)}", inline=True)
                
                await partie["message"].edit(embed=embed)
                
                # Enregistrer les défaites
                channel = self.bot.get_channel(channel_id)
                if channel:
                    for joueur in partie["joueurs"]:
                        await record_game_result(
                            guild_id=channel.guild.id,
                            user_id=joueur.id,
                            game_name="pendu",
                            result="loss",
                            attempts=len(partie["wrong"])
                        )
                
                del self.parties[channel_id]
                return
            
            # Mettre à jour l'affichage
            try:
                embed = self.build_embed(partie)
                await partie["message"].edit(embed=embed)
            except:
                pass

    @app_commands.command(name="pendu", description="Jouer au Pendu")
    @app_commands.describe(
        adversaire="Joueur à défier (mode coopératif)"
    )
    async def pendu(
        self,
        interaction: discord.Interaction,
        adversaire: discord.Member = None
    ):
        # Vérifier le salon
        allowed, error = await check_game_channel(interaction, "pendu")
        if not allowed:
            return await interaction.response.send_message(error, ephemeral=True)
        
        # Vérifier qu'il n'y a pas déjà une partie en cours
        if interaction.channel_id in self.parties:
            return await interaction.response.send_message(
                "❌ Une partie est déjà en cours dans ce salon !",
                ephemeral=True
            )
        
        # Mode multi (coopératif)
        if adversaire:
            if adversaire.bot:
                return await interaction.response.send_message(
                    "❌ Vous ne pouvez pas jouer avec un bot !",
                    ephemeral=True
                )
            if adversaire.id == interaction.user.id:
                return await interaction.response.send_message(
                    "❌ Vous ne pouvez pas jouer avec vous-même !",
                    ephemeral=True
                )
            
            # Créer l'invitation
            view = InvitationPenduView(self, interaction.user, adversaire, interaction.channel)
            
            try:
                embed = discord.Embed(
                    title="🎮 Invitation Pendu (Coopératif)",
                    description=f"{interaction.user.mention} vous invite à jouer au Pendu en coopération !",
                    color=discord.Color.purple()
                )
                embed.add_field(name="Salon", value=interaction.channel.mention, inline=False)
                embed.set_footer(text="Vous avez 60 secondes pour accepter")
                
                dm_message = await adversaire.send(embed=embed, view=view)
                
                await interaction.response.send_message(
                    f"✅ Invitation envoyée à {adversaire.mention} en DM !",
                    ephemeral=True
                )
                
                # Timeout de 60 secondes
                await asyncio.sleep(60)
                if dm_message.id in getattr(self, 'invitations', {}):
                    del self.invitations[dm_message.id]
                    embed.description = "❌ L'invitation a expiré."
                    embed.color = discord.Color.red()
                    try:
                        await dm_message.edit(embed=embed, view=None)
                    except:
                        pass
            
            except discord.Forbidden:
                return await interaction.response.send_message(
                    f"❌ Je ne peux pas envoyer de DM à {adversaire.mention}.",
                    ephemeral=True
                )
        
        # Mode solo
        else:
            # Répondre immédiatement à Discord
            await interaction.response.defer()
            await self.demarrer_partie(interaction, [interaction.user])
    
    async def demarrer_partie(self, interaction: discord.Interaction, joueurs: list):
        """Démarre une partie de pendu"""
        # Répondre immédiatement à Discord
        if hasattr(interaction, 'response') and not interaction.response.is_done():
            await interaction.response.defer()
        
        # Charger les mots depuis la DB
        await load_words_from_file("json files/liste_francais.txt")
        
        # Récupérer un mot aléatoire
        mot_secret = await get_random_word(min_length=5, max_length=15)
        
        if not mot_secret:
            if hasattr(interaction, 'followup'):
                return await interaction.followup.send(
                    "❌ Aucun mot disponible dans la base de données.",
                    ephemeral=True
                )
            else:
                return await interaction.channel.send("❌ Aucun mot disponible.")
        
        mot_secret = mot_secret.lower()
        
        # Créer la partie
        game = {
            "word": mot_secret,
            "guessed": set(mot_secret[0]),  # Première lettre révélée
            "wrong": [],
            "joueurs": joueurs,
            "mode": "multi" if len(joueurs) > 1 else "solo",
            "temps": self.timeout_duration,
            "last_attempt": datetime.now(),
            "timeout_task": None,
            "annulee": False
        }
        
        embed = self.build_embed(game)
        
        if hasattr(interaction, 'followup'):
            message = await interaction.followup.send(embed=embed)
        else:
            message = await interaction.channel.send(embed=embed)
        
        await message.add_reaction("❌")
        game["message"] = message
        
        self.parties[interaction.channel_id] = game
        
        # Lancer le timer
        timeout_task = asyncio.create_task(self.timeout_handler(interaction.channel_id))
        game["timeout_task"] = timeout_task

    @commands.Cog.listener()
    async def on_message(self, message):
        """Écoute les propositions de lettres/mots"""
        if message.author.bot:
            return
        
        partie = self.parties.get(message.channel.id)
        if not partie or partie.get("annulee", False):
            return
        
        # Vérifier que c'est un des joueurs
        if message.author not in partie["joueurs"]:
            return
        
        proposition = message.content.strip().lower()
        
        # Vérifier que c'est bien alphabétique
        if not proposition.isalpha():
            return
        
        # Supprimer le message
        try:
            await message.delete()
        except:
            pass
        
        # Reset le timer
        if partie["timeout_task"]:
            partie["timeout_task"].cancel()
        partie["last_attempt"] = datetime.now()
        partie["temps"] = self.timeout_duration
        
        # Cas 1 : Tentative de mot complet
        if len(proposition) > 1:
            if proposition == partie["word"]:
                # VICTOIRE !
                if partie["timeout_task"]:
                    partie["timeout_task"].cancel()
                
                embed = discord.Embed(
                    title="🏆 VICTOIRE !",
                    description=f"✅ **Le mot était bien : {partie['word'].upper()}**",
                    color=discord.Color.gold()
                )
                
                if partie["mode"] == "multi":
                    joueurs_text = " et ".join([j.mention for j in partie["joueurs"]])
                    embed.add_field(name="🎉 Gagnants", value=joueurs_text, inline=False)
                else:
                    embed.add_field(name="🎉 Gagnant", value=partie["joueurs"][0].mention, inline=False)
                
                embed.add_field(name="🎯 Erreurs", value=f"{len(partie['wrong'])}/6", inline=True)
                embed.add_field(name="📝 Lettres trouvées", value=f"{len(partie['guessed'])}/{len(partie['word'])}", inline=True)
                
                await partie["message"].edit(embed=embed)
                
                # Supprimer la partie APRÈS l'édition du message
                channel_id = message.channel.id
                
                # Enregistrer les stats
                for joueur in partie["joueurs"]:
                    await record_game_result(
                        guild_id=message.guild.id,
                        user_id=joueur.id,
                        game_name="pendu",
                        result="win",
                        attempts=len(partie["wrong"]),
                        score=len(partie["word"]) * 10 - len(partie["wrong"]) * 5
                    )
                
                del self.parties[channel_id]
                return
            else:
                # Mauvais mot = erreur
                partie["wrong"].append(proposition)
        
        # Cas 2 : Une seule lettre
        else:
            letter = proposition
            
            # Ignorer si déjà proposée
            if letter in partie["guessed"] or letter in partie["wrong"]:
                timeout_task = asyncio.create_task(self.timeout_handler(message.channel.id))
                partie["timeout_task"] = timeout_task
                return
            
            # Vérifier si la lettre est dans le mot
            if letter in partie["word"]:
                partie["guessed"].add(letter)
            else:
                partie["wrong"].append(letter)
        
        # Vérifier la victoire
        if all(l in partie["guessed"] for l in partie["word"]):
            if partie["timeout_task"]:
                partie["timeout_task"].cancel()
            
            embed = discord.Embed(
                title="🏆 VICTOIRE !",
                description=f"✅ **Le mot était : {partie['word'].upper()}**",
                color=discord.Color.gold()
            )
            
            if partie["mode"] == "multi":
                joueurs_text = " et ".join([j.mention for j in partie["joueurs"]])
                embed.add_field(name="🎉 Gagnants", value=joueurs_text, inline=False)
            else:
                embed.add_field(name="🎉 Gagnant", value=partie["joueurs"][0].mention, inline=False)
            
            embed.add_field(name="🎯 Erreurs", value=f"{len(partie['wrong'])}/6", inline=True)
            embed.add_field(name="📝 Lettres trouvées", value=f"{len(partie['guessed'])}/{len(partie['word'])}", inline=True)
            
            await partie["message"].edit(embed=embed)
            
            # Supprimer la partie APRÈS l'édition du message
            channel_id = message.channel.id
            
            # Enregistrer les stats
            for joueur in partie["joueurs"]:
                await record_game_result(
                    guild_id=message.guild.id,
                    user_id=joueur.id,
                    game_name="pendu",
                    result="win",
                    attempts=len(partie["wrong"]),
                    score=len(partie["word"]) * 10 - len(partie["wrong"]) * 5
                )
            
            del self.parties[channel_id]
            return
        
        # Vérifier la défaite
        if len(partie["wrong"]) >= 6:
            if partie["timeout_task"]:
                partie["timeout_task"].cancel()
            
            hangman_final = PENDU_PICS[-1]
            
            embed = discord.Embed(
                title="💀 DÉFAITE - Pendu complet !",
                description=f"```{hangman_final}```\n\n❌ **Le mot était : {partie['word'].upper()}**",
                color=discord.Color.red()
            )
            
            if partie["mode"] == "multi":
                joueurs_text = " et ".join([j.mention for j in partie["joueurs"]])
                embed.add_field(name="💀 Perdants", value=joueurs_text, inline=False)
            else:
                embed.add_field(name="💀 Perdant", value=partie["joueurs"][0].mention, inline=False)
            
            embed.add_field(name="🎯 Erreurs", value=f"6/6", inline=True)
            embed.add_field(name="📝 Lettres trouvées", value=f"{len(partie['guessed'])}/{len(partie['word'])}", inline=True)
            
            await partie["message"].edit(embed=embed)
            
            # Enregistrer les stats
            for joueur in partie["joueurs"]:
                await record_game_result(
                    guild_id=message.guild.id,
                    user_id=joueur.id,
                    game_name="pendu",
                    result="loss",
                    attempts=len(partie["wrong"])
                )
            
            del self.parties[message.channel.id]
            return
        
        # Continuer la partie
        timeout_task = asyncio.create_task(self.timeout_handler(message.channel.id))
        partie["timeout_task"] = timeout_task
        
        embed = self.build_embed(partie)
        await partie["message"].edit(embed=embed)

    @commands.Cog.listener()
    async def on_reaction_add(self, reaction, user):
        """Gère l'annulation de partie"""
        if user.bot or str(reaction.emoji) != "❌":
            return
        
        partie = self.parties.get(reaction.message.channel.id)
        if not partie or reaction.message.id != partie["message"].id:
            return
        if partie.get("annulee", False):
            return
        
        # Vérifier que c'est un des joueurs
        if user not in partie["joueurs"]:
            return
        
        partie["annulee"] = True
        
        if partie["timeout_task"]:
            partie["timeout_task"].cancel()
        
        embed = discord.Embed(
            title="❌ Partie annulée",
            description="La partie a été annulée.",
            color=discord.Color.greyple()
        )
        await reaction.message.edit(embed=embed)
        
        del self.parties[reaction.message.channel.id]

class InvitationPenduView(discord.ui.View):
    def __init__(self, cog, inviteur, invite, channel):
        super().__init__(timeout=60)
        self.cog = cog
        self.inviteur = inviteur
        self.invite = invite
        self.channel = channel
    
    @discord.ui.button(label="✅ Accepter", style=discord.ButtonStyle.green)
    async def accepter(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.invite.id:
            return await interaction.response.send_message("❌ Cette invitation n'est pas pour vous !", ephemeral=True)
        
        await interaction.response.defer()
        
        for item in self.children:
            item.disabled = True
        
        embed = discord.Embed(
            title="✅ Invitation acceptée !",
            description=f"Rendez-vous dans {self.channel.mention} pour jouer !",
            color=discord.Color.green()
        )
        await interaction.message.edit(embed=embed, view=self)
        
        # Démarrer la partie (création d'une fausse interaction pour le channel)
        class FakeInteraction:
            def __init__(self, channel, user):
                self.channel = channel
                self.channel_id = channel.id
                self.user = user
                self.guild = channel.guild
        
        fake_interaction = FakeInteraction(self.channel, self.inviteur)
        await self.cog.demarrer_partie(fake_interaction, [self.inviteur, self.invite])
    
    @discord.ui.button(label="❌ Refuser", style=discord.ButtonStyle.red)
    async def refuser(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.invite.id:
            return await interaction.response.send_message("❌ Cette invitation n'est pas pour vous !", ephemeral=True)
        
        await interaction.response.defer()
        
        for item in self.children:
            item.disabled = True
        
        embed = discord.Embed(
            title="❌ Invitation refusée",
            description="Vous avez refusé l'invitation.",
            color=discord.Color.red()
        )
        await interaction.message.edit(embed=embed, view=self)
        
        try:
            await self.inviteur.send(f"❌ {self.invite.mention} a refusé votre invitation au Pendu.")
        except:
            pass

async def setup(bot):
    await bot.add_cog(Pendu(bot))