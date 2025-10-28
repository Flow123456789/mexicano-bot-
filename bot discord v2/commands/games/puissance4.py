import discord
from discord import app_commands
from discord.ext import commands, tasks
import asyncio
import random
from typing import List, Optional
from datetime import datetime, timedelta

# Importer les utilitaires de jeu
import os
if os.path.exists('game_utils.py'):
    import game_utils
    check_game_channel = game_utils.check_game_channel
    record_game_result = game_utils.record_game_result
else:
    async def check_game_channel(interaction, game_name):
        return True, None
    async def record_game_result(*args, **kwargs):
        pass

class Puissance4(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.parties = {}
        self.invitations = {}
        self.couleurs_disponibles = {
            "🔴": "R",
            "🔵": "B", 
            "🟡": "J",
            "🟢": "G",
            "🟣": "P",
            "🟤": "M"
        }
        self.couleurs_noms = {
            "R": "🔴 Rouge",
            "B": "🔵 Bleu",
            "J": "🟡 Jaune",
            "G": "🟢 Vert",
            "P": "🟣 Violet",
            "M": "🟤 Marron"
        }

    def generer_grille(self) -> List[List[str]]:
        return [["" for _ in range(7)] for _ in range(6)]

    def generer_affichage(self, grille: List[List[str]]) -> str:
        emojis_colonnes = "1️⃣2️⃣3️⃣4️⃣5️⃣6️⃣7️⃣"
        affichage = emojis_colonnes + "\n"
        for ligne in grille:
            for case in ligne:
                emoji = "⚫"
                for emoji_couleur, code in self.couleurs_disponibles.items():
                    if case == code:
                        emoji = emoji_couleur
                        break
                if case == "V":  # Pions gagnants
                    emoji = "🟣"
                affichage += emoji
            affichage += "\n"
        return affichage

    def placer_pion(self, grille, colonne, symbole) -> bool:
        for ligne in reversed(grille):
            if ligne[colonne] == "":
                ligne[colonne] = symbole
                return True
        return False

    def verif_victoire(self, grille, symbole) -> Optional[List[tuple]]:
        for row in range(6):
            for col in range(7):
                if col <= 3 and all(grille[row][col + i] == symbole for i in range(4)):
                    return [(row, col + i) for i in range(4)]
                if row <= 2 and all(grille[row + i][col] == symbole for i in range(4)):
                    return [(row + i, col) for i in range(4)]
                if col <= 3 and row <= 2 and all(grille[row + i][col + i] == symbole for i in range(4)):
                    return [(row + i, col + i) for i in range(4)]
                if col >= 3 and row <= 2 and all(grille[row + i][col - i] == symbole for i in range(4)):
                    return [(row + i, col - i) for i in range(4)]
        return None

    def grille_pleine(self, grille) -> bool:
        return all(grille[0][col] != "" for col in range(7))

    def coup_gagnant(self, grille, symbole) -> Optional[int]:
        for col in range(7):
            temp = [row.copy() for row in grille]
            if self.placer_pion(temp, col, symbole):
                if self.verif_victoire(temp, symbole):
                    return col
        return None

    def evaluer_position(self, grille, symbole) -> int:
        """Évalue la position pour l'IA difficile"""
        score = 0
        symbole_adversaire = None
        
        # Trouver le symbole adversaire
        for s in set(self.couleurs_disponibles.values()):
            if s != symbole and any(s in row for row in grille):
                symbole_adversaire = s
                break
        
        # Centre = meilleur
        centre = [grille[row][3] for row in range(6)]
        score += centre.count(symbole) * 3
        
        return score

    def minimax(self, grille, profondeur, alpha, beta, maximiser, symbole, symbole_adversaire):
        """Algorithme minimax pour IA difficile"""
        colonnes_valides = [i for i in range(7) if grille[0][i] == ""]
        
        if profondeur == 0 or not colonnes_valides:
            return None, self.evaluer_position(grille, symbole)
        
        if self.verif_victoire(grille, symbole):
            return None, 10000
        if self.verif_victoire(grille, symbole_adversaire):
            return None, -10000
        
        if maximiser:
            valeur = -float('inf')
            meilleur_col = random.choice(colonnes_valides)
            for col in colonnes_valides:
                temp = [row.copy() for row in grille]
                self.placer_pion(temp, col, symbole)
                _, score = self.minimax(temp, profondeur - 1, alpha, beta, False, symbole, symbole_adversaire)
                if score > valeur:
                    valeur = score
                    meilleur_col = col
                alpha = max(alpha, valeur)
                if alpha >= beta:
                    break
            return meilleur_col, valeur
        else:
            valeur = float('inf')
            meilleur_col = random.choice(colonnes_valides)
            for col in colonnes_valides:
                temp = [row.copy() for row in grille]
                self.placer_pion(temp, col, symbole_adversaire)
                _, score = self.minimax(temp, profondeur - 1, alpha, beta, True, symbole, symbole_adversaire)
                if score < valeur:
                    valeur = score
                    meilleur_col = col
                beta = min(beta, valeur)
                if alpha >= beta:
                    break
            return meilleur_col, valeur

    def choix_bot(self, grille, symbole_bot, symbole_joueur, difficulte) -> int:
        colonnes_valides = [i for i in range(7) if grille[0][i] == ""]
        
        if difficulte == "difficile":
            # Minimax avec profondeur 4
            col, _ = self.minimax(grille, 4, -float('inf'), float('inf'), True, symbole_bot, symbole_joueur)
            return col if col is not None else random.choice(colonnes_valides)
        
        elif difficulte == "moyen":
            # 70% de chance de bloquer/gagner
            if random.random() < 0.7:
                gagnant = self.coup_gagnant(grille, symbole_bot)
                if gagnant is not None:
                    return gagnant
                bloquer = self.coup_gagnant(grille, symbole_joueur)
                if bloquer is not None:
                    return bloquer
            # Sinon, priorité centre
            priorite = [3, 2, 4, 1, 5, 0, 6]
            for col in priorite:
                if col in colonnes_valides:
                    return col
        
        else:  # facile
            # 40% de chance d'essayer de gagner
            if random.random() < 0.4:
                gagnant = self.coup_gagnant(grille, symbole_bot)
                if gagnant is not None:
                    return gagnant
            # Sinon aléatoire
            return random.choice(colonnes_valides)

    async def bot_joue(self, channel: discord.TextChannel):
        partie = self.parties.get(channel.id)
        if not partie or partie.get("annulee", False):
            return

        await asyncio.sleep(1)  # Petit délai pour le réalisme

        grille = partie["grille"]
        message = partie["message"]
        joueur_actuel, symbole_bot = partie["joueurs"][partie["actuel"]]
        
        # Trouver le symbole du joueur
        autre_index = 1 - partie["actuel"]
        _, symbole_joueur = partie["joueurs"][autre_index]

        col = self.choix_bot(grille, symbole_bot, symbole_joueur, partie.get("difficulte", "moyen"))
        self.placer_pion(grille, col, symbole_bot)

        # Vérifier victoire
        gagnant = self.verif_victoire(grille, symbole_bot)
        if gagnant:
            for r, c in gagnant:
                grille[r][c] = "V"
            
            joueur_humain = partie["joueurs"][autre_index][0]
            
            embed = discord.Embed(
                title="💀 Défaite !",
                description=self.generer_affichage(grille),
                color=discord.Color.red()
            )
            embed.add_field(name="🤖 Le bot a gagné !", value=f"Couleur gagnante : {self.couleurs_noms[symbole_bot]}", inline=False)
            embed.add_field(name="Perdant", value=joueur_humain.mention, inline=True)
            embed.add_field(name="Difficulté", value=partie.get("difficulte", "moyen").capitalize(), inline=True)
            await message.edit(embed=embed)
            
            # Enregistrer les stats
            await record_game_result(
                guild_id=channel.guild.id,
                user_id=joueur_humain.id,
                game_name="puissance4",
                result="loss",
                score=0
            )
            
            del self.parties[channel.id]
            return
        
        # Vérifier égalité
        if self.grille_pleine(grille):
            embed = discord.Embed(
                title="🤝 Match nul !",
                description=self.generer_affichage(grille),
                color=discord.Color.orange()
            )
            await message.edit(embed=embed)
            
            # Enregistrer égalité
            joueur_humain = partie["joueurs"][autre_index][0]
            await record_game_result(
                guild_id=channel.guild.id,
                user_id=joueur_humain.id,
                game_name="puissance4",
                result="draw",
                score=5
            )
            
            del self.parties[channel.id]
            return

        # Changer de tour
        partie["actuel"] = autre_index
        partie["temps"] = 30
        await self.maj_interface(channel)

    async def maj_interface(self, channel: discord.TextChannel):
        partie = self.parties.get(channel.id)
        if not partie or partie.get("annulee", False):
            return

        grille = partie["grille"]
        message = partie["message"]
        joueur, symbole = partie["joueurs"][partie["actuel"]]
        chrono = partie["temps"]
        affichage = self.generer_affichage(grille)
        
        couleur_nom = self.couleurs_noms[symbole]
        description = f"{affichage}\n\n**Tour de {joueur.mention}** ({couleur_nom})\n⏱️ **{chrono}s** restantes"

        embed = discord.Embed(
            title="🎮 Puissance 4",
            description=description,
            color=discord.Color.blue()
        )
        embed.set_footer(text="Tapez un chiffre de 1 à 7 pour jouer • ❌ pour annuler")
        
        try:
            await message.edit(embed=embed)
        except:
            pass

    @tasks.loop(seconds=1)
    async def timer(self):
        for channel_id in list(self.parties.keys()):
            partie = self.parties.get(channel_id)
            if not partie or partie.get("annulee", False):
                continue
            
            # Ne pas décompter si en attente de choix de couleur
            if partie.get("en_attente_couleur", False):
                continue

            partie["temps"] -= 1
            
            if partie["temps"] <= 0:
                # Timeout = l'autre joueur gagne
                channel = self.bot.get_channel(channel_id)
                if not channel:
                    del self.parties[channel_id]
                    continue
                
                joueur_timeout, symbole_timeout = partie["joueurs"][partie["actuel"]]
                autre_index = 1 - partie["actuel"]
                joueur_gagnant, symbole_gagnant = partie["joueurs"][autre_index]
                
                embed = discord.Embed(
                    title="⏰ Temps écoulé !",
                    description=f"{joueur_gagnant.mention} remporte la partie par timeout !",
                    color=discord.Color.gold()
                )
                await partie["message"].edit(embed=embed)
                
                # Enregistrer les stats
                if partie["mode"] == "multi":
                    await record_game_result(
                        guild_id=channel.guild.id,
                        user_id=joueur_gagnant.id,
                        game_name="puissance4",
                        result="win",
                        score=10
                    )
                    await record_game_result(
                        guild_id=channel.guild.id,
                        user_id=joueur_timeout.id,
                        game_name="puissance4",
                        result="loss",
                        score=0
                    )
                else:  # solo
                    if joueur_timeout != self.bot.user:
                        await record_game_result(
                            guild_id=channel.guild.id,
                            user_id=joueur_timeout.id,
                            game_name="puissance4",
                            result="loss",
                            score=0
                        )
                
                del self.parties[channel_id]
            else:
                channel = self.bot.get_channel(channel_id)
                if channel:
                    await self.maj_interface(channel)

    @app_commands.command(name="puissance4", description="Jouer au Puissance 4")
    @app_commands.describe(
        difficulte="Difficulté contre le bot (solo)",
        adversaire="Joueur à défier (multi)"
    )
    @app_commands.choices(difficulte=[
        app_commands.Choice(name="Facile", value="facile"),
        app_commands.Choice(name="Moyen", value="moyen"),
        app_commands.Choice(name="Difficile", value="difficile")
    ])
    async def puissance4(
        self,
        interaction: discord.Interaction,
        difficulte: app_commands.Choice[str] = None,
        adversaire: discord.Member = None
    ):
        # Vérifier le salon
        allowed, error = await check_game_channel(interaction, "puissance4")
        if not allowed:
            return await interaction.response.send_message(error, ephemeral=True)
        
        # Vérifier qu'il n'y a pas déjà une partie en cours
        if interaction.channel_id in self.parties:
            return await interaction.response.send_message(
                "❌ Une partie est déjà en cours dans ce salon !",
                ephemeral=True
            )
        
        # Mode multi
        if adversaire:
            if adversaire.bot:
                return await interaction.response.send_message(
                    "❌ Vous ne pouvez pas jouer contre un bot !",
                    ephemeral=True
                )
            if adversaire.id == interaction.user.id:
                return await interaction.response.send_message(
                    "❌ Vous ne pouvez pas jouer contre vous-même !",
                    ephemeral=True
                )
            
            # Créer l'invitation
            view = InvitationView(self, interaction.user, adversaire, interaction.channel)
            
            try:
                embed = discord.Embed(
                    title="🎮 Invitation Puissance 4",
                    description=f"{interaction.user.mention} vous invite à jouer au Puissance 4 !",
                    color=discord.Color.blue()
                )
                embed.add_field(name="Salon", value=interaction.channel.mention, inline=False)
                embed.set_footer(text="Vous avez 60 secondes pour accepter")
                
                dm_message = await adversaire.send(embed=embed, view=view)
                
                self.invitations[dm_message.id] = {
                    "inviteur": interaction.user,
                    "invite": adversaire,
                    "channel": interaction.channel,
                    "timestamp": datetime.now()
                }
                
                await interaction.response.send_message(
                    f"✅ Invitation envoyée à {adversaire.mention} en DM !",
                    ephemeral=True
                )
                
                # Timeout de 60 secondes
                await asyncio.sleep(60)
                if dm_message.id in self.invitations:
                    del self.invitations[dm_message.id]
                    embed.description = "❌ L'invitation a expiré."
                    embed.color = discord.Color.red()
                    try:
                        await dm_message.edit(embed=embed, view=None)
                    except:
                        pass
            
            except discord.Forbidden:
                return await interaction.response.send_message(
                    f"❌ Je ne peux pas envoyer de DM à {adversaire.mention}. Vérifiez leurs paramètres de confidentialité.",
                    ephemeral=True
                )
        
        # Mode solo
        else:
            if not difficulte:
                difficulte_value = "moyen"
            else:
                difficulte_value = difficulte.value
            
            await self.demarrer_partie_solo(interaction, difficulte_value)
    
    async def demarrer_partie_solo(self, interaction: discord.Interaction, difficulte: str):
        """Démarre une partie solo contre le bot"""
        grille = self.generer_grille()
        
        embed = discord.Embed(
            title="🎮 Puissance 4 - Choix de couleur",
            description="Choisissez votre couleur en cliquant sur une réaction !\n\n⏱️ 30 secondes",
            color=discord.Color.blue()
        )
        embed.set_footer(text=f"Difficulté : {difficulte.capitalize()}")
        
        message = await interaction.channel.send(embed=embed)
        await interaction.response.send_message("🎲 Partie lancée !", ephemeral=True)
        
        # Ajouter les réactions de couleur
        for emoji in self.couleurs_disponibles.keys():
            await message.add_reaction(emoji)
        
        # Attendre le choix (30 secondes)
        def check(reaction, user):
            return (user.id == interaction.user.id and 
                    str(reaction.emoji) in self.couleurs_disponibles and
                    reaction.message.id == message.id)
        
        try:
            reaction, user = await self.bot.wait_for('reaction_add', timeout=30.0, check=check)
            couleur_joueur = self.couleurs_disponibles[str(reaction.emoji)]
        except asyncio.TimeoutError:
            # Couleur aléatoire
            couleur_joueur = random.choice(list(self.couleurs_disponibles.values()))
        
        # Couleur bot (différente du joueur)
        couleurs_restantes = [c for c in self.couleurs_disponibles.values() if c != couleur_joueur]
        couleur_bot = random.choice(couleurs_restantes)
        
        # Qui commence ? Aléatoire
        ordre = [(interaction.user, couleur_joueur), (self.bot.user, couleur_bot)]
        random.shuffle(ordre)
        
        # Créer la partie
        embed = discord.Embed(
            title="🎮 Puissance 4",
            description=f"{self.generer_affichage(grille)}\n\n**Tour de {ordre[0][0].mention}** ({self.couleurs_noms[ordre[0][1]]})\n⏱️ **30s**",
            color=discord.Color.blue()
        )
        embed.add_field(name="Joueur", value=f"{interaction.user.mention} - {self.couleurs_noms[couleur_joueur]}", inline=True)
        embed.add_field(name="Bot", value=f"{self.bot.user.mention} - {self.couleurs_noms[couleur_bot]}", inline=True)
        embed.set_footer(text="Tapez un chiffre de 1 à 7 pour jouer • ❌ pour annuler")
        
        await message.edit(embed=embed)
        await message.clear_reactions()
        await message.add_reaction("❌")
        
        self.parties[interaction.channel_id] = {
            "grille": grille,
            "joueurs": ordre,
            "actuel": 0,
            "message": message,
            "temps": 30,
            "annulee": False,
            "mode": "solo",
            "difficulte": difficulte,
            "en_attente_couleur": False
        }
        
        if not self.timer.is_running():
            self.timer.start()
        
        # Si le bot commence
        if ordre[0][0] == self.bot.user:
            await self.bot_joue(interaction.channel)
    
    async def demarrer_partie_multi(self, channel: discord.TextChannel, joueur1: discord.Member, joueur2: discord.Member):
        """Démarre une partie multijoueur"""
        grille = self.generer_grille()
        
        embed = discord.Embed(
            title="🎮 Puissance 4 - Choix des couleurs",
            description=f"{joueur1.mention} et {joueur2.mention}, choisissez vos couleurs !\n\n⏱️ 30 secondes chacun",
            color=discord.Color.blue()
        )
        
        message = await channel.send(embed=embed)
        
        # Ajouter les réactions
        for emoji in self.couleurs_disponibles.keys():
            await message.add_reaction(emoji)
        
        couleurs_choisies = {}
        
        # Joueur 1 choisit
        def check1(reaction, user):
            return (user.id == joueur1.id and 
                    str(reaction.emoji) in self.couleurs_disponibles and
                    reaction.message.id == message.id)
        
        try:
            reaction, _ = await self.bot.wait_for('reaction_add', timeout=30.0, check=check1)
            couleurs_choisies[joueur1.id] = self.couleurs_disponibles[str(reaction.emoji)]
        except asyncio.TimeoutError:
            couleurs_choisies[joueur1.id] = random.choice(list(self.couleurs_disponibles.values()))
        
        # Joueur 2 choisit (différente de joueur 1)
        couleurs_restantes = [c for c in self.couleurs_disponibles.values() if c != couleurs_choisies[joueur1.id]]
        
        def check2(reaction, user):
            emoji_code = self.couleurs_disponibles.get(str(reaction.emoji))
            return (user.id == joueur2.id and 
                    emoji_code in couleurs_restantes and
                    reaction.message.id == message.id)
        
        try:
            reaction, _ = await self.bot.wait_for('reaction_add', timeout=30.0, check=check2)
            couleurs_choisies[joueur2.id] = self.couleurs_disponibles[str(reaction.emoji)]
        except asyncio.TimeoutError:
            couleurs_choisies[joueur2.id] = random.choice(couleurs_restantes)
        
        # Ordre aléatoire
        ordre = [(joueur1, couleurs_choisies[joueur1.id]), (joueur2, couleurs_choisies[joueur2.id])]
        random.shuffle(ordre)
        
        # Démarrer la partie
        embed = discord.Embed(
            title="🎮 Puissance 4",
            description=f"{self.generer_affichage(grille)}\n\n**Tour de {ordre[0][0].mention}** ({self.couleurs_noms[ordre[0][1]]})\n⏱️ **30s**",
            color=discord.Color.blue()
        )
        embed.add_field(name="Joueur 1", value=f"{joueur1.mention} - {self.couleurs_noms[couleurs_choisies[joueur1.id]]}", inline=True)
        embed.add_field(name="Joueur 2", value=f"{joueur2.mention} - {self.couleurs_noms[couleurs_choisies[joueur2.id]]}", inline=True)
        embed.set_footer(text="Tapez un chiffre de 1 à 7 pour jouer • ❌ pour annuler")
        
        await message.edit(embed=embed)
        await message.clear_reactions()
        await message.add_reaction("❌")
        
        self.parties[channel.id] = {
            "grille": grille,
            "joueurs": ordre,
            "actuel": 0,
            "message": message,
            "temps": 30,
            "annulee": False,
            "mode": "multi",
            "en_attente_couleur": False
        }
        
        if not self.timer.is_running():
            self.timer.start()

    @commands.Cog.listener()
    async def on_message(self, message):
        """Écoute les propositions de colonnes"""
        if message.author.bot or not message.content.isdigit():
            return
        if not 1 <= int(message.content) <= 7:
            return

        partie = self.parties.get(message.channel.id)
        if not partie or partie.get("annulee", False) or partie.get("en_attente_couleur", False):
            return
        
        joueur, symbole = partie["joueurs"][partie["actuel"]]
        if message.author != joueur:
            return

        try:
            await message.delete()
        except:
            pass

        col = int(message.content) - 1
        if not self.placer_pion(partie["grille"], col, symbole):
            return

        # Vérifier victoire
        gagnant = self.verif_victoire(partie["grille"], symbole)
        if gagnant:
            for r, c in gagnant:
                partie["grille"][r][c] = "V"
            
            embed = discord.Embed(
                title=f"🏆 Victoire !",
                description=self.generer_affichage(partie["grille"]),
                color=discord.Color.gold()
            )
            embed.add_field(name="🎉 Gagnant", value=f"{joueur.mention}", inline=True)
            embed.add_field(name="🎨 Couleur", value=f"{self.couleurs_noms[symbole]}", inline=True)
            
            if partie["mode"] == "solo":
                embed.add_field(name="🤖 Difficulté", value=partie.get("difficulte", "moyen").capitalize(), inline=True)
            
            await partie["message"].edit(embed=embed)
            
            # Enregistrer les stats
            if partie["mode"] == "multi":
                autre_index = 1 - partie["actuel"]
                perdant = partie["joueurs"][autre_index][0]
                
                await record_game_result(
                    guild_id=message.guild.id,
                    user_id=joueur.id,
                    game_name="puissance4",
                    result="win",
                    score=10
                )
                await record_game_result(
                    guild_id=message.guild.id,
                    user_id=perdant.id,
                    game_name="puissance4",
                    result="loss",
                    score=0
                )
            else:  # solo
                await record_game_result(
                    guild_id=message.guild.id,
                    user_id=joueur.id,
                    game_name="puissance4",
                    result="win",
                    score=10
                )
            
            del self.parties[message.channel.id]
            return
        
        # Vérifier égalité
        if self.grille_pleine(partie["grille"]):
            embed = discord.Embed(
                title="🤝 Match nul !",
                description=self.generer_affichage(partie["grille"]),
                color=discord.Color.orange()
            )
            await partie["message"].edit(embed=embed)
            
            # Enregistrer égalité
            if partie["mode"] == "multi":
                for joueur_data, _ in partie["joueurs"]:
                    await record_game_result(
                        guild_id=message.guild.id,
                        user_id=joueur_data.id,
                        game_name="puissance4",
                        result="draw",
                        score=5
                    )
            else:
                await record_game_result(
                    guild_id=message.guild.id,
                    user_id=joueur.id,
                    game_name="puissance4",
                    result="draw",
                    score=5
                )
            
            del self.parties[message.channel.id]
            return

        # Changer de tour
        partie["actuel"] = 1 - partie["actuel"]
        partie["temps"] = 30
        await self.maj_interface(message.channel)

        # Si c'est le tour du bot
        if partie["mode"] == "solo" and partie["joueurs"][partie["actuel"]][0] == self.bot.user:
            await self.bot_joue(message.channel)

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
        joueurs_ids = [j[0].id for j in partie["joueurs"]]
        if user.id not in joueurs_ids:
            return
        
        partie["annulee"] = True
        embed = discord.Embed(
            title="❌ Partie annulée",
            description="La partie a été annulée.",
            color=discord.Color.greyple()
        )
        await reaction.message.edit(embed=embed, view=None)
        
        # Ne pas enregistrer les stats pour les parties annulées
        del self.parties[reaction.message.channel.id]

class InvitationView(discord.ui.View):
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
        
        # Répondre immédiatement
        await interaction.response.defer()
        
        # Désactiver les boutons
        for item in self.children:
            item.disabled = True
        
        embed = discord.Embed(
            title="✅ Invitation acceptée !",
            description=f"Rendez-vous dans {self.channel.mention} pour jouer !",
            color=discord.Color.green()
        )
        await interaction.message.edit(embed=embed, view=self)
        
        # Nettoyer l'invitation
        if interaction.message.id in self.cog.invitations:
            del self.cog.invitations[interaction.message.id]
        
        # Démarrer la partie
        await self.cog.demarrer_partie_multi(self.channel, self.inviteur, self.invite)
    
    @discord.ui.button(label="❌ Refuser", style=discord.ButtonStyle.red)
    async def refuser(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.invite.id:
            return await interaction.response.send_message("❌ Cette invitation n'est pas pour vous !", ephemeral=True)
        
        # Répondre immédiatement
        await interaction.response.defer()
        
        # Désactiver les boutons
        for item in self.children:
            item.disabled = True
        
        embed = discord.Embed(
            title="❌ Invitation refusée",
            description="Vous avez refusé l'invitation.",
            color=discord.Color.red()
        )
        await interaction.message.edit(embed=embed, view=self)
        
        # Informer l'inviteur
        try:
            await self.inviteur.send(f"❌ {self.invite.mention} a refusé votre invitation au Puissance 4.")
        except:
            pass
        
        # Nettoyer l'invitation
        if interaction.message.id in self.cog.invitations:
            del self.cog.invitations[interaction.message.id]

async def setup(bot):
    await bot.add_cog(Puissance4(bot))