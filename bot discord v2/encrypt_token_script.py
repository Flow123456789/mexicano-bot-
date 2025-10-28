from cryptography.fernet import Fernet
import os

def generate_key():
    """Génère une nouvelle clé de chiffrement"""
    return Fernet.generate_key()

def encrypt_token(token: str, key: bytes) -> str:
    """Chiffre le token Discord"""
    fernet = Fernet(key)
    encrypted = fernet.encrypt(token.encode())
    return encrypted.decode()

def main():
    print("=" * 60)
    print("🔐 CHIFFREMENT DU TOKEN DISCORD")
    print("=" * 60)
    
    # Demande du token
    token = input("\n📝 Entrez votre token Discord : ").strip()
    
    if not token:
        print("❌ Token vide, opération annulée")
        return
    
    # Génération de la clé
    print("\n🔑 Génération de la clé de chiffrement...")
    key = generate_key()
    
    # Chiffrement
    print("🔒 Chiffrement du token...")
    encrypted_token = encrypt_token(token, key)
    
    # Affichage des résultats
    print("\n" + "=" * 60)
    print("✅ CHIFFREMENT RÉUSSI")
    print("=" * 60)
    print("\n📋 Ajoutez ces lignes dans votre fichier .env :\n")
    print(f"ENCRYPTION_KEY={key.decode()}")
    print(f"ENCRYPTED_TOKEN={encrypted_token}")
    print("\n" + "=" * 60)
    print("⚠️  IMPORTANT :")
    print("   - Ne partagez JAMAIS votre ENCRYPTION_KEY")
    print("   - Ajoutez .env dans votre .gitignore")
    print("   - Gardez une copie de sauvegarde de la clé")
    print("=" * 60)
    
    # Création automatique du fichier .env
    create_env = input("\n💾 Créer/modifier automatiquement le fichier .env ? (o/n) : ").lower()
    
    if create_env == 'o':
        with open('.env', 'w', encoding='utf-8') as f:
            f.write(f"# Configuration du bot Discord\n")
            f.write(f"ENCRYPTION_KEY={key.decode()}\n")
            f.write(f"ENCRYPTED_TOKEN={encrypted_token}\n")
        print("✅ Fichier .env créé avec succès !")
        
        # Création du .gitignore si nécessaire
        if not os.path.exists('.gitignore'):
            with open('.gitignore', 'w', encoding='utf-8') as f:
                f.write(".env\n")
                f.write("__pycache__/\n")
                f.write("*.pyc\n")
                f.write("*.log\n")
                f.write("database.db\n")
            print("✅ Fichier .gitignore créé !")

if __name__ == "__main__":
    main()