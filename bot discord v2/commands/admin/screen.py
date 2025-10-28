import discord
from discord import app_commands
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont
import io
import aiohttp
from datetime import datetime

__restricted__ = True

class Screen(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="screen", description="Capture les messages entre deux IDs (max 200)")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        id1="ID du premier message",
        id2="ID du second message"
    )
    async def screen(self, interaction: discord.Interaction, id1: str, id2: str):
        await interaction.response.send_message("📸 Création de la capture...", ephemeral=True)
        
        # Validation des IDs
        try:
            id1 = int(id1)
            id2 = int(id2)
        except ValueError:
            return await interaction.edit_original_response(content="❌ Les IDs doivent être des nombres.")
        
        channel = interaction.channel
        
        # Récupération des messages
        try:
            message1 = await channel.fetch_message(id1)
            message2 = await channel.fetch_message(id2)
        except discord.NotFound:
            return await interaction.edit_original_response(content="❌ Un des messages n'a pas été trouvé.")
        
        # Déterminer l'ordre
        start = min(message1.created_at, message2.created_at)
        end = max(message1.created_at, message2.created_at)
        
        # Récupérer tous les messages entre les deux
        messages = []
        async for msg in channel.history(after=start, before=end, limit=None):
            messages.append(msg)
        
        # Ajouter les messages de début et fin
        messages.append(message1)
        messages.append(message2)
        messages = sorted(set(messages), key=lambda m: m.created_at)
        
        # Limite de messages
        if len(messages) > 200:
            return await interaction.edit_original_response(
                content=f"❌ Trop de messages entre les deux ({len(messages)}). Maximum : 200 messages."
            )
        
        if len(messages) == 0:
            return await interaction.edit_original_response(content="❌ Aucun message trouvé.")
        
        # Générer l'image
        try:
            image_bytes = await self.generate_screenshot(messages, interaction.guild.name, channel.name)
            
            file = discord.File(fp=image_bytes, filename=f'capture_{channel.name}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png')
            
            await interaction.edit_original_response(
                content=f"✅ Capture créée ! {len(messages)} message(s) capturé(s).",
            )
            await interaction.followup.send(file=file, ephemeral=True)
            
        except Exception as e:
            await interaction.edit_original_response(content=f"❌ Erreur lors de la création : {str(e)}")
    
    async def generate_screenshot(self, messages, guild_name, channel_name):
        """Génère une image style Discord moderne"""
        
        # Dimensions
        width = 1200
        padding = 20
        header_height = 80
        footer_height = 40
        message_spacing = 15
        
        # Calculer la hauteur nécessaire
        message_heights = []
        for msg in messages:
            # Hauteur de base : avatar + padding
            base_height = 60
            
            # Calculer hauteur du texte (approximation: 20px par ligne, max 80 caractères par ligne)
            text_lines = max(1, len(msg.content) // 80 + 1)
            text_height = text_lines * 22
            
            # Ajouter hauteur des pièces jointes
            attachment_height = len(msg.attachments) * 30
            
            total_height = max(base_height, text_height) + attachment_height
            message_heights.append(total_height)
        
        total_content_height = sum(message_heights) + (len(messages) - 1) * message_spacing
        height = header_height + total_content_height + footer_height + (padding * 2)
        
        # Créer l'image
        image = Image.new("RGB", (width, height), color=(49, 51, 56))  # Discord dark background
        draw = ImageDraw.Draw(image)
        
        # Charger la police
        try:
            font_title = ImageFont.truetype("arial.ttf", 22)
            font_username = ImageFont.truetype("arial.ttf", 18)
            font_message = ImageFont.truetype("arial.ttf", 16)
            font_small = ImageFont.truetype("arial.ttf", 13)
        except:
            font_title = ImageFont.load_default()
            font_username = font_title
            font_message = font_title
            font_small = font_title
        
        # === HEADER ===
        # Barre supérieure
        draw.rectangle([(0, 0), (width, header_height)], fill=(47, 49, 54))
        
        # Titre
        draw.text(
            (padding, padding),
            f"📸 Capture • {guild_name}",
            font=font_title,
            fill=(255, 255, 255)
        )
        draw.text(
            (padding, padding + 30),
            f"#{channel_name}",
            font=font_small,
            fill=(153, 170, 181)
        )
        
        # === MESSAGES ===
        y = header_height + padding
        
        async with aiohttp.ClientSession() as session:
            for i, msg in enumerate(messages):
                msg_height = message_heights[i]
                
                # Avatar
                try:
                    avatar_url = msg.author.display_avatar.replace(format="png", size=128).url
                    async with session.get(avatar_url) as resp:
                        if resp.status == 200:
                            avatar_bytes = await resp.read()
                            avatar_img = Image.open(io.BytesIO(avatar_bytes)).resize((48, 48))
                            
                            # Rendre l'avatar circulaire
                            mask = Image.new('L', (48, 48), 0)
                            mask_draw = ImageDraw.Draw(mask)
                            mask_draw.ellipse((0, 0, 48, 48), fill=255)
                            
                            # Créer un fond noir pour l'avatar
                            avatar_bg = Image.new('RGBA', (48, 48), (0, 0, 0, 0))
                            avatar_bg.paste(avatar_img, (0, 0), mask)
                            
                            image.paste(avatar_bg, (padding, y), avatar_bg)
                except:
                    # Dessiner un avatar par défaut (cercle gris)
                    draw.ellipse([(padding, y), (padding + 48, y + 48)], fill=(88, 101, 242))
                
                # Nom d'utilisateur
                username_x = padding + 58
                username_color = (255, 255, 255)
                
                # Vérifier si c'est un bot
                if msg.author.bot:
                    draw.text(
                        (username_x, y + 2),
                        f"{msg.author.display_name} 🤖",
                        font=font_username,
                        fill=username_color
                    )
                else:
                    draw.text(
                        (username_x, y + 2),
                        msg.author.display_name,
                        font=font_username,
                        fill=username_color
                    )
                
                # Timestamp
                timestamp = msg.created_at.strftime("%d/%m/%Y %H:%M")
                draw.text(
                    (username_x + 300, y + 4),
                    timestamp,
                    font=font_small,
                    fill=(163, 166, 170)
                )
                
                # Contenu du message
                content_y = y + 28
                content = msg.content if msg.content else "[Message vide]"
                
                # Découper le texte en lignes (max 80 caractères)
                lines = []
                words = content.split(' ')
                current_line = ""
                
                for word in words:
                    if len(current_line + word) < 80:
                        current_line += word + " "
                    else:
                        lines.append(current_line)
                        current_line = word + " "
                lines.append(current_line)
                
                # Afficher les lignes
                for line in lines[:10]:  # Max 10 lignes par message
                    draw.text(
                        (username_x, content_y),
                        line.strip(),
                        font=font_message,
                        fill=(220, 221, 222)
                    )
                    content_y += 22
                
                # Pièces jointes
                if msg.attachments:
                    content_y += 5
                    for attachment in msg.attachments[:3]:  # Max 3 pièces jointes affichées
                        draw.text(
                            (username_x, content_y),
                            f"📎 {attachment.filename}",
                            font=font_small,
                            fill=(0, 176, 244)
                        )
                        content_y += 25
                
                # Ligne de séparation
                if i < len(messages) - 1:
                    separator_y = y + msg_height + message_spacing // 2
                    draw.line(
                        [(padding + 58, separator_y), (width - padding, separator_y)],
                        fill=(42, 44, 49),
                        width=1
                    )
                
                y += msg_height + message_spacing
        
        # === FOOTER ===
        footer_y = height - footer_height
        draw.rectangle([(0, footer_y), (width, height)], fill=(47, 49, 54))
        draw.text(
            (padding, footer_y + 12),
            f"Généré par {self.bot.user.name} • {len(messages)} message(s) • {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            font=font_small,
            fill=(153, 170, 181)
        )
        
        # Convertir en bytes
        img_bytes = io.BytesIO()
        image.save(img_bytes, format='PNG')
        img_bytes.seek(0)
        
        return img_bytes

async def setup(bot):
    await bot.add_cog(Screen(bot))