import mysql.connector
from mysql.connector import Error
import pandas as pd
from datetime import datetime
import logging

# Configuration du logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DatabaseManagerMySQL:
    """Gestionnaire de base de données MySQL pour Jumia"""
    
    def __init__(self, host='localhost', user='saliou', 
                 password='passer', database='jumia_scraping'):
        """
        Initialiser la connexion MySQL
        
        Args:
            host: Hôte MySQL (localhost par défaut)
            user: Utilisateur MySQL
            password: Mot de passe MySQL
            database: Nom de la base de données
        """
        self.host = host
        self.user = user
        self.password = password
        self.database = database
        self.connection = None
        self.connect()
    
    def connect(self):
        """Établir la connexion à MySQL"""
        try:
            # Essayer de se connecter à la base existante
            self.connection = mysql.connector.connect(
                host=self.host,
                user=self.user,
                password=self.password,
                database=self.database
            )
            
            if self.connection.is_connected():
                logger.info(f"✅ Connecté à MySQL - Base: {self.database}")
                self.create_tables()
                
        except Error as e:
            logger.warning(f"Base {self.database} non trouvée. Tentative de création...")
            self.create_database()
    
    def create_database(self):
        """Créer la base de données si elle n'existe pas"""
        try:
            # Connexion sans spécifier la base
            temp_conn = mysql.connector.connect(
                host=self.host,
                user=self.user,
                password=self.password
            )
            
            cursor = temp_conn.cursor()
            
            # Créer la base
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {self.database}")
            logger.info(f"✅ Base de données '{self.database}' créée")
            
            cursor.close()
            temp_conn.close()
            
            # Reconnecter avec la base
            self.connection = mysql.connector.connect(
                host=self.host,
                user=self.user,
                password=self.password,
                database=self.database
            )
            
            self.create_tables()
            
        except Error as e:
            logger.error(f"❌ Impossible de créer la base: {e}")
            raise
    
    def create_tables(self):
        """Créer toutes les tables nécessaires"""
        if not self.connection:
            return
        
        cursor = self.connection.cursor()
        
        # Table produits
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS produits (
            id INT AUTO_INCREMENT PRIMARY KEY,
            product_id VARCHAR(100) UNIQUE,
            nom TEXT NOT NULL,
            marque VARCHAR(100),
            categorie VARCHAR(100),
            prix_actuel VARCHAR(50),
            prix_original VARCHAR(50),
            reduction VARCHAR(20),
            url TEXT,
            image_url TEXT,
            date_scraping DATETIME,
            date_ajout TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_marque (marque),
            INDEX idx_categorie (categorie),
            INDEX idx_date_ajout (date_ajout)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        ''')
        
        # Table historique des prix
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS historique_prix (
            id INT AUTO_INCREMENT PRIMARY KEY,
            product_id VARCHAR(100),
            prix VARCHAR(50),
            date_enregistrement TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES produits(product_id) ON DELETE CASCADE,
            INDEX idx_product_id (product_id),
            INDEX idx_date (date_enregistrement)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        ''')
        
        # Table logs de scraping
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS logs_scraping (
            id INT AUTO_INCREMENT PRIMARY KEY,
            url_scrapee TEXT,
            nombre_produits INT,
            status VARCHAR(20),
            erreur TEXT,
            date_scraping TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_status (status),
            INDEX idx_date_scraping (date_scraping)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        ''')
        
        self.connection.commit()
        cursor.close()
        logger.info("✅ Tables créées avec succès")
    
    def insert_or_update_product(self, product_data):
        """
        Insérer ou mettre à jour un produit
        
        Args:
            product_data: Dictionnaire avec les données du produit
        
        Returns:
            str: 'inserted', 'updated', ou 'error'
        """
        cursor = self.connection.cursor()
        
        try:
            # Vérifier si le produit existe déjà
            cursor.execute(
                "SELECT id, prix_actuel FROM produits WHERE product_id = %s",
                (product_data['id'],)
            )
            
            existing = cursor.fetchone()
            
            if existing:
                product_id_db, prix_actuel_db = existing
                
                # Vérifier si le prix a changé
                prix_changed = (prix_actuel_db != product_data['prix_actuel'])
                
                # Mise à jour du produit
                update_query = '''
                UPDATE produits 
                SET nom = %s, marque = %s, categorie = %s, 
                    prix_actuel = %s, prix_original = %s, reduction = %s,
                    url = %s, image_url = %s, date_scraping = %s
                WHERE product_id = %s
                '''
                
                cursor.execute(update_query, (
                    product_data['nom'],
                    product_data['marque'],
                    product_data['categorie'],
                    product_data['prix_actuel'],
                    product_data['prix_original'],
                    product_data['reduction'],
                    product_data['url'],
                    product_data['image'],
                    product_data['date_scraping'],
                    product_data['id']
                ))
                
                # Ajouter à l'historique si le prix a changé
                if prix_changed:
                    cursor.execute(
                        "INSERT INTO historique_prix (product_id, prix) VALUES (%s, %s)",
                        (product_data['id'], product_data['prix_actuel'])
                    )
                    logger.info(f"📈 Prix mis à jour pour {product_data['id']}")
                
                self.connection.commit()
                cursor.close()
                return 'updated'
                
            else:
                # Nouvelle insertion
                insert_query = '''
                INSERT INTO produits 
                (product_id, nom, marque, categorie, prix_actuel, 
                 prix_original, reduction, url, image_url, date_scraping)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                '''
                
                cursor.execute(insert_query, (
                    product_data['id'],
                    product_data['nom'],
                    product_data['marque'],
                    product_data['categorie'],
                    product_data['prix_actuel'],
                    product_data['prix_original'],
                    product_data['reduction'],
                    product_data['url'],
                    product_data['image'],
                    product_data['date_scraping']
                ))
                
                # Ajouter à l'historique
                cursor.execute(
                    "INSERT INTO historique_prix (product_id, prix) VALUES (%s, %s)",
                    (product_data['id'], product_data['prix_actuel'])
                )
                
                self.connection.commit()
                cursor.close()
                logger.info(f"✅ Nouveau produit: {product_data['nom'][:50]}...")
                return 'inserted'
                
        except Error as e:
            logger.error(f"❌ Erreur avec produit {product_data.get('id', 'N/A')}: {e}")
            self.connection.rollback()
            cursor.close()
            return 'error'
    
    def insert_products_batch(self, products_list):
        """
        Insérer plusieurs produits
        
        Args:
            products_list: Liste de dictionnaires produits
        
        Returns:
            tuple: (success_count, error_count)
        """
        success_count = 0
        error_count = 0
        
        for product in products_list:
            result = self.insert_or_update_product(product)
            if result in ['inserted', 'updated']:
                success_count += 1
            else:
                error_count += 1
        
        logger.info(f"📊 Lot traité: {success_count} succès, {error_count} erreurs")
        return success_count, error_count
    
    def log_scraping_session(self, url, product_count, status='success', error_msg=None):
        """Enregistrer une session de scraping"""
        cursor = self.connection.cursor()
        
        try:
            insert_query = '''
            INSERT INTO logs_scraping (url_scrapee, nombre_produits, status, erreur)
            VALUES (%s, %s, %s, %s)
            '''
            
            cursor.execute(insert_query, (
                url,
                product_count,
                status,
                error_msg
            ))
            
            self.connection.commit()
            cursor.close()
            logger.info(f"📝 Log scraping: {url} - {product_count} produits")
            
        except Error as e:
            logger.error(f"❌ Erreur logging: {e}")
            cursor.close()
    
    def get_all_products(self, limit=None):
        """Récupérer tous les produits"""
        cursor = self.connection.cursor(dictionary=True)
        
        query = "SELECT * FROM produits ORDER BY date_ajout DESC"
        if limit:
            query += f" LIMIT {limit}"
        
        cursor.execute(query)
        results = cursor.fetchall()
        cursor.close()
        
        return results
    
    def get_products_by_brand(self, brand, limit=None):
        """Récupérer produits par marque"""
        cursor = self.connection.cursor(dictionary=True)
        
        query = "SELECT * FROM produits WHERE marque = %s ORDER BY date_ajout DESC"
        if limit:
            query += f" LIMIT {limit}"
        
        cursor.execute(query, (brand,))
        results = cursor.fetchall()
        cursor.close()
        
        return results
    
    def get_price_history(self, product_id, limit=10):
        """Obtenir l'historique des prix d'un produit"""
        cursor = self.connection.cursor(dictionary=True)
        
        query = '''
        SELECT prix, date_enregistrement 
        FROM historique_prix 
        WHERE product_id = %s 
        ORDER BY date_enregistrement DESC
        LIMIT %s
        '''
        
        cursor.execute(query, (product_id, limit))
        results = cursor.fetchall()
        cursor.close()
        
        return results
    
    def get_stats(self):
        """Obtenir des statistiques sur les données"""
        cursor = self.connection.cursor(dictionary=True)
        
        stats = {}
        
        # Nombre total de produits
        cursor.execute("SELECT COUNT(*) as total FROM produits")
        stats['total_produits'] = cursor.fetchone()['total']
        
        # Nombre de marques distinctes
        cursor.execute("SELECT COUNT(DISTINCT marque) as marques FROM produits")
        stats['marques_distinctes'] = cursor.fetchone()['marques']
        
        # Top 5 marques
        cursor.execute('''
        SELECT marque, COUNT(*) as count 
        FROM produits 
        WHERE marque IS NOT NULL AND marque != ''
        GROUP BY marque 
        ORDER BY count DESC 
        LIMIT 5
        ''')
        stats['top_marques'] = cursor.fetchall()
        
        # Dernière mise à jour
        cursor.execute("SELECT MAX(date_ajout) as dernier_ajout FROM produits")
        stats['dernier_ajout'] = cursor.fetchone()['dernier_ajout']
        
        cursor.close()
        return stats
    
    def export_to_csv(self, filename="export_jumia.csv"):
        """Exporter les données en CSV"""
        try:
            # Utiliser pandas pour l'export
            query = "SELECT * FROM produits"
            df = pd.read_sql(query, self.connection)
            
            df.to_csv(filename, index=False, encoding='utf-8')
            logger.info(f"💾 Export CSV: {filename} ({len(df)} produits)")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Erreur export CSV: {e}")
            return False
    
    def close(self):
        """Fermer la connexion à la base"""
        if self.connection and self.connection.is_connected():
            self.connection.close()
            logger.info("🔌 Connexion MySQL fermée")

# Fonction utilitaire pour tester la connexion
def test_mysql_connection(host='localhost', user='saliou', password='passer'):
    """Tester la connexion MySQL"""
    try:
        conn = mysql.connector.connect(
            host=host,
            user=user,
            password=password
        )
        
        if conn.is_connected():
            print("✅ Connexion MySQL réussie!")
            
            # Lister les bases de données
            cursor = conn.cursor()
            cursor.execute("SHOW DATABASES")
            
            print("\n📁 Bases de données disponibles:")
            for db in cursor:
                print(f"  - {db[0]}")
            
            cursor.close()
            conn.close()
            return True
            
    except Error as e:
        print(f"❌ Erreur connexion MySQL: {e}")
        print("\n💡 Solutions possibles:")
        print("1. Vérifiez que MySQL est installé et démarré")
        print("2. Vérifiez vos identifiants (user: root, password: )")
        print("3. Essayez: sudo service mysql start (Linux/Mac)")
        print("4. Sur Windows: Démarrer MySQL via XAMPP/WAMP")
        return False

if __name__ == "__main__":
    # Tester la connexion
    print("🧪 Test de connexion MySQL...")
    if test_mysql_connection():
        # Initialiser la base
        db = DatabaseManagerMySQL(
            host='localhost',
            user='saliou',
            password='passer',
            database='jumia_scraping'
        )
        
        # Afficher les stats
        stats = db.get_stats()
        print(f"\n📊 Statistiques base '{db.database}':")
        print(f"   • Produits: {stats.get('total_produits', 0)}")
        print(f"   • Marques: {stats.get('marques_distinctes', 0)}")
        
        db.close()