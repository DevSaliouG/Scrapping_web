import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
from urllib.parse import urljoin
from database_mysql import DatabaseManagerMySQL
from config import DB_CONFIG, SCRAPING_CONFIG, URLS

class JumiaScraperResponsableMySQL:
    """
    Scraper pour Jumia.sn avec stockage MySQL
    """
    
    def __init__(self):
        self.base_url = URLS['base']
        self.category_url = URLS['telephones']
        
        # Configuration RESPECTUEUSE
        self.headers = {
            'User-Agent': SCRAPING_CONFIG['user_agent'],
            'From': SCRAPING_CONFIG['from_email'],
            'Accept-Language': 'fr-FR,fr;q=0.9',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive'
        }
        
        # Connexion à la base MySQL
        self.db = DatabaseManagerMySQL(
            host=DB_CONFIG['host'],
            user=DB_CONFIG['user'],
            password=DB_CONFIG['password'],
            database=DB_CONFIG['database']
        )
        
        # Limites respectueuses
        self.request_delay = SCRAPING_CONFIG['request_delay']
        self.max_requests_per_minute = 180
        self.request_count = 0
        self.start_time = time.time()
        
        print("✅ Scraper initialisé avec MySQL")
    
    def respect_limits(self):
        """Respecter les limites de taux"""
        time.sleep(self.request_delay)
        
        # Vérifier RPM
        self.request_count += 1
        elapsed = time.time() - self.start_time
        
        if elapsed > 60:  # Réinitialiser chaque minute
            self.request_count = 0
            self.start_time = time.time()
        elif self.request_count >= self.max_requests_per_minute:
            wait_time = 61 - elapsed
            print(f"⏳ Attente {wait_time:.1f}s pour respecter 200 RPM...")
            time.sleep(wait_time)
            self.request_count = 0
            self.start_time = time.time()
    
    def get_page(self, url):
        """Récupérer une page avec gestion d'erreurs"""
        self.respect_limits()
        
        try:
            response = requests.get(url, headers=self.headers, timeout=10)
            
            if response.status_code == 403:
                print("⚠️  Accès refusé - Vérifiez votre user-agent")
                return None
            elif response.status_code == 429:
                print("⚠️  Trop de requêtes - Attente 30s...")
                time.sleep(30)
                return self.get_page(url)  # Retry
            elif response.status_code != 200:
                print(f"⚠️  Code {response.status_code} pour {url}")
                return None
            
            return response.text
            
        except requests.exceptions.Timeout:
            print("⏱️  Timeout - Réessai...")
            time.sleep(5)
            return self.get_page(url)
        except Exception as e:
            print(f"❌ Erreur: {e}")
            return None
    
    def scrape_category_page(self, url, page_num=1):
        """Scraper une page de catégorie"""
        print(f"📄 Page {page_num}...")
        
        html = self.get_page(url)
        if not html:
            return [], None
        
        soup = BeautifulSoup(html, 'html.parser')
        produits = []
        
        # Sélecteurs basés sur votre HTML
        product_articles = soup.find_all('article', class_='prd')
        
        for article in product_articles:
            produit = self.extract_product_data(article)
            if produit:
                produits.append(produit)
        
        # Vérifier s'il y a une page suivante
        next_page = self.find_next_page(soup, page_num)
        
        return produits, next_page
    
    def extract_product_data(self, article):
        """Extraire les données d'un produit"""
        try:
            # Récupérer le lien principal
            link = article.find('a', class_='core')
            if not link:
                return None
            
            # Nom
            name_elem = article.find('div', class_='name')
            name = name_elem.text.strip() if name_elem else 'N/A'
            
            # Prix
            price_elem = article.find('div', class_='prc')
            current_price = price_elem.text.strip() if price_elem else 'N/A'
            old_price = price_elem.get('data-oprc', 'N/A') if price_elem else 'N/A'
            
            # Réduction
            discount_elem = article.find('div', class_='bdg _dsct')
            discount = discount_elem.text.strip() if discount_elem else '0%'
            
            # Données supplémentaires (disponibles dans les attributs data-*)
            product_id = link.get('data-gtm-id', '')
            brand = link.get('data-gtm-brand', '')
            category = link.get('data-gtm-category', '').split('/')[-1]
            
            # URL complète
            product_url = urljoin(self.base_url, link['href'])
            
            # Image
            img = article.find('img', class_='img')
            image_url = ''
            if img:
                image_url = img.get('data-src', img.get('src', ''))
            
            return {
                'id': product_id,
                'nom': name,
                'marque': brand,
                'categorie': category,
                'prix_actuel': current_price,
                'prix_original': old_price,
                'reduction': discount,
                'url': product_url,
                'image': image_url,
                'date_scraping': pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')
            }
            
        except Exception as e:
            print(f"⚠️  Erreur extraction produit: {e}")
            return None
    
    def find_next_page(self, soup, current_page):
        """Trouver la page suivante (pagination)"""
        # Jumia utilise souvent ?page=X
        next_url = f"{self.category_url}?page={current_page + 1}"
        
        # Vérifier si le lien existe
        next_link = soup.find('a', {'aria-label': 'Suivant'})
        if next_link and 'href' in next_link.attrs:
            return urljoin(self.base_url, next_link['href'])
        
        # Sinon, essayer avec la pagination numérique
        page_links = soup.select('a.pg[href*="page="]')
        if page_links:
            for link in page_links:
                try:
                    page_num = int(link.text.strip())
                    if page_num == current_page + 1:
                        return urljoin(self.base_url, link['href'])
                except:
                    continue
        
        return next_url if current_page < 10 else None
    
    def scrape_and_store(self, max_pages=3):
        """
        Scraper et stocker dans MySQL
        
        Args:
            max_pages: Nombre maximum de pages à scraper
        """
        all_products = []
        current_url = self.category_url
        page_num = 1
        total_products = 0
        
        print(f"\n🚀 Démarrage du scraping (max {max_pages} pages)...")
        
        while current_url and page_num <= max_pages:
            print(f"\n{'='*50}")
            print(f"PAGE {page_num} - {current_url}")
            print(f"{'='*50}")
            
            try:
                # Scraper la page
                products, next_url = self.scrape_category_page(current_url, page_num)
                
                if products:
                    # Stocker dans MySQL
                    success, errors = self.db.insert_products_batch(products)
                    
                    # Logger la session
                    self.db.log_scraping_session(
                        url=current_url,
                        product_count=len(products),
                        status='success'
                    )
                    
                    all_products.extend(products)
                    total_products += len(products)
                    
                    print(f"✅ {len(products)} produits trouvés")
                    print(f"💾 {success} stockés en MySQL, {errors} erreurs")
                    
                    # Afficher un échantillon
                    for prod in products[:2]:
                        print(f"   📱 {prod['nom'][:40]}...")
                        print(f"      💰 {prod['prix_actuel']} ({prod['reduction']})")
                
                else:
                    print("❌ Aucun produit trouvé sur cette page")
                    self.db.log_scraping_session(
                        url=current_url,
                        product_count=0,
                        status='warning',
                        error_msg='Aucun produit trouvé'
                    )
                    break
                
                # Passer à la page suivante
                current_url = next_url
                page_num += 1
                
            except Exception as e:
                print(f"❌ Erreur page {page_num}: {e}")
                self.db.log_scraping_session(
                    url=current_url,
                    product_count=0,
                    status='error',
                    error_msg=str(e)
                )
                break
        
        return all_products, total_products
    
    def generate_report(self):
        """Générer un rapport des données stockées"""
        print("\n" + "="*60)
        print("📊 RAPPORT DES DONNÉES STOCKÉES DANS MySQL")
        print("="*60)
        
        # Obtenir les statistiques
        stats = self.db.get_stats()
        
        print(f"\n📈 STATISTIQUES GLOBALES:")
        print(f"   • Produits total: {stats.get('total_produits', 0)}")
        print(f"   • Marques distinctes: {stats.get('marques_distinctes', 0)}")
        print(f"   • Dernière mise à jour: {stats.get('dernier_ajout', 'N/A')}")
        
        print(f"\n🏆 TOP 5 MARQUES:")
        for marque in stats.get('top_marques', []):
            print(f"   • {marque['marque']}: {marque['count']} produits")
        
        # Récupérer quelques exemples
        recent_products = self.db.get_all_products(limit=5)
        
        if recent_products:
            print(f"\n🎯 DERNIERS PRODUITS AJOUTÉS:")
            for prod in recent_products:
                print(f"   • {prod['nom'][:40]}...")
                print(f"     🏷️  {prod['marque']} | 💰 {prod['prix_actuel']}")
        
        # Export CSV
        export_success = self.db.export_to_csv()
        if export_success:
            print(f"\n💾 Export CSV généré: 'export_jumia.csv'")
    
    def close(self):
        """Fermer proprement"""
        self.db.close()
        print("\n👋 Scraper fermé - Connexions closes")

