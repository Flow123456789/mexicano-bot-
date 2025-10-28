import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
import os
import sys

# Ajouter le chemin racine pour importer game_utils
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

try:
    from game_utils import get_user_stats, get_leaderboard, get_game_emoji
except ImportError:
    # Si game_utils n'existe pas encore, créer des fonctions de remplacement
    async def get_user_stats(guild_id, user_id, game_name=None):
        return None
    
    async def get_leaderboard(guild_id, game_name, limit=10):
        return []
    
    def get_game_emoji(game_name):
        return "🎮"

class GameStat(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @app_commands.command(name="gamestat", description="Affiche vos statistiques de jeux")
    @app_commands.describe(
        utilisateur="L'utilisateur dont vous voulez voir les stats (optionnel)",
        jeu="Le jeu spécifique (optionnel)"
    )
    async def gamestat(
        self,
        interaction: discord.Interaction,
        utilisateur: Optional[discord.Member] = None,
        jeu: Optional[str] = None
    ):
        target_user = utilisateur or interaction.user
        
        await interaction.response.defer(ephemeral=True)
        
        # Récupérer les stats
        if jeu:
            # Stats pour un jeu spécifique
            stats = await get_user_stats(interaction.guild_id, target_user.id, jeu)
            
            if not stats:
                return await interaction.followup.send(
                    f"❌ {target_user.mention} n'a pas encore joué à **{jeu}**.",
                    ephemeral=True
                )
            
            # Calculer les pourcentages
            total = stats['total_games']
            win_rate = (stats['wins'] / total * 100) if total > 0 else 0
            
            # Créer l'embed
            embed = discord.Embed(
                title=f"{get_game_emoji(jeu)} Statistiques - {jeu.capitalize()}",
                description=f"Joueur : **{target_user.display_name}**",
                color=discord.Color.blue()
            )
            
            embed.add_field(
                name="📊 Parties",
                value=(
                    f"**Total :** {total}\n"
                    f"**Victoires :** {stats['wins']} 🏆\n"
                    f"**Défaites :** {stats['losses']} 💀\n"
                    f"**Nuls :** {stats['draws']} 🤝"
                ),
                inline=True
            )
            
            embed.add_field(
                name="📈 Performance",
                value=(
                    f"**Taux de victoire :** {win_rate:.1f}%\n"
                    f"**Meilleur score :** {stats['best_score'] if stats['best_score'] > 0 else 'N/A'}\n"
                    f"**Total essais :** {stats['total_attempts']}"
                ),
                inline=True
            )
            
            if stats['total_attempts'] > 0 and total > 0:
                avg_attempts = stats['total_attempts'] / total
                embed.add_field(
                    name="⚡ Moyenne",
                    value=f"**{avg_attempts:.1f}** essais/partie",
                    inline=False
                )
            
            embed.set_thumbnail(url=target_user.display_avatar.url)
            embed.set_footer(text=f"Dernière partie : {stats['last_played'][:19]}")
            
            await interaction.followup.send(embed=embed, ephemeral=True)
            
        else:
            # Stats globales pour tous les jeux
            all_stats = await get_user_stats(interaction.guild_id, target_user.id)
            
            if not all_stats:
                return await interaction.followup.send(
                    f"❌ {target_user.mention} n'a pas encore joué.",
                    ephemeral=True
                )
            
            # Calculer les totaux
            total_games = sum(s['total_games'] for s in all_stats)
            total_wins = sum(s['wins'] for s in all_stats)
            total_losses = sum(s['losses'] for s in all_stats)
            total_draws = sum(s['draws'] for s in all_stats)
            
            win_rate = (total_wins / total_games * 100) if total_games > 0 else 0
            
            # Créer l'embed
            embed = discord.Embed(
                title="🎮 Statistiques Globales",
                description=f"Joueur : **{target_user.display_name}**",
                color=discord.Color.gold()
            )
            
            embed.add_field(
                name="📊 Résumé Global",
                value=(
                    f"**Parties jouées :** {total_games}\n"
                    f"**Victoires :** {total_wins} 🏆\n"
                    f"**Défaites :** {total_losses} 💀\n"
                    f"**Nuls :** {total_draws} 🤝\n"
                    f"**Taux de victoire :** {win_rate:.1f}%"
                ),
                inline=False
            )
            
            # Trier les jeux par nombre de parties
            sorted_stats = sorted(all_stats, key=lambda x: x['total_games'], reverse=True)
            
            # Afficher les stats par jeu (max 5)
            for stat in sorted_stats[:5]:
                game_name = stat['game_name']
                game_total = stat['total_games']
                game_wins = stat['wins']
                game_wr = (game_wins / game_total * 100) if game_total > 0 else 0
                
                embed.add_field(
                    name=f"{get_game_emoji(game_name)} {game_name.capitalize()}",
                    value=(
                        f"Parties : {game_total}\n"
                        f"Victoires : {game_wins}\n"
                        f"WR : {game_wr:.0f}%"
                    ),
                    inline=True
                )
            
            if len(sorted_stats) > 5:
                embed.add_field(
                    name="ℹ️ Plus de jeux",
                    value=f"... et {len(sorted_stats) - 5} autre(s) jeu(x)\nUtilisez `/gamestat jeu:<nom>` pour voir les détails",
                    inline=False
                )
            
            embed.set_thumbnail(url=target_user.display_avatar.url)
            embed.set_footer(text=f"{len(all_stats)} jeu(x) joué(s)")
            
            await interaction.followup.send(embed=embed, ephemeral=True)
    
    @app_commands.command(name="gameleaderboard", description="Affiche le classement d'un jeu")
    @app_commands.describe(jeu="Le nom du jeu")
    async def gameleaderboard(self, interaction: discord.Interaction, jeu: str):
        await interaction.response.defer()
        
        # Récupérer le classement
        leaderboard = await get_leaderboard(interaction.guild_id, jeu, limit=10)
        
        if not leaderboard:
            return await interaction.followup.send(
                f"❌ Aucun joueur n'a encore joué à **{jeu}** sur ce serveur.",
                ephemeral=True
            )
        
        # Créer l'embed
        embed = discord.Embed(
            title=f"{get_game_emoji(jeu)} Classement - {jeu.capitalize()}",
            description="Top 10 des meilleurs joueurs",
            color=discord.Color.gold()
        )
        
        medals = ["🥇", "🥈", "🥉"]
        
        leaderboard_text = ""
        for i, player_stats in enumerate(leaderboard, 1):
            medal = medals[i-1] if i <= 3 else f"`#{i}`"
            
            try:
                member = await interaction.guild.fetch_member(player_stats['user_id'])
                name = member.display_name
            except:
                name = f"Utilisateur #{player_stats['user_id']}"
            
            wins = player_stats['wins']
            total = player_stats['total_games']
            wr = (wins / total * 100) if total > 0 else 0
            
            leaderboard_text += f"{medal} **{name}** - {wins} victoire(s) • {wr:.0f}% WR • {total} partie(s)\n"
        
        embed.description = leaderboard_text
        embed.set_footer(text=f"Serveur : {interaction.guild.name}")
        
        await interaction.followup.send(embed=embed)

async def setup(bot):
    await bot.add_cog(GameStat(bot))