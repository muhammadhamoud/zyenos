"""
Default hotel and restaurant job titles, grouped by department. Seeded into JobTitle by
migration 0003 and `python manage.py seed_job_titles` (adds missing ones, never deletes).
Add your own titles in the Django admin (Profiles > Job titles).
"""

DEFAULT_JOB_TITLES = {
    'Executive & Management': [
        'Owner', 'Managing Director', 'Area General Manager', 'Cluster General Manager', 'General Manager',
        'Hotel Manager', 'Resident Manager', 'Executive Assistant Manager', 'Director of Operations',
        'Operations Manager', 'Executive Assistant', 'Duty Manager',
    ],
    'Revenue & Distribution': [
        'Director of Revenue', 'Cluster Revenue Manager', 'Revenue Manager', 'Assistant Revenue Manager',
        'Revenue Analyst', 'Distribution Manager', 'E-commerce Manager', 'Reservations Manager',
        'Reservations Supervisor', 'Reservations Agent',
    ],
    'Sales & Marketing': [
        'Director of Sales & Marketing', 'Director of Sales', 'Sales Manager', 'Senior Sales Manager',
        'Sales Executive', 'Corporate Sales Manager', 'MICE Sales Manager', 'Events Manager',
        'Catering Sales Manager', 'Marketing Manager', 'Digital Marketing Manager', 'Communications Manager',
        'PR Manager', 'Loyalty Manager',
    ],
    'Front Office': [
        'Front Office Manager', 'Assistant Front Office Manager', 'Front Desk Supervisor', 'Front Desk Agent',
        'Guest Relations Manager', 'Guest Relations Officer', 'Guest Experience Manager', 'Concierge',
        'Chief Concierge', 'Night Manager', 'Night Auditor', 'Bell Captain', 'Bellperson', 'Doorman',
        'Valet', 'Telephone Operator', 'Club Lounge Manager', 'Butler',
    ],
    'Housekeeping': [
        'Executive Housekeeper', 'Assistant Executive Housekeeper', 'Housekeeping Supervisor',
        'Room Attendant', 'Public Area Attendant', 'Laundry Manager', 'Laundry Attendant', 'Florist',
    ],
    'Food & Beverage Service': [
        'Director of Food & Beverage', 'Food & Beverage Manager', 'Assistant Food & Beverage Manager',
        'Restaurant Manager', 'Assistant Restaurant Manager', 'Outlet Manager', 'Banquet Manager',
        'Banquet Supervisor', 'Head Waiter', 'Captain', 'Waiter', 'Waitress', 'Host', 'Hostess',
        'Sommelier', 'Bar Manager', 'Head Bartender', 'Bartender', 'Barista', 'In-Room Dining Manager',
        'In-Room Dining Attendant', 'Busser',
    ],
    'Kitchen': [
        'Executive Chef', 'Executive Sous Chef', 'Head Chef', 'Chef de Cuisine', 'Sous Chef',
        'Junior Sous Chef', 'Chef de Partie', 'Demi Chef de Partie', 'Commis Chef', 'Pastry Chef',
        'Pastry Cook', 'Baker', 'Butcher', 'Kitchen Steward', 'Chief Steward', 'Dishwasher',
    ],
    'Finance': [
        'Director of Finance', 'Financial Controller', 'Assistant Financial Controller', 'Chief Accountant',
        'Accountant', 'Income Auditor', 'Credit Manager', 'Accounts Payable Clerk', 'Accounts Receivable Clerk',
        'Cost Controller', 'Purchasing Manager', 'Purchasing Officer', 'Storekeeper', 'Receiving Clerk',
        'Payroll Officer',
    ],
    'Human Resources': [
        'Director of Human Resources', 'Human Resources Manager', 'Human Resources Officer',
        'Learning & Development Manager', 'Training Manager', 'Talent Acquisition Manager', 'Recruiter',
    ],
    'Engineering & Security': [
        'Director of Engineering', 'Chief Engineer', 'Assistant Chief Engineer', 'Engineering Supervisor',
        'Technician', 'Electrician', 'Plumber', 'HVAC Technician', 'Security Manager', 'Security Supervisor',
        'Security Officer', 'Health & Safety Officer',
    ],
    'IT': ['IT Manager', 'Systems Administrator', 'IT Support Officer', 'Data Analyst', 'BI Developer'],
    'Spa & Leisure': [
        'Spa Manager', 'Spa Receptionist', 'Spa Therapist', 'Fitness Manager', 'Personal Trainer',
        'Recreation Manager', 'Lifeguard', 'Kids Club Supervisor',
    ],
}