# SCRIPT PRINCIPAL 
if __name__ == "__main__":
    print("""
    ╔══════════════════════════════════════════╗
    ║   SCRAPING JUMIA.SN AVEC MySQL          ║
    ║   Stockage en base de données           ║
    ╚══════════════════════════════════════════╝
    """)
    
    # Afficher la configuration
    print("⚙️  CONFIGURATION:")
    print(f"   • Base MySQL: {DB_CONFIG['database']}")
    print(f"   • Hôte: {DB_CONFIG['host']}")
    print(f"   • User: {DB_CONFIG['user']}")
    print(f"   • User-Agent: {SCRAPING_CONFIG['user_agent']}")
    print(f"   • Contact: {SCRAPING_CONFIG['from_email']}")
    print()
    
    # Initialiser le scraper
    scraper = JumiaScraperResponsableMySQL()
    
    try:
        # Lancer le scraping et stockage
        produits, total = scraper.scrape_and_store(max_pages=SCRAPING_CONFIG['max_pages'])
        
        if produits:
            print(f"\n🎉 SCRAPING TERMINÉ AVEC SUCCÈS!")
            print(f"📦 {len(produits)} produits récupérés")
            print(f"💾 {total} produits traités au total")
            
            # Générer le rapport
            scraper.generate_report()
            
            # Exemple d'utilisation des données
            print(f"\n🔍 EXEMPLE DE REQUÊTES POSSIBLES:")
            print("   • db.get_all_products(limit=10) - 10 derniers produits")
            print("   • db.get_products_by_brand('Xiaomi') - Produits Xiaomi")
            print("   • db.get_price_history('XI811MP0RHON5NAFAMZ') - Historique prix")
            
        else:
            print("\n❌ Aucun produit n'a pu être récupéré")
            
    except KeyboardInterrupt:
        print("\n\n⏹️  Scraping interrompu par l'utilisateur")
    except Exception as e:
        print(f"\n❌ Erreur inattendue: {e}")
    finally:
        # Toujours fermer proprement
        scraper.close()