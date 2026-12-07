"""
Built-in company (account) industry codes (industry group -> sector -> standard code).

USALI does not classify companies by industry; these codes are the account's industry, used to
analyse corporate business. The business itself is reported in the USALI segments it books:
Transient Negotiated for individual travellers and Group Corporate for meetings and events.
"""

from apps.settings.mappings.data import hierarchy

GROUPS = {
    'HOSP': ('Hospitality', 'Hotels, resorts, apartments, restaurants and catering companies.'),
    'REAL': ('Real Estate', 'Property developers, managers and real-estate service companies.'),
    'RETL': ('Retail', 'Store-based and online retailers.'),
    'FIN': ('Financial Services', 'Banks, insurers, fintech and investment companies.'),
    'HLTH': ('Healthcare', 'Healthcare providers and support services.'),
    'IT': ('Information Technology', 'Software, IT services and cybersecurity companies.'),
    'LOG': ('Logistics and Transportation', 'Logistics, freight and transport operators.'),
    'EDU': ('Education', 'Schools, universities and training providers.'),
    'MDA': ('Media and Advertising', 'Media, publishing and advertising companies.'),
    'MFG': ('Manufacturing', 'Industrial and consumer-goods manufacturers.'),
    'CONS': ('Construction', 'Contractors and engineering firms.'),
    'ENGY': ('Energy and Utilities', 'Power, water, oil and gas companies.'),
    'PROF': ('Professional Services', 'Consulting, legal, accounting and multinational head offices.'),
}

CATEGORIES = {
    'ACM': ('Accommodation', 'HOSP', 'Lodging businesses.'),
    'FNB': ('Food and Beverage', 'HOSP', 'Restaurants, cafes and caterers.'),
    'DEV': ('Development', 'REAL', 'Property developers.'),
    'MGMT': ('Management', 'REAL', 'Property management companies.'),
    'RES': ('Real Estate Services', 'REAL', 'Brokerage and facilities management.'),
    'STR': ('Stores', 'RETL', 'Store-based retail.'),
    'DIG': ('Digital Retail', 'RETL', 'Online retail.'),
    'BNK': ('Banking', 'FIN', 'Banks.'),
    'INS': ('Insurance', 'FIN', 'Insurance companies.'),
    'FTC': ('Fintech', 'FIN', 'Financial technology companies.'),
    'INV': ('Investments', 'FIN', 'Investment and asset-management firms.'),
    'CARE': ('Care Providers', 'HLTH', 'Hospitals and clinics.'),
    'HSUP': ('Support Services', 'HLTH', 'Diagnostics and pharmacies.'),
    'TECH': ('Technology', 'IT', 'Software and SaaS companies.'),
    'ITS': ('IT Services', 'IT', 'IT service and security providers.'),
    'SCM': ('Supply Chain', 'LOG', 'Logistics and freight companies.'),
    'TRN': ('Transport', 'LOG', 'Transport operators.'),
    'INST': ('Institutions', 'EDU', 'Schools and universities.'),
    'EDS': ('Education Services', 'EDU', 'Training providers.'),
    'MED': ('Media', 'MDA', 'Media and publishing companies.'),
    'ADV': ('Advertising', 'MDA', 'Advertising and marketing agencies.'),
    'MFG': ('Manufacturing', 'MFG', 'Manufacturers.'),
    'BLD': ('Building', 'CONS', 'Contractors and engineers.'),
    'UTL': ('Utilities', 'ENGY', 'Power and water utilities.'),
    'ENR': ('Energy', 'ENGY', 'Oil and gas.'),
    'ADVY': ('Advisory', 'PROF', 'Consulting, legal and accounting firms.'),
    'CORP': ('Corporate Structure', 'PROF', 'Multinational groups and head offices.'),
}

