"""
Configuration pour le projet de scraping Jumia
"""

# Configuration MySQL
DB_CONFIG = {
    'host': 'localhost',
    'user': 'saliou',
    'password': 'passer',  
    'database': 'jumia_scraping'
}

# Configuration scraping
SCRAPING_CONFIG = {
    'max_pages': 3,
    'request_delay': 0.5,
    'user_agent': 'JumiaResearchBot/1.0 (+https://github.com/DevSaliouG/Scrapping_web)',
    'from_email': 'gayesaliou58@gmail.com'
}

# URLs
URLS = {
    'base': 'https://www.jumia.sn',
    'telephones': 'https://www.jumia.sn/telephone-tablette/'
}