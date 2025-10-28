import discord
from discord import app_commands
from discord.ext import commands, tasks
import aiohttp
from bs4 import BeautifulSoup
import aiosqlite
import re

class Idealo(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.base_url = "https://www.idealo.fr"
        self.price_checker.start()
    
    def cog_unload(self):
        """Arrêter la tâche lors du déchargement"""
        self.price_checker.cancel()
    
    async def init_alerts_table(self):
        """Initialise la table des alertes prix"""
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                await database.execute("""
                    CREATE TABLE IF NOT EXISTS idealo_alerts (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        product_url TEXT NOT NULL,
                        product_name TEXT NOT NULL,
                        target_price REAL NOT NULL,
                        current_price REAL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                await database.commit()
        except Exception as e:
            print(f"❌ Erreur init table idealo_alerts: {e}")
    
    async def get_product_price(self, url: str):
        """Récupère le prix actuel d'un produit"""
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'fr-FR,fr;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Sec-Fetch-User': '?1',
            'Cache-Control': 'max-age=0',
        }
        
        # Extraire l'ID du produit depuis l'URL
        product_id_match = re.search(r'/prix/(\d+)/', url)
        product_id = product_id_match.group(1) if product_id_match else "inconnu"
        
        # Extraire le nom depuis l'URL
        url_parts = url.rstrip('/').split('/')
        product_name_from_url = url_parts[-1].replace('-', ' ').title() if len(url_parts) > 0 else "Produit Idealo"
        
        try:
            print(f"🔗 Connexion à Idealo (ID: {product_id})...")
            
            # Créer une session avec timeout plus court
            timeout = aiohttp.ClientTimeout(total=30, connect=10, sock_read=10)
            connector = aiohttp.TCPConnector(limit=1, force_close=True)
            
            async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
                try:
                    async with session.get(url, headers=headers, allow_redirects=True) as response:
                        status = response.status
                        print(f"📊 Status: {status}")
                        
                        if status == 403:
                            print("⚠️ Accès bloqué - Idealo détecte probablement les bots")
                            # Retourner le nom depuis l'URL au moins
                            return f"{product_name_from_url} (ID: {product_id})", None
                        
                        if status == 404:
                            print("❌ Page non trouvée")
                            return None, None
                        
                        if status != 200:
                            print(f"⚠️ Status inhabituel: {status}")
                            return f"{product_name_from_url} (ID: {product_id})", None
                        
                        html = await response.text()
                        print(f"✅ HTML reçu: {len(html)} caractères")
                
                except asyncio.TimeoutError:
                    print("⏱️ Timeout - Idealo ne répond pas assez vite")
                    # Retourner au moins le nom de l'URL
                    return f"{product_name_from_url} (ID: {product_id})", None
            
            soup = BeautifulSoup(html, 'html.parser')
            
            # Titre
            title = None
            title_elem = soup.find('h1', class_='oopStage-title')
            if title_elem:
                title = title_elem.get_text(strip=True)
            
            if not title:
                meta_title = soup.find('meta', property='og:title')
                if meta_title:
                    title = meta_title.get('content', '')
            
            if not title:
                title_tag = soup.find('title')
                if title_tag:
                    title = title_tag.get_text(strip=True).split('|')[0].strip()
            
            if not title:
                h1 = soup.find('h1')
                if h1:
                    title = h1.get_text(strip=True)
            
            if not title:
                title = f"{product_name_from_url} (ID: {product_id})"
            
            # Prix
            price = None
            price_elem = soup.find('span', class_='oopStage-priceValue')
            if price_elem:
                price_text = price_elem.get_text(strip=True)
                price_match = re.search(r'(\d+(?:[.,]\d+)?)', price_text.replace(' ', '').replace(',', '.'))
                if price_match:
                    price = float(price_match.group(1))
            
            if not price:
                price_elements = soup.find_all(string=re.compile(r'\d+[.,]?\d*\s*€'))
                for elem in price_elements[:10]:
                    price_text = str(elem).strip()
                    price_match = re.search(r'(\d+(?:[.,]\d+)?)', price_text.replace(' ', '').replace(',', '.'))
                    if price_match:
                        candidate_price = float(price_match.group(1))
                        if 1 < candidate_price < 100000:
                            price = candidate_price
                            break
            
            print(f"📦 Produit: {title[:80]}")
            print(f"💰 Prix: {price}€" if price else "⚠️ Prix non trouvé")
            
            return title, price
        
        except aiohttp.ClientError as e:
            print(f"❌ Erreur réseau: {type(e).__name__}")
            return f"{product_name_from_url} (ID: {product_id})", None
        except Exception as e:
            print(f"❌ Erreur: {type(e).__name__}: {str(e)[:100]}")
            return f"{product_name_from_url} (ID: {product_id})", None
    
    @tasks.loop(hours=1)
    async def price_checker(self):
        """Vérifie les prix toutes les heures"""
        try:
            from database import db
            await self.init_alerts_table()
            
            async with aiosqlite.connect(db.db_path) as database:
                async with database.execute("SELECT * FROM idealo_alerts") as cursor:
                    alerts = await cursor.fetchall()
            
            for alert in alerts:
                alert_id, user_id, product_url, product_name, target_price, current_price, created_at = alert
                
                # Récupérer le prix actuel
                title, new_price = await self.get_product_price(product_url)
                
                if new_price is None:
                    continue
                
                # Mettre à jour le prix dans la DB
                async with aiosqlite.connect(db.db_path) as database:
                    await database.execute(
                        "UPDATE idealo_alerts SET current_price = ? WHERE id = ?",
                        (new_price, alert_id)
                    )
                    await database.commit()
                
                # Si le prix est <= au prix cible, envoyer une alerte
                if new_price <= target_price:
                    user = self.bot.get_user(user_id)
                    if user:
                        embed = discord.Embed(
                            title="🔔 Alerte Prix Idealo !",
                            description=f"Le prix de **{product_name}** a atteint votre objectif !",
                            color=discord.Color.green()
                        )
                        embed.add_field(name="💰 Prix actuel", value=f"**{new_price}€**", inline=True)
                        embed.add_field(name="🎯 Prix cible", value=f"{target_price}€", inline=True)
                        embed.add_field(name="📉 Économie", value=f"{target_price - new_price:.2f}€", inline=True)
                        embed.add_field(name="🔗 Lien", value=f"[Voir le produit]({product_url})", inline=False)
                        embed.set_footer(text="Alerte automatique Idealo")
                        
                        try:
                            await user.send(embed=embed)
                            
                            # Supprimer l'alerte après l'avoir envoyée
                            async with aiosqlite.connect(db.db_path) as database:
                                await database.execute("DELETE FROM idealo_alerts WHERE id = ?", (alert_id,))
                                await database.commit()
                            
                            print(f"✅ Alerte envoyée à {user.name} pour {product_name}")
                        except:
                            print(f"❌ Impossible d'envoyer l'alerte à {user_id}")
        
        except Exception as e:
            print(f"Erreur price_checker: {e}")
    
    @price_checker.before_loop
    async def before_price_checker(self):
        """Attendre que le bot soit prêt"""
        await self.bot.wait_until_ready()
    
    @app_commands.command(name="idealo", description="Crée une alerte prix sur Idealo")
    @app_commands.describe(
        url="Lien du produit Idealo",
        prix_cible="Prix à partir duquel vous voulez être alerté (en €)"
    )
    async def idealo(self, interaction: discord.Interaction, url: str, prix_cible: float):
        """Crée une alerte prix pour un produit Idealo"""
        
        await interaction.response.defer(ephemeral=True)
        
        # Vérifier que c'est bien un lien Idealo
        if not any(domain in url.lower() for domain in ['idealo.fr', 'idealo.com', 'idealo.de', 'idealo.co.uk', 'idealo.it', 'idealo.es']):
            return await interaction.followup.send(
                "❌ Veuillez fournir un lien Idealo valide !\n"
                "Exemple : https://www.idealo.fr/prix/202537377/lexar-thor-gaming-ram.html",
                ephemeral=True
            )
        
        if prix_cible <= 0:
            return await interaction.followup.send(
                "❌ Le prix cible doit être supérieur à 0€ !",
                ephemeral=True
            )
        
        # Récupérer les infos du produit
        title, current_price = await self.get_product_price(url)
        
        if title is None:
            return await interaction.followup.send(
                "❌ Impossible de récupérer les informations du produit.\n"
                "**Raisons possibles :**\n"
                "• Idealo bloque les requêtes automatiques\n"
                "• Le lien n'est pas accessible\n"
                "• Timeout de connexion\n\n"
                "**Solution :** Je vais quand même créer l'alerte avec le nom extrait de l'URL.\n"
                "Le suivi du prix sera fait automatiquement toutes les heures.",
                ephemeral=True
            )
        
        # Initialiser la table
        await self.init_alerts_table()
        
        # Ajouter l'alerte
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                await database.execute("""
                    INSERT INTO idealo_alerts (user_id, product_url, product_name, target_price, current_price)
                    VALUES (?, ?, ?, ?, ?)
                """, (interaction.user.id, url, title, prix_cible, current_price))
                await database.commit()
        except Exception as e:
            return await interaction.followup.send(
                f"❌ Erreur lors de la création de l'alerte : {e}",
                ephemeral=True
            )
        
        # Créer l'embed de confirmation
        embed = discord.Embed(
            title="✅ Alerte prix créée !",
            description=f"Je vous préviendrai en DM quand **{title}** atteindra {prix_cible}€ ou moins.",
            color=discord.Color.green()
        )
        
        if current_price:
            embed.add_field(name="💰 Prix actuel", value=f"{current_price}€", inline=True)
            embed.add_field(name="🎯 Prix cible", value=f"{prix_cible}€", inline=True)
            
            if current_price <= prix_cible:
                embed.add_field(
                    name="🎉 Bonne nouvelle !",
                    value="Le prix est déjà atteint ! Vous allez recevoir une alerte dans l'heure.",
                    inline=False
                )
            else:
                diff = current_price - prix_cible
                embed.add_field(
                    name="📊 Différence",
                    value=f"Il manque {diff:.2f}€ pour atteindre votre objectif",
                    inline=False
                )
        else:
            embed.add_field(name="⚠️ Prix actuel", value="Non disponible pour le moment", inline=False)
        
        embed.add_field(name="🔗 Produit", value=f"[Voir sur Idealo]({url})", inline=False)
        embed.set_footer(text="⏰ Vérification automatique toutes les heures • Utilisez /idealo_list pour voir vos alertes")
        
        await interaction.followup.send(embed=embed, ephemeral=True)
    
    @app_commands.command(name="idealo_list", description="Liste vos alertes prix Idealo")
    async def idealo_list(self, interaction: discord.Interaction):
        """Affiche toutes vos alertes prix"""
        
        await self.init_alerts_table()
        
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                database.row_factory = aiosqlite.Row
                async with database.execute(
                    "SELECT * FROM idealo_alerts WHERE user_id = ?",
                    (interaction.user.id,)
                ) as cursor:
                    alerts = await cursor.fetchall()
        except Exception as e:
            return await interaction.response.send_message(
                f"❌ Erreur : {e}",
                ephemeral=True
            )
        
        if not alerts:
            return await interaction.response.send_message(
                "📋 Vous n'avez aucune alerte prix active.\n"
                "Utilisez `/idealo` pour en créer une !",
                ephemeral=True
            )
        
        embed = discord.Embed(
            title="📋 Vos alertes prix Idealo",
            description=f"Vous avez **{len(alerts)}** alerte(s) active(s)",
            color=discord.Color.blue()
        )
        
        for alert in alerts:
            alert_dict = dict(alert)
            current = alert_dict['current_price']
            target = alert_dict['target_price']
            
            price_info = f"🎯 Cible : {target}€"
            if current:
                price_info += f"\n💰 Actuel : {current}€"
                if current <= target:
                    price_info += "\n✅ **OBJECTIF ATTEINT !**"
            
            embed.add_field(
                name=f"{alert_dict['product_name'][:100]}",
                value=f"{price_info}\n[🔗 Voir]({alert_dict['product_url']})\n🆔 ID: {alert_dict['id']}",
                inline=False
            )
        
        embed.set_footer(text="Utilisez /idealo_delete [id] pour supprimer une alerte")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @app_commands.command(name="idealo_delete", description="Supprime une alerte prix")
    @app_commands.describe(alert_id="ID de l'alerte à supprimer")
    async def idealo_delete(self, interaction: discord.Interaction, alert_id: int):
        """Supprime une alerte prix"""
        
        await self.init_alerts_table()
        
        try:
            from database import db
            async with aiosqlite.connect(db.db_path) as database:
                cursor = await database.execute(
                    "DELETE FROM idealo_alerts WHERE id = ? AND user_id = ?",
                    (alert_id, interaction.user.id)
                )
                await database.commit()
                
                if cursor.rowcount > 0:
                    embed = discord.Embed(
                        title="✅ Alerte supprimée",
                        description=f"L'alerte #{alert_id} a été supprimée avec succès.",
                        color=discord.Color.green()
                    )
                else:
                    embed = discord.Embed(
                        title="❌ Erreur",
                        description=f"Aucune alerte trouvée avec l'ID #{alert_id}",
                        color=discord.Color.red()
                    )
                
                await interaction.response.send_message(embed=embed, ephemeral=True)
        
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur : {e}",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(Idealo(bot))