CODES = [
    ('HTL', 'Hotel', 'ACM', 'Hotel companies and hotels booking for their own staff or guests.'),
    ('RST', 'Resort', 'ACM', 'Resort operators.'),
    ('SAPT', 'Serviced Apartment', 'ACM', 'Serviced-apartment operators.'),
    ('REST', 'Restaurant', 'FNB', 'Restaurant companies and groups.'),
    ('CAFE', 'Cafe', 'FNB', 'Cafe and coffee-shop chains.'),
    ('CTR', 'Catering', 'FNB', 'Catering and contract food-service companies.'),
    ('RDEV', 'Residential Developer', 'DEV', 'Developers of residential property.'),
    ('CDEV', 'Commercial Developer', 'DEV', 'Developers of offices, retail and mixed-use property.'),
    ('PMG', 'Property Management', 'MGMT', 'Companies managing property for owners.'),
    ('BRK', 'Brokerage', 'RES', 'Real-estate brokers and agents.'),
    ('FMG', 'Facilities Management', 'RES', 'Facilities and maintenance management companies.'),
    ('FASH', 'Fashion Retail', 'STR', 'Fashion and luxury retailers.'),
    ('GROC', 'Grocery Retail', 'STR', 'Supermarkets and grocery chains.'),
    ('ELEC', 'Electronics Retail', 'STR', 'Electronics retailers.'),
    ('ECOM', 'E-commerce', 'DIG', 'Online retailers and marketplaces.'),
    ('BANK', 'Bank', 'BNK', 'Retail, commercial and investment banks.'),
    ('INSC', 'Insurance Company', 'INS', 'Insurers and reinsurers.'),
    ('FTEC', 'Fintech', 'FTC', 'Payment and financial technology companies.'),
    ('INVF', 'Investment Firm', 'INV', 'Investment, private equity and asset-management firms.'),
    ('HSPT', 'Hospital', 'CARE', 'Hospitals and hospital groups.'),
    ('CLIN', 'Clinic', 'CARE', 'Clinics and medical centers.'),
    ('DIAG', 'Diagnostics Center', 'HSUP', 'Laboratories and diagnostic centers.'),
    ('PHAR', 'Pharmacy', 'HSUP', 'Pharmacies and pharmaceutical distributors.'),
    ('SOFT', 'Software Company', 'TECH', 'Software vendors.'),
    ('SAAS', 'SaaS Provider', 'TECH', 'Cloud software providers.'),
    ('ITSV', 'IT Services', 'ITS', 'IT consulting, outsourcing and system integrators.'),
    ('CYBR', 'Cybersecurity', 'ITS', 'Cybersecurity companies.'),
    ('LOGP', 'Logistics Provider', 'SCM', 'Third-party logistics providers.'),
    ('FRT', 'Freight Services', 'SCM', 'Freight forwarders and shipping companies.'),
    ('TRSP', 'Transport Operator', 'TRN', 'Bus, rail, taxi and other transport operators.'),
    ('SCHL', 'School', 'INST', 'Primary and secondary schools.'),
    ('UNIV', 'University', 'INST', 'Universities and colleges.'),
    ('TRNG', 'Training Institute', 'EDS', 'Training and professional education providers.'),
    ('MEDC', 'Media Company', 'MED', 'Broadcasters and media groups.'),
    ('PUB', 'Publisher', 'MED', 'Publishers of print and digital content.'),
    ('ADAG', 'Advertising Agency', 'ADV', 'Advertising, PR and marketing agencies.'),
    ('INDM', 'Industrial Manufacturing', 'MFG', 'Manufacturers of industrial goods and equipment.'),
    ('CGM', 'Consumer Goods Manufacturing', 'MFG', 'Manufacturers of consumer goods.'),
    ('CONT', 'Contractor', 'BLD', 'Construction contractors.'),
    ('ENGS', 'Engineering Services', 'BLD', 'Engineering and design consultancies.'),
    ('PWR', 'Power Utility', 'UTL', 'Electricity generation and distribution.'),
    ('WTR', 'Water Utility', 'UTL', 'Water and wastewater utilities.'),
    ('OILG', 'Oil and Gas', 'ENR', 'Oil and gas producers and service companies.'),
    ('CSLT', 'Consulting Firm', 'ADVY', 'Management and strategy consultancies.'),
    ('LEGL', 'Legal Services', 'ADVY', 'Law firms.'),
    ('ACCT', 'Accounting Firm', 'ADVY', 'Audit, tax and accounting firms.'),
    ('MNC', 'Multinational Company', 'CORP', 'Multinational groups booking under a global agreement.'),
]

DEFAULT_COMPANY_INDUSTRY_STRUCTURE = hierarchy(GROUPS, CATEGORIES, CODES, label='Companies')


def get_default_company_industry_structure():
    return list(DEFAULT_COMPANY_INDUSTRY_STRUCTURE)
