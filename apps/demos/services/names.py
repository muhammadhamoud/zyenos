"""Realistic names and places for demo data. Nothing here is a real hotel: names are combinations."""

ORG_PREFIX = 'ZDEMO-'          # demo organization codes: ZDEMO-01, ZDEMO-02, ...
RESORT_PREFIX = 'ZD'           # demo resort and property codes: ZD0001, ZD0002, ...
EMAIL_DOMAIN = 'demo.invalid'  # .invalid can never receive mail

# city, country, currency, time zone, latitude, longitude, areas
CITIES = [
    ('Dubai', 'AE', 'AED', 'Asia/Dubai', 25.20, 55.27, ['Marina', 'Downtown', 'JVC', 'Business Bay', 'Palm Jumeirah', 'Deira', 'Al Barsha', 'JBR', 'Creek']),
    ('Abu Dhabi', 'AE', 'AED', 'Asia/Dubai', 24.45, 54.38, ['Corniche', 'Yas Island', 'Saadiyat', 'Al Maryah']),
    ('Sharjah', 'AE', 'AED', 'Asia/Dubai', 25.35, 55.39, ['Al Majaz', 'Al Khan']),
    ('Riyadh', 'SA', 'SAR', 'Asia/Riyadh', 24.71, 46.67, ['Olaya', 'King Fahd Road', 'Diplomatic Quarter']),
    ('Jeddah', 'SA', 'SAR', 'Asia/Riyadh', 21.49, 39.19, ['Corniche', 'Al Hamra', 'Obhur']),
    ('Doha', 'QA', 'QAR', 'Asia/Qatar', 25.29, 51.53, ['West Bay', 'The Pearl', 'Msheireb']),
    ('Muscat', 'OM', 'OMR', 'Asia/Muscat', 23.59, 58.41, ['Qurum', 'Al Mouj']),
    ('Manama', 'BH', 'BHD', 'Asia/Bahrain', 26.23, 50.59, ['Seef', 'Juffair']),
    ('Kuwait City', 'KW', 'KWD', 'Asia/Kuwait', 29.38, 47.99, ['Sharq', 'Salmiya']),
    ('Amman', 'JO', 'JOD', 'Asia/Amman', 31.95, 35.93, ['Abdali', 'Sweifieh']),
    ('Cairo', 'EG', 'EGP', 'Africa/Cairo', 30.04, 31.24, ['Zamalek', 'New Cairo', 'Giza']),
    ('Athens', 'GR', 'EUR', 'Europe/Athens', 37.98, 23.73, ['Syntagma', 'Glyfada', 'Plaka']),
    ('Istanbul', 'TR', 'TRY', 'Europe/Istanbul', 41.01, 28.98, ['Taksim', 'Sisli', 'Sultanahmet']),
    ('London', 'GB', 'GBP', 'Europe/London', 51.51, -0.13, ['Mayfair', 'Kensington', 'City', 'Canary Wharf']),
]

# brand group, sub-brands
BRANDS = [
    ('Marriott', ['Courtyard', 'Residence Inn', 'Marriott', 'Autograph Collection', 'Element', 'Four Points']),
    ('IHG', ['Holiday Inn', 'Crowne Plaza', 'Staybridge Suites', 'Hotel Indigo', 'voco']),
    ('Hilton', ['Hilton', 'DoubleTree', 'Hampton', 'Curio Collection']),
    ('Accor', ['Novotel', 'Mercure', 'ibis', 'Pullman', 'Swissotel']),
    ('Hyatt', ['Hyatt Place', 'Hyatt Regency', 'Grand Hyatt']),
    ('Millennium', ['Millennium', 'Copthorne']),
    ('Wyndham', ['TRYP', 'Ramada', 'Wyndham Garden']),
    ('Independent', ['Boutique', 'Suites', 'Residences', 'Grand']),
]

ORG_NAMES = ['Atlas', 'Crescent', 'Horizon', 'Oasis', 'Pearl', 'Falcon', 'Meridian', 'Summit', 'Cedar', 'Coral',
             'Harbour', 'Sapphire', 'Dune', 'Lotus', 'Zenith', 'Mirage', 'Aurora', 'Silk Road', 'Palm', 'Saffron']

FIRST_NAMES = ['Aisha', 'Omar', 'Lina', 'Karim', 'Sara', 'Yousef', 'Maya', 'Hassan', 'Noor', 'Ali', 'Rania', 'Tariq',
               'Leila', 'Samir', 'Huda', 'Fadi', 'Mona', 'Ziad', 'Dana', 'Khaled', 'Elena', 'Nikos', 'Ayse', 'Mehmet',
               'Priya', 'Arjun', 'Grace', 'James', 'Sophie', 'Daniel']
LAST_NAMES = ['Haddad', 'Khalil', 'Nasser', 'Saleh', 'Farouk', 'Mansour', 'Aziz', 'Rahman', 'Hamdan', 'Qasim',
              'Papadopoulos', 'Yilmaz', 'Sharma', 'Fernandes', 'Walker', 'Bennett', 'Costa', 'Ibrahim', 'Darwish', 'Zayed']

JOB_TITLES = {
    'Owner': ['Owner Representative', 'Asset Manager'],
    'Admin': ['Director of Revenue', 'Area Director of Revenue'],
    'Manager': ['Cluster Revenue Manager', 'Revenue Manager'],
    'Operator': ['Revenue Analyst', 'Reservations Manager'],
    'Viewer': ['General Manager', 'Director of Sales', 'Finance Manager'],
}
